# Factory Simulator - Unified Namespace System

A complete Industry 4.0 factory simulator implementing ISA-95 architecture with Unified Namespace (UNS) for EV battery module production.

## Architecture Overview

![Architecture Diagram](Architecture.png)

## Features

### ISA-95 Compliance
- **Level 4**: ERP integration ready 
- **Level 3**: MES integration 
- **Level 2**: SCADA system with real-time control
- **Level 1**: Simulated production equipment

### Unified Namespace (UNS)
- Complete genealogy tracking (cell → module → order)
- Event-driven architecture via MQTT
- Real-time data aggregation
- Full traceability 

### Production Process

![Process Overview](Process%20Overview.png)

Simulates EV battery module assembly:
1. **Cell Screening** - Test voltage and internal resistance
2. **Tab Processing** - Prepare cell tabs
3. **Z-Fold Stacking** - Assemble 4 cells
4. **Module Pre-Assembly** - Mechanical alignment
5. **Laser Tab Welding** - 24 weld points
6. **Ultrasonic Busbar Welding** - Electrical connections
7. **TIM Dispensing & Cooling Plate** - Thermal management
8. **Pouch Sealing** - Hermetic seal
9. **Helium Leak Test** - Seal integrity
10. **Pack EOL Test** - Final electrical validation


## Prerequisites

- Python 3.9+
- MongoDB 
- Mosquitto MQTT Broker
- Docker & Docker Compose (for Libre MES)
- macOS or Linux

## Installation

### 1. Clone Repository
```bash
git clone https://github.com/yourusername/factory-simulators.git
cd factory-simulators
```

### 2. Install Dependencies

**System packages:**
```bash
# macOS
brew install mongodb-community mosquitto

# Start services
brew services start mongodb-community
brew services start mosquitto
```

**Python packages:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure Environment

Create `.env` file:
```bash
cp .env.example .env
```

Edit `.env` with your settings:
```bash
# MQTT Configuration
MQTT_HOST=localhost
MQTT_PORT=1883

# MongoDB Configuration
MONGO_URI=mongodb://localhost:27017/
MONGO_DB=factory_sim

# InfluxDB Configuration (Libre MES)
INFLUX_HOST=localhost
INFLUX_PORT=8086
INFLUXDB_DB=smart_factory
INFLUXDB_USER=(get from Libre MES documentation)
INFLUXDB_USER_PASSWORD=(get from Libre MES documentation)

# Libre MES Postgres
LIBRE_PG_HOST=localhost
LIBRE_PG_PORT=5432
LIBRE_PG_USER=(get from Libre MES documentation)
LIBRE_PG_PASS=(get from Libre MES documentation)

# Factory Configuration
FACTORY_SITE=Site
FACTORY_AREA=Area
FACTORY_LINE=Line
```

### 4. Start Libre MES

```bash
cd libre
docker-compose up -d
```

Access Libre at http://localhost:3000 (Grafana)

## Quick Start


### 1. Start All Services
```bash
./run_all.sh
```

