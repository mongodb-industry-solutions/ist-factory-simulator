"""
Container Manager API
Manages Docker containers for isolated SCADA instances per order
"""
import os
import sys
import time
from datetime import datetime
from typing import Optional, Dict
import docker
from influxdb import InfluxDBClient
from flask import Flask, jsonify, request, Response
from flask_cors import CORS
from pymongo import MongoClient
from dotenv import load_dotenv
import paho.mqtt.client as mqtt
import json
from erp_integration import create_sales_order as create_erp_sales_order, get_customers, submit_sales_order

load_dotenv()

# MongoDB connection
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB = os.getenv("MONGO_DB", "factory_sim")

client = MongoClient(MONGO_URI)
db = client[MONGO_DB]

# InfluxDB (Libre MES) connection
INFLUX_HOST = os.getenv("INFLUX_HOST", "localhost")
INFLUX_PORT = int(os.getenv("INFLUX_PORT", "8086"))
INFLUX_DB = os.getenv("INFLUXDB_DB", "smart_factory")
INFLUX_USER = os.getenv("INFLUXDB_USER", "")
INFLUX_PASS = os.getenv("INFLUXDB_USER_PASSWORD", "")

# Docker client
docker_client = docker.from_env()

# Collections
containers_coll = db["active_containers"]
ports_coll = db["port_registry"]
machine_thresholds_coll = db["machine_thresholds"]
machine_alerts_coll = db["machine_alerts"]
machine_events_coll = db["machine_events"]

# Configuration
START_PORT = 5100
END_PORT = 5200
SCADA_IMAGE = "factory-scada:latest"

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes


def get_influx_client():
    """Get InfluxDB client"""
    return InfluxDBClient(
        host=INFLUX_HOST,
        port=INFLUX_PORT,
        username=INFLUX_USER,
        password=INFLUX_PASS,
        database=INFLUX_DB
    )


def create_mes_order(order_id: str, product_id: str, quantity: int) -> str:
    """Create order in Libre MES (InfluxDB) and return MES order ID"""
    influx = get_influx_client()
    
    # Generate MES order ID (6 digits)
    mes_order_id = f"{int(datetime.utcnow().timestamp() * 1000) % 1000000:06d}"
    
    try:
        now = datetime.utcnow()
        timestamp_ms = now.timestamp() * 1000
        
        # Write order to InfluxDB OrderPerformance measurement
        # Following the exact format from mqtt_to_influx.py
        # Ensure all required fields are written to InfluxDB
        json_body = [{
            "measurement": "OrderPerformance",
            "tags": {
                "order_id": mes_order_id,
                "product_id": product_id
            },
            "time": now.isoformat(),
            "fields": {
                "issued_qty": 0,
                "order_qty": float(quantity),
                "order_state": "running",
                "setpoint_rate": 60.0,  # Default rate per minute
                "production_line": "Site | Area | Line",
                "scheduled_start_datetime": timestamp_ms,
                "actual_start_datetime": timestamp_ms,
                "product_desc": "EV-PM-4C-S" if product_id == "1" else "EV-PM-4C-P",
                "order_date": now.strftime("%Y-%m-%d"),
                "planned_changeover_time": "0:02:00",
                "target_quantity": float(quantity),
                "scheduled_end_datetime": float(timestamp_ms + (quantity * 60 * 1000))  # Estimate based on 1 min per unit
            }
        }]
        
        influx.write_points(json_body)
        print(f"Created MES order {mes_order_id} in InfluxDB for {order_id}")
        return mes_order_id
        
    except Exception as e:
        print(f"Error creating MES order in InfluxDB: {e}")
        return mes_order_id  # Return ID anyway
    finally:
        influx.close()


