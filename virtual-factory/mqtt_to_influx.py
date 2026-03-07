from __future__ import annotations
import os
import json
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from influxdb import InfluxDBClient as InfluxDB1Client
from dotenv import load_dotenv
import argparse

# Load environment variables
load_dotenv()

# MQTT config
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASS = os.getenv("MQTT_PASS", "")
MQTT_ROOT = os.getenv("MQTT_ROOT", "factory/ev-line")

# InfluxDB 1.x config (matches Libre datasource)
INFLUX_HOST = os.getenv("INFLUX_HOST", "localhost")
INFLUX_PORT = int(os.getenv("INFLUX_PORT", "8086"))
INFLUX_DB = os.getenv("INFLUXDB_DB", "smart_factory")
INFLUX_USER = os.getenv("INFLUXDB_USER", "")
INFLUX_PASS = os.getenv("INFLUXDB_USER_PASSWORD", "")

# Factory tags
SITE = os.getenv("FACTORY_SITE", "Site")
AREA = os.getenv("FACTORY_AREA", "Area")
LINE = os.getenv("FACTORY_LINE", "Line")

# Order context (CLI-provided; do not use env for transient orders)
ORDER_ID = None
PRODUCT_ID = None
PLANNED_RATE = None
ORDER_QTY = None

# Track cumulative good count for current order
_good_qty = 0
_last_perf_write = 0
_line_executing = False
_order_completed = False  # Track if we've auto-completed the order
_current_order = None  # Cache current order info

# InfluxDB 1.x client
influx = InfluxDB1Client(host=INFLUX_HOST, port=INFLUX_PORT, username=INFLUX_USER, password=INFLUX_PASS, database=INFLUX_DB)


def get_current_order():
    """Query InfluxDB for the currently running order"""
    query = """
        SELECT last(*)
        FROM OrderPerformance
        GROUP BY order_id, product_id
    """
    try:
        result = influx.query(query)
        
        # InfluxDB client returns ResultSet with keys like ('OrderPerformance', {'order_id': '000003', 'product_id': '1'})
        for key, points in result.items():
            # key is a tuple: (measurement_name, tags_dict)
            if len(key) == 2 and isinstance(key[1], dict):
                tags = key[1]
                order_id = tags.get('order_id')
                product_id = tags.get('product_id')
                
                if order_id and product_id:
                    points_list = list(points) if not isinstance(points, list) else points
                    if points_list:
                        point = points_list[0]
                        # Get order_state from last_order_state field
                        order_state = str(point.get('last_order_state', '')).lower()
                        
                        # Only return running orders
                        if order_state == 'running':
                            return {
                                'order_id': order_id,
                                'product_id': product_id,
                                'order_qty': int(point.get('last_order_qty', 0)) if point.get('last_order_qty') else 0,
                                'planned_rate': float(point.get('last_setpoint_rate', 6.0)) if point.get('last_setpoint_rate') else 6.0,
                                'order_date': point.get('last_order_date', ''),
                                'product_desc': point.get('last_product_desc', 'EV-PM-4C-S'),
                                'planned_changeover_time': point.get('last_planned_changeover_time', ''),
                                'production_line': point.get('last_production_line', f"{SITE} | {AREA} | {LINE}"),
                                'scheduled_start_datetime': point.get('last_scheduled_start_datetime', 0),
                                'actual_start_datetime': point.get('last_actual_start_datetime', 0)
                            }
    except Exception as e:
        print(f"[influx-bridge] Error getting current order: {e}", flush=True)
        import traceback
        traceback.print_exc()
    return None


def _now():
    return datetime.now(timezone.utc)


