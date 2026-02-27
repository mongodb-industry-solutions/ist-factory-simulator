from __future__ import annotations
import os
import json
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from pymongo import MongoClient, ASCENDING
from dotenv import load_dotenv

load_dotenv()

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASS = os.getenv("MQTT_PASS", "")
MQTT_ROOT = os.getenv("MQTT_ROOT", "factory/ev-line")

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "factory_sim")
MONGODB_COLL = os.getenv("MONGODB_COLL", "machine_events")

client = MongoClient(MONGODB_URI)
db = client[MONGODB_DB]
coll = db[MONGODB_COLL]
orders_coll = db["orders_current"]  # New collection for MES order context
products_coll = db["products"]  # New collection for product master data

# Ensure helpful indexes
coll.create_index([("event_id", ASCENDING)], unique=True)
coll.create_index([("station", ASCENDING), ("ts", ASCENDING)])
orders_coll.create_index([("order.id", ASCENDING)], unique=True)
products_coll.create_index([("product.id", ASCENDING)], unique=True)


def on_connect(mqttc, userdata, flags, rc):
    print(f"[consumer] MQTT connected rc={rc}")
    mqttc.subscribe(f"{MQTT_ROOT}/stations/#", qos=1)
    mqttc.subscribe(f"{MQTT_ROOT}/mes/#", qos=1)  # Subscribe to MES topics


def on_message(mqttc, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
    except Exception as e:
        print(f"[consumer] JSON parse error: {e}")
        return
    
    event_type = payload.get("event_type")
    
    # Handle MES order updates
    if event_type == "order_update":
        handle_order_update(payload)
        return
    
    # Handle MES product updates
    if event_type == "product_update":
        handle_product_update(payload)
        return
    
    # Handle SCADA station events
    station = payload.get("station")
    if not station:
        return
    
    # Transform ts_iso -> ts (Date)
    ts_iso = payload.get("ts_iso")
    try:
        ts = datetime.fromisoformat(ts_iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        ts = datetime.now(timezone.utc)
    # Use batch_id from payload; prep stations may be 0 by design
    batch_id = payload.get("batch_id", 0)

    # Retrieve order_id from payload or fallback to orders_current collection
    order_id = payload.get("order_id")
    if not order_id:
        batch_id = payload.get("batch_id")
        if batch_id:
            order_doc = orders_coll.find_one({"order.batch_id": batch_id})
            if order_doc:
                order_id = order_doc["order"]["id"]

    doc = {
        "event_id": payload.get("event_id"),
        "station": station,
        "batch_id": batch_id,
        "order_id": order_id,  # Ensure order_id is included
        "ts": ts,
        "ok": bool(payload.get("ok", True)),
        "metrics": payload.get("metrics", {}),
    }

    try:
        coll.insert_one(doc)
    except Exception as e:
        # Duplicate or write error: log and continue
        print(f"[consumer] Mongo insert error: {e}")


def handle_order_update(payload):
    """Handle MES order update - upsert to orders_current collection"""
    try:
        order_data = payload.get("order", {})
        order_id = order_data.get("id")
        if not order_id:
            return
        
        # Parse timestamp
        ts_str = payload.get("timestamp")
        try:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            ts = datetime.now(timezone.utc)
        
        # Upsert order current state
        orders_coll.update_one(
            {"order.id": order_id},
            {
                "$set": {
                    "order": order_data,
                    "last_updated": ts
                }
            },
            upsert=True
        )
        print(f"[consumer] Updated order {order_id} in orders_current")
    except Exception as e:
        print(f"[consumer] Error handling order update: {e}")


def handle_product_update(payload):
    """Handle MES product update - upsert to products collection"""
    try:
        product_data = payload.get("product", {})
        product_id = product_data.get("id")
        if not product_id:
            return
        
        # Parse timestamp
        ts_str = payload.get("timestamp")
        try:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            ts = datetime.now(timezone.utc)
        
        # Upsert product master data
        products_coll.update_one(
            {"product.id": product_id},
            {
                "$set": {
                    "product": product_data,
                    "last_updated": ts
                }
            },
            upsert=True
        )
        print(f"[consumer] Updated product {product_id} in products collection")
    except Exception as e:
        print(f"[consumer] Error handling product update: {e}")


def main():
    mqttc = mqtt.Client()
    if MQTT_USER:
        mqttc.username_pw_set(MQTT_USER, MQTT_PASS)
    mqttc.on_connect = on_connect
    mqttc.on_message = on_message
    mqttc.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
    mqttc.loop_forever()


if __name__ == "__main__":
    main()