def update_mes_order_status(mes_order_id: str, status: str, quantity: int = 0, product_id: str = "1"):
    """Update MES order status in InfluxDB"""
    influx = get_influx_client()
    
    try:
        now = datetime.utcnow()
        timestamp_ms = now.timestamp() * 1000
        
        # When completing, write ALL fields to ensure Grafana has complete data
        fields = {
            "order_state": status,
            "issued_qty": quantity,
            "order_qty": float(quantity),  # Make sure order_qty is present
            "setpoint_rate": 60.0,
            "production_line": "Site | Area | Line",
            "product_desc": "EV-PM-4C-S" if product_id == "1" else "EV-PM-4C-P",
            "order_date": now.strftime("%Y-%m-%d"),
            "planned_changeover_time": "0:02:00"
        }
        
        if status == "complete":
            fields.update({
                "actual_end_datetime": timestamp_ms,
                "scheduled_start_datetime": fields.get("scheduled_start_datetime", timestamp_ms),
                "scheduled_end_datetime": fields.get("scheduled_end_datetime", timestamp_ms + (quantity * 60 * 1000)),
                "target_quantity": float(quantity)
            })
        
        json_body = [{
            "measurement": "OrderPerformance",
            "tags": {
                "order_id": mes_order_id,
                "product_id": product_id
            },
            "time": now.isoformat(),
            "fields": fields
        }]
        
        influx.write_points(json_body)
        print(f"Updated MES order {mes_order_id} status to {status} with issued_qty={quantity}", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"Error updating MES order: {e}", file=sys.stderr, flush=True)
    finally:
        influx.close()


def get_available_port() -> Optional[int]:
    """Find next available port"""
    # Get all used ports
    used_ports = set(p["port"] for p in ports_coll.find({"status": "in_use"}))
    
    # Find first available port in range
    for port in range(START_PORT, END_PORT):
        if port not in used_ports:
            return port
    
    return None


def generate_order_id() -> str:
    """Generate unique order ID"""
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    return f"ORD-{timestamp}"