This starts:
- MongoDB (if not running)
- SCADA containers (each order gets its own SCADA UI on a dynamic port, e.g. http://localhost:5100, 5101, ...)
- MQTT → MongoDB consumer
- MQTT → InfluxDB bridge
- MES → MQTT bridge
- Production units aggregator

### 2. Create Production Order

You can create and manage orders using the Test External App:
- Go to http://localhost:8000
- Fill in Product ID (`1` for EV-PM-4C-S, `2` for EV-PM-4C-P) and Quantity
- Click **Start Production**

Or, you can still create orders in Libre MES (http://localhost:3000) as before.

### 3. Run Production

1. Open the SCADA UI for your order (see the port in the Test App, e.g. http://localhost:5100)
2. Click **Start** button
3. Watch batches complete automatically in MES
4. Order auto-completes when target quantity is reached. You can also stop the order manually from the Test App.

**Note:** Each SCADA instance runs on a dynamic port (5100+), not always 5003.

### 4. View Results

**Grafana Dashboards:**
- http://localhost:3000 - OEE, performance, quality

**MongoDB (Traceability):**
```bash
mongosh factory_sim
db.production_units.find().pretty()
```



## Data Model

### MongoDB Collections

**`production_units`** - Unified Namespace (UNS)
```json
{
  "_id": "ObjectId",
  "batch_id": 1,
  "order": {
    "id": "000010",
    "product_id": "1",
    "product_desc": "EV-PM-4C-S",
    "quantity": 10,
    "state": "complete",
    "sales_order": "SAL-ORD-2026-00001",
    "customer": "H Motors",
    "delivery_date": "2026-03-15",
    "customer_po": "H-PO-12345",
    "order_value": 5500.00,
    "currency": "CAD"
  },
  "cells": [
    { "cell_id": 1, "ocv_v": 3.75, "ir_milliohm": 2.1, "grade": "A" },
    ...
  ],
  "process": {
    "z_fold": { "timestamp": "...", "layer_count": 4 },
    "laser_welding": { "laser_power_w": 800, "weld_ok": true },
    ...
  },
  "final_status": "pass",
  "defects": [],
  "line_performance": { "oee_pct": 98.5 }
}
```

**`machine_events`** - Raw event log
```json
{
  "event_id": "uuid",
  "station": "Pack EOL Test",
  "batch_id": 1,
  "order_id": "ORD-20260227123456",
  "metrics": { "pack_voltage_v": 14.8, "pass": true },
  "ts": "2026-01-23T10:30:00Z"
}
```
```
## API Endpoints

The Container Manager exposes the following REST API endpoints (default: http://localhost:5050):

### Order Management
- `POST /api/orders/create` — Create a new order (includes ERP Sales Order creation)
- `POST /api/orders/stop` — Stop an order and remove its container
- `GET /api/orders` — List all active orders
- `GET /api/orders/{order_id}` — Get details for a specific order
- `GET /api/status` — Get system status (active containers, available ports, etc.)

### ERP Integration (ERPNext)
When creating an order, the system automatically:
1. Creates a Sales Order in ERPNext with customer info
2. Links the MES order ID to the ERP Sales Order via `po_no` field
3. Stores ERP data (customer, sales_order, delivery_date) in `production_units`

Configure ERPNext credentials in `.env`:
```bash
ERPNEXT_URL=http://localhost:8080
ERPNEXT_API_KEY=your_api_key
ERPNEXT_API_SECRET=your_api_secret
```

### Predictive Maintenance (Laser Welding)
- `POST /api/machines/laser-welding/thresholds` — Set temperature/vibration thresholds for an order
- `GET /api/machines/laser-welding/thresholds?order_id=...` — Get current thresholds
- `POST /api/machines/laser-welding/metrics` — Send current sensor values (triggers alerts if threshold exceeded)
- `GET /api/machines/events?order_id=...&station=...` — Get machine events
- `GET /api/alerts?order_id=...` — Get alerts for an order

### Multi-User Support
All APIs are scoped by `order_id`, allowing multiple external apps to run simultaneously without interference. Each user creates their own order and all subsequent API calls include their `order_id`.

See the Test External App (http://localhost:8000) for a simple UI to interact with these endpoints.

## Configuration

### Cycle Times
Edit `app.py` to adjust station cycle times:
```python
CYCLE_TIME_MIN = 1  # seconds between batches
```

### Product Configuration
Products are configured in Libre MES (Postgres):
- Product ID `1`: EV-PM-4C-S (4-cell series)
- Product ID `2`: EV-PM-4C-P (4-cell parallel)

## Troubleshooting

**MongoDB not starting:**
```bash
brew services restart mongodb-community
```

**MQTT connection failed:**
```bash
brew services restart mosquitto
```

**View logs:**
```bash
tail -f logs/*.log
```

**Clear MongoDB data:**
```bash
mongosh factory_sim --eval "db.production_units.deleteMany({}); db.machine_events.deleteMany({});"
```

## Roadmap



## License

MIT License - see LICENSE file


## Contact

For questions or support, reach out to humza.akhtar@mongodb.com 
