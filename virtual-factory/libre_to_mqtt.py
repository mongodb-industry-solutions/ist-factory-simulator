"""
Libre MES → MQTT Bridge
Polls Libre's Postgres and InfluxDB, publishes changes to MQTT for UNS
"""
from __future__ import annotations
import os
import json
import time
from datetime import datetime, timezone
from typing import Dict, Any

import psycopg2
import psycopg2.extras
from influxdb import InfluxDBClient
import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv()

# Postgres config (Libre master data)
PG_HOST = os.getenv("LIBRE_PG_HOST", "localhost")
PG_PORT = int(os.getenv("LIBRE_PG_PORT", "5432"))
PG_DB = os.getenv("LIBRE_PG_DB", "smartfactory")
PG_USER = os.getenv("LIBRE_PG_USER", "")
PG_PASS = os.getenv("LIBRE_PG_PASS", "")

# InfluxDB config (Libre time-series data)
INFLUX_HOST = os.getenv("INFLUX_HOST", "localhost")
INFLUX_PORT = int(os.getenv("INFLUX_PORT", "8086"))
INFLUX_DB = os.getenv("INFLUXDB_DB", "smart_factory")
INFLUX_USER = os.getenv("INFLUXDB_USER", "")
INFLUX_PASS = os.getenv("INFLUXDB_USER_PASSWORD", "")

# MQTT config
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASS = os.getenv("MQTT_PASS", "")
MQTT_ROOT = os.getenv("MQTT_ROOT", "factory/ev-line")
MQTT_QOS = int(os.getenv("MQTT_QOS", "1"))

# Poll interval
POLL_INTERVAL_SEC = int(os.getenv("MES_POLL_INTERVAL", "10"))

# Track last seen state to detect changes
_last_order_performance: Dict[str, Any] = {}
_last_products: Dict[str, Any] = {}


def get_pg_conn():
    """Get Postgres connection to Libre"""
    return psycopg2.connect(
        host=PG_HOST,
        port=PG_PORT,
        dbname=PG_DB,
        user=PG_USER,
        password=PG_PASS
    )


def get_influx_client():
    """Get InfluxDB client"""
    return InfluxDBClient(
        host=INFLUX_HOST,
        port=INFLUX_PORT,
        username=INFLUX_USER,
        password=INFLUX_PASS,
        database=INFLUX_DB
    )


def get_mqtt_client():
    """Get MQTT client"""
    client = mqtt.Client()
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
    client.loop_start()
    return client


def publish_to_mqtt(client: mqtt.Client, topic: str, payload: Dict[str, Any]):
    """Publish message to MQTT"""
    try:
        data = json.dumps(payload, separators=(",", ":"), default=str)
        client.publish(topic, data, qos=MQTT_QOS)
        print(f"[libre→mqtt] Published to {topic}")
    except Exception as e:
        print(f"[libre→mqtt] Error publishing to {topic}: {e}")


def poll_order_performance(influx: InfluxDBClient, mqtt_client: mqtt.Client):
    """
    Poll InfluxDB OrderPerformance measurement for running orders
    Publish changes to MQTT
    """
    global _last_order_performance
    
    query = """
        SELECT last(*)
        FROM OrderPerformance
        GROUP BY order_id, product_id
    """
    
    try:
        result = influx.query(query)
        
        # InfluxDB client returns ResultSet with keys like ('OrderPerformance', {'order_id': '000003', 'product_id': '1'})
        for key, points in result.items():
            if len(key) != 2 or not isinstance(key[1], dict):
                continue
                
            tags = key[1]
            order_id = tags.get('order_id')
            product_id = tags.get('product_id')
            
            if not order_id:
                continue
            
            # Get the latest point
            points_list = list(points) if not isinstance(points, list) else points
            if not points_list:
                continue
            
            point = points_list[0]
            
            # Build order context payload
            order_data = {
                "event_type": "order_update",
                "source": "mes",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "order": {
                    "id": order_id,
                    "product_id": product_id,
                    "product_desc": point.get('last_product_desc', ''),
                    "line": point.get('last_production_line', ''),
                    "state": point.get('last_order_state', ''),
                    "quantity": int(point.get('last_order_qty', 0)) if point.get('last_order_qty') else 0,
                    "issued_qty": int(point.get('last_issued_qty', 0)) if point.get('last_issued_qty') else 0,
                    "planned_rate": float(point.get('last_setpoint_rate', 0)) if point.get('last_setpoint_rate') else 0,
                    "scheduled_start": point.get('last_scheduled_start_datetime'),
                    "actual_start": point.get('last_actual_start_datetime'),
                }
            }
            
            # Check if changed since last poll
            cache_key = f"{order_id}:{product_id}"
            if _last_order_performance.get(cache_key) != order_data:
                # Publish to MQTT
                topic = f"{MQTT_ROOT}/mes/orders/{order_id}"
                publish_to_mqtt(mqtt_client, topic, order_data)
                _last_order_performance[cache_key] = order_data
    
    except Exception as e:
        print(f"[libre→mqtt] Error polling OrderPerformance: {e}")