def write_availability(status: str, equipment: str | None = None, category: str = "", reason: str = "", parent_reason: str = "", comment: str = ""):
    flags = {"idle": 0, "stopped": 0, "held": 0, "execute": 0, "complete": 0}
    if status in flags:
        flags[status] = 1
    tags = {"Site": SITE, "Area": AREA, "Line": LINE}
    if equipment:
        tags["equipment"] = equipment
    fields = {
        "idle": flags["idle"],
        "stopped": flags["stopped"],
        "held": flags["held"],
        "execute": flags["execute"],
        "complete": flags["complete"],
        "status": status,
        "category": category,
        "reason": reason,
        "parentReason": parent_reason,
        "comment": comment,
    }
    point = {
        "measurement": "Availability",
        "tags": tags,
        "fields": fields,
        "time": _now().isoformat(),
    }
    influx.write_points([point])


def write_performance(status: str, planned_rate: float, actual_rate: float, equipment: str | None = None):
    flags = {"idle": 0, "stopped": 0, "held": 0, "execute": 0, "complete": 0}
    if status in flags:
        flags[status] = 1
    tags = {"Site": SITE, "Area": AREA, "Line": LINE}
    if equipment:
        tags["equipment"] = equipment
    fields = {
        "idle": flags["idle"],
        "stopped": flags["stopped"],
        "held": flags["held"],
        "execute": flags["execute"],
        "complete": flags["complete"],
        "status": status,
        "planned_rate": float(planned_rate),
        "actual_rate": float(actual_rate),
    }
    point = {
        "measurement": "Performance",
        "tags": tags,
        "fields": fields,
        "time": _now().isoformat(),
    }
    influx.write_points([point])


def write_quality(good_qty: int):
    point = {
        "measurement": "Quality",
        "tags": {"Site": SITE, "Area": AREA, "Line": LINE},
        "fields": {"Temp": int(good_qty)},
        "time": _now().isoformat(),
    }
    influx.write_points([point])


def write_order_performance(order_context: dict, issued_qty: int):
    """Write order performance update preserving all original Libre fields"""
    now = _now()
    point = {
        "measurement": "OrderPerformance",
        "tags": {"order_id": order_context['order_id'], "product_id": order_context['product_id']},
        "fields": {
            "issued_qty": int(issued_qty),
            "order_qty": float(order_context['order_qty']),
            "order_state": "running",
            "setpoint_rate": float(order_context['planned_rate']),
            "production_line": order_context.get('production_line', f"{SITE} | {AREA} | {LINE}"),
            "scheduled_start_datetime": float(order_context.get('scheduled_start_datetime', now.timestamp() * 1000)),
            "actual_start_datetime": float(order_context.get('actual_start_datetime', now.timestamp() * 1000)),
            "product_desc": order_context.get('product_desc', 'EV-PM-4C-S'),
            "order_date": order_context.get('order_date', datetime.now(timezone.utc).strftime("%Y-%m-%d")),
            "planned_changeover_time": order_context.get('planned_changeover_time', '0:02:00'),
        },
        "time": now.isoformat(),
    }
    influx.write_points([point])


def write_order_completion(order_context: dict, issued_qty: int):
    """Write final order state as 'complete' preserving all original Libre fields"""
    now = _now()
    point = {
        "measurement": "OrderPerformance",
        "tags": {"order_id": order_context['order_id'], "product_id": order_context['product_id']},
        "fields": {
            "issued_qty": int(issued_qty),
            "order_qty": float(order_context['order_qty']),
            "order_state": "complete",
            "setpoint_rate": float(order_context['planned_rate']),
            "production_line": order_context.get('production_line', f"{SITE} | {AREA} | {LINE}"),
            "scheduled_start_datetime": float(order_context.get('scheduled_start_datetime', 0)),
            "actual_start_datetime": float(order_context.get('actual_start_datetime', 0)),
            "actual_end_datetime": float(now.timestamp() * 1000),
            "product_desc": order_context.get('product_desc', 'EV-PM-4C-S'),
            "order_date": order_context.get('order_date', datetime.now(timezone.utc).strftime("%Y-%m-%d")),
            "planned_changeover_time": order_context.get('planned_changeover_time', '0:02:00'),
        },
        "time": now.isoformat(),
    }
    influx.write_points([point])


# MQTT handlers

