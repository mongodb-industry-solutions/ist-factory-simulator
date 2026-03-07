"""
Production Units Aggregator
Listens for EOL pass events, aggregates all machine_events for that batch,
enriches with MES order context, writes unified document to production_units collection
"""
from __future__ import annotations
import os
import json
import time
from datetime import datetime, timezone
from typing import Dict, Any, List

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

client = MongoClient(MONGODB_URI)
db = client[MONGODB_DB]
events_coll = db["machine_events"]
orders_coll = db["orders_current"]
units_coll = db["production_units"]

# Create indexes (_id is unique by default, no need to specify)
units_coll.create_index([("order.id", ASCENDING)])
units_coll.create_index([("cells.cell_id", ASCENDING)])
units_coll.create_index([("completed_at", ASCENDING)])


def aggregate_batch_events(batch_id: int) -> Dict[str, Any]:
    """
    Query machine_events for all events of a batch_id
    Aggregate process metrics and extract genealogy
    """
    events = list(events_coll.find({"batch_id": batch_id}).sort("ts", ASCENDING))
    
    if not events:
        return {}
    
    # Extract timeline
    started_at = events[0]["ts"]
    completed_at = events[-1]["ts"]
    cycle_time_sec = (completed_at - started_at).total_seconds()
    
    # Extract cell genealogy (from Z-Fold Stacking event)
    cells = []
    for event in events:
        if event.get("station") == "Z-Fold Stacking":
            cell_ids = event.get("metrics", {}).get("cell_ids", [])
            if cell_ids:
                # Find the corresponding cell screening events
                for cell_id in cell_ids:
                    cell_event = events_coll.find_one({
                        "station": "Cell Screening",
                        "metrics.cell_id": cell_id
                    })
                    if cell_event:
                        m = cell_event["metrics"]
                        cells.append({
                            "cell_id": m.get("cell_id"),
                            "ocv_v": m.get("ocv_v"),
                            "ir_milliohm": m.get("ir_milliohm"),
                            "grade": m.get("grade"),
                            "screened_at": cell_event["ts"]
                        })
            break
    
    # Aggregate process metrics by station
    process = {}
    
    for event in events:
        station = event.get("station")
        metrics = event.get("metrics", {})
        
        if station == "Z-Fold Stacking":
            process["z_fold"] = {
                "timestamp": event["ts"],
                "layer_count": metrics.get("layer_count"),
                "stack_height_mm": metrics.get("stack_height_mm"),
                "alignment_ok": metrics.get("alignment_ok")
            }
        
        elif station == "Laser Tab Welding":
            process["laser_welding"] = {
                "timestamp": event["ts"],
                "laser_power_w": metrics.get("laser_power_w"),
                "weld_points": metrics.get("weld_points"),
                "weld_ok": metrics.get("weld_ok")
            }
        
        elif station == "Ultrasonic Busbar Welding":
            process["busbar_welding"] = {
                "timestamp": event["ts"],
                "weld_energy_j": metrics.get("weld_energy_j"),
                "weld_time_ms": metrics.get("weld_time_ms"),
                "weld_ok": metrics.get("weld_ok")
            }
        
        elif station == "Module Pre-Assembly":
            process["module_assembly"] = {
                "timestamp": event["ts"],
                "fit_align_mm": metrics.get("fit_align_mm"),
                "clamp_force_n": metrics.get("clamp_force_n"),
                "module_id": metrics.get("module_id")
            }
        
        elif station == "TIM Dispensing & Cooling Plate Assembly":
            process["tim_dispensing"] = {
                "timestamp": event["ts"],
                "tim_volume_ml": metrics.get("tim_volume_ml"),
                "tim_thickness_mm": metrics.get("tim_thickness_mm"),
                "align_offset_mm": metrics.get("align_offset_mm")
            }
        
        elif station == "Pouch / Pack Sealing":
            process["pack_sealing"] = {
                "timestamp": event["ts"],
                "seal_temp_c": metrics.get("seal_temp_c"),
                "seal_pressure_kpa": metrics.get("seal_pressure_kpa"),
                "seal_ok": metrics.get("seal_ok")
            }
        
        elif station == "Helium Leak Test":
            process["leak_test"] = {
                "timestamp": event["ts"],
                "leak_rate_pa_l_s": metrics.get("leak_rate_pa_l_s"),
                "test_pressure_kpa": metrics.get("test_pressure_kpa"),
                "pass": metrics.get("pass")
            }
        
        elif station == "Pack EOL Test":
            process["eol_test"] = {
                "timestamp": event["ts"],
                "pack_voltage_v": metrics.get("pack_voltage_v"),
                "pack_current_a": metrics.get("pack_current_a"),
                "pack_resistance_mohm": metrics.get("pack_resistance_mohm"),
                "insulation_resistance_mohm": metrics.get("insulation_resistance_mohm"),
                "passed": metrics.get("pass")
            }
    
    # Determine final status
    eol_passed = process.get("eol_test", {}).get("passed", False)
    final_status = "pass" if eol_passed else "fail"
    
    # Collect all event IDs for reference
    event_ids = [e["event_id"] for e in events]
    
    return {
        "started_at": started_at,
        "completed_at": completed_at,
        "cycle_time_sec": cycle_time_sec,
        "cells": cells,
        "process": process,
        "final_status": final_status,
        "event_ids": event_ids
    }