@app.post("/api/orders/create")
def create_order():
    """
    Create new order and launch dedicated SCADA container
    
    Body:
    {
        "product_id": "EV-PM-4C-S",
        "quantity": 10,
        "customer": "Tesla Motors",
        "customer_po": "PO-12345",
        "delivery_date": "2026-03-15"
    }
    
    Returns:
    {
        "order_id": "ORD-20260129123456",
        "scada_url": "http://localhost:5101",
        "container_id": "abc123...",
        "status": "running"
    }
    """
    try:
        data = request.json
        product_id = data.get("product_id", "1")
        quantity = data.get("quantity", 10)
        
        # ERP fields from external app
        customer = data.get("customer", "H Motors")
        customer_po = data.get("customer_po", "")
        delivery_date = data.get("delivery_date", "")
        
        # Convert product description to product_id if needed
        if product_id == "EV-PM-4C-S":
            product_id = "1"
        elif product_id == "EV-PM-4C-P":
            product_id = "2"
        
        # Generate unique order ID
        order_id = generate_order_id()
        
        # Create order in MES (Libre Postgres)
        mes_order_id = create_mes_order(order_id, product_id, quantity)
        
        # Create Sales Order in ERPNext
        erp_result = create_erp_sales_order(
            mes_order_id=mes_order_id,
            product_id=product_id,
            quantity=quantity,
            customer=customer,
            customer_po=customer_po,
            delivery_date=delivery_date
        )
        print(f"ERP Sales Order created: {erp_result}", file=sys.stderr, flush=True)
        
        # Submit the Sales Order in ERPNext (change from Draft to Submitted)
        if erp_result.get("sales_order") and not erp_result.get("mock"):
            submit_result = submit_sales_order(erp_result["sales_order"])
            print(f"ERP Sales Order submitted: {submit_result}", file=sys.stderr, flush=True)
        
        # Get available port
        port = get_available_port()
        if not port:
            return jsonify({"error": "No available ports"}), 503
        
        # Reserve port
        ports_coll.insert_one({
            "port": port,
            "order_id": order_id,
            "status": "in_use",
            "created_at": datetime.utcnow()
        })
        
        # Launch Docker container
        container = docker_client.containers.run(
            SCADA_IMAGE,
            detach=True,
            name=f"scada-{order_id}",
            environment={
                "ORDER_ID": order_id,
                "MES_ORDER_ID": mes_order_id,
                "PRODUCT_ID": product_id,
                "QUANTITY": str(quantity),
                "MONGO_URI": MONGO_URI,
                "MONGO_DB": MONGO_DB,
                "MQTT_HOST": "host.docker.internal",
                "INFLUX_HOST": "host.docker.internal",
                "INFLUX_PORT": str(INFLUX_PORT),
                "INFLUXDB_DB": INFLUX_DB,
                "INFLUXDB_USER": INFLUX_USER,
                "INFLUXDB_USER_PASSWORD": INFLUX_PASS,
                "PORT": "5003"  # Internal port (will be mapped)
            },
            ports={'5003/tcp': port},  # Map internal 5003 to external port
            network_mode="bridge",
            remove=True  # Auto-remove when stopped
        )
        
        # Store container info with ERP data
        containers_coll.insert_one({
            "container_id": container.id,
            "container_name": container.name,
            "order_id": order_id,
            "mes_order_id": mes_order_id,
            "product_id": product_id,
            "quantity": quantity,
            "port": port,
            "status": "running",
            "created_at": datetime.utcnow(),
            # ERP data (integrated, not separate)
            "sales_order": erp_result.get("sales_order"),
            "customer": erp_result.get("customer"),
            "delivery_date": erp_result.get("delivery_date"),
            "customer_po": erp_result.get("customer_po"),
            "order_value": erp_result.get("order_value"),
            "currency": erp_result.get("currency")
        })
        
        # Write order to MongoDB orders_current collection (with ERP data)
        # Store ERP data at top level so MES bridge doesn't overwrite it
        db.orders_current.update_one(
            {"order.id": mes_order_id},
            {"$set": {
                "order": {
                    "id": mes_order_id,
                    "product_id": product_id,
                    "quantity": quantity,
                    "state": "running",
                    "order_id": order_id
                },
                # ERP data at top level (won't be overwritten by MES bridge)
                "erp_sales_order": erp_result.get("sales_order"),
                "erp_customer": erp_result.get("customer"),
                "erp_delivery_date": erp_result.get("delivery_date"),
                "erp_customer_po": erp_result.get("customer_po"),
                "erp_order_value": erp_result.get("order_value"),
                "erp_currency": erp_result.get("currency"),
                "updated_at": datetime.utcnow()
            }},
            upsert=True
        )
        
        # Return info to user
        return jsonify({
            "order_id": order_id,
            "mes_order_id": mes_order_id,
            "sales_order": erp_result.get("sales_order"),
            "customer": erp_result.get("customer"),
            "scada_url": f"http://localhost:{port}",
            "container_id": container.id[:12],
            "port": port,
            "status": "running"
        }), 201
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/api/orders/stop")
def stop_order():
    """
    Stop order and remove container
    
    Body:
    {
        "order_id": "ORD-20260129123456"
    }
    
    Returns:
    {
        "order_id": "ORD-20260129123456",
        "status": "stopped"
    }
    """
    try:
        data = request.json
        order_id = data.get("order_id")
        
        if not order_id:
            return jsonify({"error": "order_id required"}), 400
        
        # Find container
        container_info = containers_coll.find_one({"order_id": order_id})
        
        if not container_info:
            return jsonify({"error": "Order not found"}), 404
        
        mes_order_id = container_info.get("mes_order_id")
        quantity = container_info.get("quantity", 0)
        
        import sys
        print(f"Stopping order: order_id={order_id}, mes_order_id={mes_order_id}, quantity={quantity}", file=sys.stderr, flush=True)
        
        # Stop and remove container
        try:
            container = docker_client.containers.get(container_info["container_id"])
            container.stop(timeout=3)  # Reduced timeout for faster stop
            # Container will be auto-removed due to remove=True flag
        except docker.errors.NotFound:
            # Container already stopped/removed
            pass
        
        # Update MES order status - force completion with full quantity
        if mes_order_id:
            # Always set issued_qty = order_qty when manually stopping
            product_id = container_info.get("product_id", "1")
            # Normalize product_id
            if product_id == "EV-PM-4C-S":
                product_id = "1"
            elif product_id == "EV-PM-4C-P":
                product_id = "2"
            update_mes_order_status(mes_order_id, "complete", container_info.get("quantity", 0), product_id)
        
        # Free port
        ports_coll.delete_one({"order_id": order_id})
        
        # Update container status
        containers_coll.update_one(
            {"order_id": order_id},
            {"$set": {
                "status": "stopped",
                "stopped_at": datetime.utcnow()
            }}
        )
        
        return jsonify({
            "order_id": order_id,
            "mes_order_id": mes_order_id,
            "status": "stopped"
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/api/orders")
def list_orders():
    """List all active orders"""
    try:
        active = list(containers_coll.find(
            {"status": "running"},
            {"_id": 0, "container_id": 1, "order_id": 1, "port": 1, "created_at": 1}
        ))
        return jsonify({"active_orders": active}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/api/orders/<order_id>")
def get_order(order_id: str):
    """Get specific order info"""
    try:
        order = containers_coll.find_one({"order_id": order_id}, {"_id": 0})
        if not order:
            return jsonify({"error": "Order not found"}), 404
        return jsonify(order), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/api/status")
def system_status():
    """Get overall system status"""
    try:
        active_count = containers_coll.count_documents({"status": "running"})
        available_ports = END_PORT - START_PORT - active_count
        
        return jsonify({
            "active_containers": active_count,
            "available_ports": available_ports,
            "port_range": f"{START_PORT}-{END_PORT}",
            "docker_connected": True
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============== PREDICTIVE MAINTENANCE APIs ==============

@app.post("/api/machines/laser-welding/thresholds")
def set_laser_welding_thresholds():
    """
    Set temperature and vibration thresholds for laser welding machine
    
    Body:
    {
        "order_id": "ORD-20260205123456",
        "temperature_threshold": 100,
        "vibration_threshold": 50
    }
    """
    try:
        data = request.json
        order_id = data.get("order_id")
        temp_threshold = data.get("temperature_threshold", 100)
        vibration_threshold = data.get("vibration_threshold", 50)
        
        if not order_id:
            return jsonify({"error": "order_id required"}), 400
        
        # Upsert thresholds for this order
        machine_thresholds_coll.update_one(
            {"order_id": order_id, "machine": "Laser Tab Welding"},
            {"$set": {
                "order_id": order_id,
                "machine": "Laser Tab Welding",
                "temperature_threshold": temp_threshold,
                "vibration_threshold": vibration_threshold,
                "temperature_alert_active": False,
                "vibration_alert_active": False,
                "updated_at": datetime.utcnow()
            }},
            upsert=True
        )
        
        return jsonify({
            "order_id": order_id,
            "machine": "Laser Tab Welding",
            "temperature_threshold": temp_threshold,
            "vibration_threshold": vibration_threshold,
            "status": "thresholds_set"
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/api/machines/laser-welding/metrics")
def send_laser_welding_metrics():
    """
    Send current temperature and vibration values (from slider)
    Generates alert if value exceeds threshold and no active alert
    Resets alert state if value goes below threshold
    
    Body:
    {
        "order_id": "ORD-20260205123456",
        "temperature": 120,
        "vibration": 45
    }
    """
    try:
        data = request.json
        order_id = data.get("order_id")
        temperature = data.get("temperature", 0)
        vibration = data.get("vibration", 0)
        
        if not order_id:
            return jsonify({"error": "order_id required"}), 400
        
        # Get thresholds for this order
        thresholds = machine_thresholds_coll.find_one({
            "order_id": order_id,
            "machine": "Laser Tab Welding"
        })
        
        if not thresholds:
            return jsonify({"error": "No thresholds set for this order. Call /api/machines/laser-welding/thresholds first"}), 400
        
        temp_threshold = thresholds.get("temperature_threshold", 100)
        vibration_threshold = thresholds.get("vibration_threshold", 50)
        temp_alert_active = thresholds.get("temperature_alert_active", False)
        vibration_alert_active = thresholds.get("vibration_alert_active", False)
        
        alerts_generated = []
        now = datetime.utcnow()
        
        # Check temperature
        if temperature > temp_threshold:
            if not temp_alert_active:
                # Generate temperature alert
                machine_alerts_coll.insert_one({
                    "order_id": order_id,
                    "machine": "Laser Tab Welding",
                    "metric": "temperature",
                    "value": temperature,
                    "threshold": temp_threshold,
                    "status": "anomaly",
                    "severity": "warning" if temperature < temp_threshold * 1.5 else "critical",
                    "timestamp": now
                })
                # Mark alert as active
                machine_thresholds_coll.update_one(
                    {"order_id": order_id, "machine": "Laser Tab Welding"},
                    {"$set": {"temperature_alert_active": True}}
                )
                alerts_generated.append("temperature")
        else:
            # Value below threshold, reset alert state
            if temp_alert_active:
                machine_thresholds_coll.update_one(
                    {"order_id": order_id, "machine": "Laser Tab Welding"},
                    {"$set": {"temperature_alert_active": False}}
                )
        
        # Check vibration
        if vibration > vibration_threshold:
            if not vibration_alert_active:
                # Generate vibration alert
                machine_alerts_coll.insert_one({
                    "order_id": order_id,
                    "machine": "Laser Tab Welding",
                    "metric": "vibration",
                    "value": vibration,
                    "threshold": vibration_threshold,
                    "status": "anomaly",
                    "severity": "warning" if vibration < vibration_threshold * 1.5 else "critical",
                    "timestamp": now
                })
                # Mark alert as active
                machine_thresholds_coll.update_one(
                    {"order_id": order_id, "machine": "Laser Tab Welding"},
                    {"$set": {"vibration_alert_active": True}}
                )
                alerts_generated.append("vibration")
        else:
            # Value below threshold, reset alert state
            if vibration_alert_active:
                machine_thresholds_coll.update_one(
                    {"order_id": order_id, "machine": "Laser Tab Welding"},
                    {"$set": {"vibration_alert_active": False}}
                )
        
        return jsonify({
            "order_id": order_id,
            "temperature": temperature,
            "vibration": vibration,
            "alerts_generated": alerts_generated,
            "temperature_alert_active": temperature > temp_threshold,
            "vibration_alert_active": vibration > vibration_threshold
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/api/machines/events")
def get_machine_events():
    """
    Get machine events for an order
    
    Query params:
    - order_id: Filter by order ID
    - station: Filter by station name (optional)
    - limit: Max number of events (default 50)
    """
    try:
        order_id = request.args.get("order_id")
        station = request.args.get("station")
        limit = int(request.args.get("limit", 50))
        
        query = {}
        if order_id:
            query["order_id"] = order_id
        if station:
            query["station"] = station
        
        events = list(machine_events_coll.find(
            query,
            {"_id": 0}
        ).sort("ts", -1).limit(limit))
        
        # Convert datetime to ISO format for JSON serialization
        for event in events:
            if "ts" in event and hasattr(event["ts"], "isoformat"):
                event["ts"] = event["ts"].isoformat()
        
        return jsonify({"events": events, "count": len(events)}), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/api/alerts")
def get_alerts():
    """
    Get alerts for an order
    
    Query params:
    - order_id: Filter by order ID
    - limit: Max number of alerts (default 50)
    """
    try:
        order_id = request.args.get("order_id")
        limit = int(request.args.get("limit", 50))
        
        query = {}
        if order_id:
            query["order_id"] = order_id
        
        alerts = list(machine_alerts_coll.find(
            query,
            {"_id": 0}
        ).sort("timestamp", -1).limit(limit))
        
        # Convert datetime to ISO format for JSON serialization
        for alert in alerts:
            if "timestamp" in alert and hasattr(alert["timestamp"], "isoformat"):
                alert["timestamp"] = alert["timestamp"].isoformat()
        
        return jsonify({"alerts": alerts, "count": len(alerts)}), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/api/machines/laser-welding/thresholds")
def get_laser_welding_thresholds():
    """
    Get current thresholds for an order
    
    Query params:
    - order_id: Order ID
    """
    try:
        order_id = request.args.get("order_id")
        
        if not order_id:
            return jsonify({"error": "order_id required"}), 400
        
        thresholds = machine_thresholds_coll.find_one(
            {"order_id": order_id, "machine": "Laser Tab Welding"},
            {"_id": 0}
        )
        
        if not thresholds:
            return jsonify({"error": "No thresholds set for this order"}), 404
        
        # Convert datetime to ISO format
        if "updated_at" in thresholds and hasattr(thresholds["updated_at"], "isoformat"):
            thresholds["updated_at"] = thresholds["updated_at"].isoformat()
        
        return jsonify(thresholds), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/")
def index():
    """API documentation"""
    return Response("""
<!doctype html>
<html>
<head><title>Factory Container Manager API</title></head>
<body>
<h1>Factory Container Manager API</h1>
<h2>Order Management:</h2>
<ul>
    <li>POST /api/orders/create - Create new order & launch container</li>
    <li>POST /api/orders/stop - Stop order & remove container</li>
    <li>GET /api/orders - List active orders</li>
    <li>GET /api/orders/{order_id} - Get order details</li>
    <li>GET /api/status - System status</li>
</ul>
<h2>Predictive Maintenance (Laser Welding):</h2>
<ul>
    <li>POST /api/machines/laser-welding/thresholds - Set temp/vibration thresholds</li>
    <li>GET /api/machines/laser-welding/thresholds?order_id=... - Get thresholds</li>
    <li>POST /api/machines/laser-welding/metrics - Send current metrics (slider values)</li>
    <li>GET /api/machines/events?order_id=... - Get machine events</li>
    <li>GET /api/alerts?order_id=... - Get alerts</li>
</ul>
</body>
</html>
    """, mimetype="text/html")


if __name__ == "__main__":
    # Ensure MongoDB indexes
    containers_coll.create_index("order_id", unique=True)
    ports_coll.create_index("port", unique=True)
    machine_thresholds_coll.create_index([("order_id", 1), ("machine", 1)], unique=True)
    machine_alerts_coll.create_index([("order_id", 1), ("timestamp", -1)])
    machine_events_coll.create_index([("order_id", 1), ("ts", -1)])
    
    # Start MQTT listener for auto-completion
    def on_mqtt_message(client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode())
            if payload.get("event_type") == "line_state" and payload.get("status") == "stopped":
                order_id = payload.get("order_id")
                if order_id and payload.get("reason") == "target_quantity_reached":
                    # Auto-complete the order
                    container_info = containers_coll.find_one({"order_id": order_id})
                    if container_info and container_info.get("status") == "running":
                        print(f"Auto-completing order {order_id}", file=sys.stderr, flush=True)
                        product_id = container_info.get("product_id", "1")
                        # Normalize product_id in case it's a description
                        if product_id == "EV-PM-4C-S":
                            product_id = "1"
                        elif product_id == "EV-PM-4C-P":
                            product_id = "2"
                        update_mes_order_status(container_info["mes_order_id"], "complete", container_info["quantity"], product_id)
                        containers_coll.update_one(
                            {"order_id": order_id},
                            {"$set": {"status": "stopped", "stopped_at": datetime.utcnow()}}
                        )
                        
                        # Stop the Docker container
                        try:
                            container = docker_client.containers.get(container_info["container_id"])
                            container.stop(timeout=3)
                        except docker.errors.NotFound:
                            pass  # Container already stopped/removed

                        # Free port
                        ports_coll.delete_one({"order_id": order_id})
        except Exception as e:
            print(f"Error in MQTT handler: {e}", file=sys.stderr, flush=True)
    
    mqtt_client = mqtt.Client()
    mqtt_client.on_message = on_mqtt_message
    mqtt_client.connect("localhost", 1883, 60)
    mqtt_client.subscribe("factory/ev-line/state")
    
    import threading
    mqtt_thread = threading.Thread(target=mqtt_client.loop_forever, daemon=True)
    mqtt_thread.start()
    
    print("Container Manager API starting on http://localhost:5050")
    app.run(host="0.0.0.0", port=5050, debug=True)