def on_connect(mqttc, userdata, flags, rc):
    print(f"[influx-bridge] MQTT connected rc={rc}")
    mqttc.subscribe(f"{MQTT_ROOT}/stations/#", qos=1)
    mqttc.subscribe(f"{MQTT_ROOT}/state", qos=1)  # Subscribe to line state changes


def on_message(mqttc, userdata, msg):
    global _good_qty, _last_perf_write, _line_executing, _order_completed, _current_order
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
    except Exception as e:
        print(f"[influx-bridge] JSON parse error: {e}")
        return
    
    # Handle line state changes (from SCADA start/stop buttons)
    if payload.get("event_type") == "line_state":
        status = payload.get("status")
        if status == "running":
            # Query for current running order from Libre
            _current_order = get_current_order()
            if not _current_order:
                print(f"[influx-bridge] ⚠ WARNING: No running order found in Libre MES!")
                print(f"[influx-bridge]   Please create an order and set it to 'Running' in Libre before starting SCADA.")
                return
            
            print(f"[influx-bridge] ✓ Found running order: {_current_order['order_id']}")
            print(f"[influx-bridge]   Product: {_current_order['product_id']}, Target Qty: {_current_order['order_qty']}, Rate: {_current_order['planned_rate']}/min")
            
            # Reset counters for new order
            _good_qty = 0
            _order_completed = False
            
            # Log state change: line is now executing
            write_availability(status="execute")
            write_performance(status="execute", planned_rate=_current_order['planned_rate'], actual_rate=_current_order['planned_rate'])
            _line_executing = True
        elif status == "stopped":
            # Log state change: line is now stopped
            write_availability(status="stopped")
            if _current_order:
                write_performance(status="stopped", planned_rate=_current_order['planned_rate'], actual_rate=0.0)
            _line_executing = False
            print(f"[influx-bridge] Line stopped")
        return
    
    # Write Performance periodically while executing (for integral calculation)
    import time
    now = time.time()
    if _line_executing and _current_order and (now - _last_perf_write > 30):
        write_performance(status="execute", planned_rate=_current_order['planned_rate'], actual_rate=_current_order['planned_rate'])
        _last_perf_write = now
    
    # Handle station events
    station = payload.get("station", "")
    metrics = payload.get("metrics", {})
    
    # For EOL pass events, update Quality and OrderPerformance
    if station == "Pack EOL Test":
        passed = bool(metrics.get("pass", False))
        print(f"[influx-bridge] EOL event: pass={passed}, current_order={_current_order}", flush=True)
        print(f"[influx-bridge] DEBUG: passed={passed}, type={type(passed)}, _current_order is not None={_current_order is not None}", flush=True)
        if passed and _current_order:
            _good_qty += 1
            print(f"[influx-bridge] Good unit #{_good_qty}", flush=True)
            write_quality(_good_qty)
            write_order_performance(_current_order, _good_qty)
            
            # Auto-complete order when quantity reached
            if _good_qty >= _current_order['order_qty'] and not _order_completed:
                print(f"[influx-bridge] ✓ Order {_current_order['order_id']} reached target quantity ({_good_qty}/{_current_order['order_qty']})")
                print(f"[influx-bridge]   Marking order as complete...")
                write_order_completion(_current_order, _good_qty)
                _order_completed = True
                print(f"[influx-bridge] ✓ Order {_current_order['order_id']} completed.")
        else:
            # Record a failure reason on equipment
            write_availability(status="held", equipment="eol_tester", category="Unplanned", reason="EOL_FAIL", parent_reason="", comment="EOL test fail")


def main():
    print("[influx-bridge] Starting MQTT → InfluxDB bridge", flush=True)
    print("[influx-bridge] Waiting for SCADA to start...", flush=True)
    print("[influx-bridge] (Order will be auto-detected from Libre MES)", flush=True)
    
    mqttc = mqtt.Client()
    if MQTT_USER:
        mqttc.username_pw_set(MQTT_USER, MQTT_PASS)
    mqttc.on_connect = on_connect
    mqttc.on_message = on_message
    mqttc.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
    mqttc.loop_forever()


if __name__ == "__main__":
    main()