def get_current_order_context() -> Dict[str, Any]:
    """Get the current running order from orders_current collection, including ERP data"""
    order_doc = orders_coll.find_one({"order.state": {"$in": ["running", "Running"]}})
    if order_doc:
        order = order_doc.get("order", {})
        # Merge ERP data into order object (stored at top level to avoid MES overwrite)
        if order_doc.get("erp_sales_order"):
            order["sales_order"] = order_doc.get("erp_sales_order")
        if order_doc.get("erp_customer"):
            order["customer"] = order_doc.get("erp_customer")
        if order_doc.get("erp_delivery_date"):
            order["delivery_date"] = order_doc.get("erp_delivery_date")
        if order_doc.get("erp_customer_po"):
            order["customer_po"] = order_doc.get("erp_customer_po")
        if order_doc.get("erp_order_value"):
            order["order_value"] = order_doc.get("erp_order_value")
        if order_doc.get("erp_currency"):
            order["currency"] = order_doc.get("erp_currency")
        return order
    return {}


def get_line_performance() -> Dict[str, float]:
    """
    Get current line performance metrics
    In production, query InfluxDB or use cached values from orders_current
    For now, return placeholder
    """
    # TODO: Query InfluxDB or use values from MES updates
    return {
        "availability_pct": 100.0,
        "performance_pct": 98.56,
        "oee_pct": 98.56
    }


def create_production_unit(batch_id: int):
    """
    Create a rich production_units document for a completed batch
    """
    print(f"[aggregator] Creating production unit for batch {batch_id}")
    
    # Aggregate all machine events
    batch_data = aggregate_batch_events(batch_id)
    if not batch_data:
        print(f"[aggregator] No events found for batch {batch_id}")
        return
    
    # Get MES order context
    order = get_current_order_context()
    
    # Get line performance
    line_perf = get_line_performance()
    
    # Build unified document
    unit_doc = {
        # Let MongoDB auto-generate _id to avoid conflicts on restart
        "batch_id": batch_id,
        
        # MES Context
        "order": order,
        
        # Production Timeline
        "started_at": batch_data["started_at"],
        "completed_at": batch_data["completed_at"],
        "cycle_time_sec": batch_data["cycle_time_sec"],
        
        # Cell Genealogy
        "cells": batch_data["cells"],
        
        # Aggregated Process Metrics
        "process": batch_data["process"],
        
        # Quality Status
        "final_status": batch_data["final_status"],
        "defects": [],  # TODO: Extract defects if final_status == fail
        
        # Performance Context
        "line_performance": line_perf,
        
        # Raw Events Reference
        "event_ids": batch_data["event_ids"]
    }
    
    # Insert into production_units collection
    try:
        result = units_coll.insert_one(unit_doc)
        print(f"[aggregator] Created production unit for batch {batch_id} (_id: {result.inserted_id})", flush=True)
        print(f"  Order: {order.get('id')} | Product: {order.get('product_id')}", flush=True)
        print(f"  Cells: {[c['cell_id'] for c in batch_data['cells']]}", flush=True)
        print(f"  Status: {batch_data['final_status']}", flush=True)
    except Exception as e:
        print(f"[aggregator] Error creating production unit: {e}", flush=True)


def on_connect(mqttc, userdata, flags, rc):
    print(f"[aggregator] MQTT connected rc={rc}", flush=True)
    # Subscribe to station events to detect EOL pass
    mqttc.subscribe(f"{MQTT_ROOT}/stations/Pack-EOL-Test", qos=1)
    print(f"[aggregator] Subscribed to {MQTT_ROOT}/stations/Pack-EOL-Test", flush=True)


def on_message(mqttc, userdata, msg):
    """Listen for Pack EOL Test pass events"""
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
    except Exception as e:
        print(f"[aggregator] JSON parse error: {e}")
        return
    
    station = payload.get("station")
    if station != "Pack EOL Test":
        return
    
    metrics = payload.get("metrics", {})
    passed = metrics.get("pass", False)
    batch_id = payload.get("batch_id")
    
    if passed and batch_id is not None and batch_id > 0:
        # Wait for mqtt_to_mongo to persist EOL event to MongoDB
        time.sleep(1.0)
        # EOL passed - create production unit
        create_production_unit(batch_id)


def main():
    print("[aggregator] Starting production units aggregator", flush=True)
    print("[aggregator] Listening for EOL pass events...", flush=True)
    
    mqttc = mqtt.Client()
    if MQTT_USER:
        mqttc.username_pw_set(MQTT_USER, MQTT_PASS)
    mqttc.on_connect = on_connect
    mqttc.on_message = on_message
    mqttc.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
    mqttc.loop_forever()


if __name__ == "__main__":
    main()