def poll_line_performance(influx: InfluxDBClient, mqtt_client: mqtt.Client):
    """
    Poll InfluxDB Performance and Availability for current line metrics
    Publish to MQTT
    """
    # Get latest performance by line
    query = """
        SELECT last(actual_rate) as actual_rate, last(planned_rate) as planned_rate
        FROM Performance
        WHERE time > now() - 1m
        GROUP BY Site, Area, Line
    """
    
    try:
        result = influx.query(query)
        
        # InfluxDB client returns ResultSet with keys
        for key, points in result.items():
            if len(key) != 2 or not isinstance(key[1], dict):
                continue
                
            tags = key[1]
            line_id = f"{tags.get('Site', '')} | {tags.get('Area', '')} | {tags.get('Line', '')}"
            
            points_list = list(points) if not isinstance(points, list) else points
            if not points_list:
                continue
            
            point = points_list[0]
            
            perf_data = {
                "event_type": "line_performance",
                "source": "mes",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "line": line_id,
                "actual_rate": point.get('actual_rate', 0),
                "planned_rate": point.get('planned_rate', 0)
            }
            
            topic = f"{MQTT_ROOT}/mes/performance/{tags.get('Line', 'unknown')}"
            publish_to_mqtt(mqtt_client, topic, perf_data)
    
    except Exception as e:
        print(f"[libre→mqtt] Error polling line performance: {e}")


def poll_products(pg_conn, mqtt_client: mqtt.Client):
    """
    Poll Postgres product table for product master data
    Publish changes to MQTT
    """
    global _last_products
    
    try:
        with pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            # Query products
            cur.execute("SELECT * FROM product")
            products = cur.fetchall()
            
            for product in products:
                product_id = product.get('id')
                if not product_id:
                    continue
                
                product_data = {
                    "event_type": "product_update",
                    "source": "mes",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "product": {
                        "id": product_id,
                        "description": product.get('description', ''),
                        "product_group": product.get('product_group'),
                        # TODO: Query material_requirement for BOM
                        # TODO: Query route/operation for routing
                    }
                }
                
                # Check if changed
                cache_key = str(product_id)
                if _last_products.get(cache_key) != product_data:
                    topic = f"{MQTT_ROOT}/mes/products/{product_id}"
                    publish_to_mqtt(mqtt_client, topic, product_data)
                    _last_products[cache_key] = product_data
    
    except Exception as e:
        print(f"[libre→mqtt] Error polling products: {e}")


def main():
    print("[libre→mqtt] Starting Libre MES → MQTT bridge")
    
    # Connect to data sources
    pg_conn = get_pg_conn()
    influx = get_influx_client()
    mqtt_client = get_mqtt_client()
    
    print(f"[libre→mqtt] Polling every {POLL_INTERVAL_SEC}s")
    
    try:
        while True:
            # Poll for order updates
            poll_order_performance(influx, mqtt_client)
            
            # Poll for line performance
            poll_line_performance(influx, mqtt_client)
            
            # Poll for product master data
            poll_products(pg_conn, mqtt_client)
            
            time.sleep(POLL_INTERVAL_SEC)
    
    except KeyboardInterrupt:
        print("[libre→mqtt] Shutting down")
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
        pg_conn.close()


if __name__ == "__main__":
    main()
