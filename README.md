# Factory Simulator - Unified Namespace System

A complete Industry 4.0 factory simulator implementing ISA-95 architecture with Unified Namespace (UNS) for EV battery module production.

## Architecture Overview

![Architecture Diagram](./assets/architecture.png)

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

![Process Overview](./assets/process-overview.png)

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

- Docker Desktop or Docker Engine with `docker compose`
- GNU Make
- macOS or Linux

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/mongodb-industry-solutions/ist-factory-simulator.git
cd ist-factory-simulator
```

### 2. Generate Local Env Files

```bash
make start
```

On a fresh clone, the first `make start` does two things:

- creates `erp/.env`, `mes/.env`, and `virtual-factory/.env` from their committed `.env.example` files when missing
- stops with a message if `erp/.env` or `mes/.env` still contains `<your-password>` placeholders

### 3. Update the Generated `.env` Files

Before starting the stacks for real, edit these files and replace the placeholder password values:

- `erp/.env`
- `mes/.env`

You can also review `virtual-factory/.env` if you need to override hostnames, ports, or later add ERP API keys.

### 4. Start Everything

```bash
make start
```

After the placeholders are replaced, `make start` starts the ERPNext demo, the MES stack, and the virtual factory from the repository root.

The first startup can take a few minutes because the ERP and MES stacks restore seeded data on first boot.

### 5. Open the Local Apps

- Virtual Factory home: `http://localhost:5050`
- Virtual Factory prototype UI: `http://localhost:5050/prototype`
- Virtual Factory API docs: `http://localhost:5050/docs`
- SCADA index: `http://localhost:5050/scada`
- MES Grafana: `http://localhost:3000`
- ERPNext: `http://localhost:8080`

Use the credentials you set in the generated env files:

- ERPNext: `Administrator` / value of `ADMIN_PASSWORD` in `erp/.env`
- Grafana: value of `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` in `mes/.env`

### 6. Create and Run an Order

1. Open `http://localhost:5050/prototype`.
2. Create an order with product `1` (`EV-PM-4C-S`) or `2` (`EV-PM-4C-P`).
3. Open the returned `scada_url`, or browse to `http://localhost:5050/scada`.
4. Start the order from the SCADA page and watch production data flow into MES and MongoDB.

Orders now run in-process inside the virtual factory service. Each order gets its own route under `http://localhost:5050/scada/<order_id>` instead of a dedicated container and dynamic port.

### 7. Stop or Reset the Stack

```bash
make down
```

Stops all three stacks and keeps their data volumes.

```bash
make clear
```

Stops all three stacks and removes their Compose volumes for a clean reset.

## Make Targets

- `make start`: create missing env files, validate placeholders, and start ERP, MES, and virtual factory
- `make down`: stop all three stacks and keep their data
- `make clear`: stop all three stacks and remove their Compose volumes
- `make up-erp` or `make up erp`: start only ERP
- `make up-mes` or `make up mes`: start only MES
- `make up-virtual-factory` or `make up virtual-factory`: start only virtual factory

Per-stack `down-*` and `clear-*` targets are also available in the root `Makefile`.

If you start only `virtual-factory`, it expects ERP on `http://localhost:8080` and MES on `localhost:5432` and `localhost:8086` unless you override those values in `virtual-factory/.env`.

## View Results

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

## ERP Integration

The repository already includes a local ERPNext demo stack, so you do not need a separate ERP install for local use.

If `ERPNEXT_API_KEY` and `ERPNEXT_API_SECRET` are empty in `virtual-factory/.env`, the simulator still runs and falls back to mock sales orders. That is enough for a brand new clone and for exercising the full factory flow locally.

To create real Sales Orders in the local ERPNext demo:

1. Start ERP with `make up-erp` or `make start`.
2. Log in at `http://localhost:8080`.
3. Generate API keys in **Settings -> User -> API Access**.
4. Add the keys to `virtual-factory/.env`:

```bash
ERPNEXT_URL=http://localhost:8080
ERPNEXT_API_KEY=your_api_key_here
ERPNEXT_API_SECRET=your_api_secret_here
```

5. Restart the simulator:

```bash
make down-virtual-factory && make up-virtual-factory
```

## API Reference

Base URL: `http://localhost:5050`

### Order Management

#### Create Order

Creates a new production order, starts an in-process runtime for it, and creates an ERP sales order when API credentials are configured.

```http
POST /api/orders/create
Content-Type: application/json

{
  "product_id": "1",
  "quantity": 10,
  "customer": "H Motors",
  "customer_po": "PO-12345",
  "delivery_date": "2026-03-15"
}
```

**Response:**

```json
{
  "order_id": "ORD-20260227123456",
  "mes_order_id": "123456",
  "sales_order": "SAL-ORD-2026-00002",
  "customer": "H Motors",
  "scada_url": "http://localhost:5050/scada/ORD-20260227123456",
  "container_id": "runtime-ORD-20260227123456",
  "port": 5050,
  "status": "running"
}
```

#### Stop Order

Stops production and shuts down the in-process runtime for that order.

```http
POST /api/orders/stop
Content-Type: application/json

{
  "order_id": "ORD-20260227123456"
}
```

**Response:**

```json
{
  "order_id": "ORD-20260227123456",
  "status": "stopped"
}
```

#### List Active Orders

```http
GET /api/orders
```

**Response:**

```json
{
  "active_orders": [
    {
      "order_id": "ORD-20260227123456",
      "mes_order_id": "123456",
      "product_id": "1",
      "quantity": 10,
      "port": 5050,
      "container_id": "runtime-ORD-20260227123456",
      "status": "running",
      "sales_order": "SAL-ORD-2026-00002",
      "customer": "H Motors"
    }
  ]
}
```

#### Get Order Details

```http
GET /api/orders/{order_id}
```

#### Get System Status

```http
GET /api/status
```

**Response:**

```json
{
  "active_containers": 2,
  "available_ports": null,
  "port_range": "single-service",
  "docker_connected": false,
  "service_mode": "in_process"
}
```

---

### Predictive Maintenance (Laser Welding)

#### Set Thresholds

Set temperature and vibration alert thresholds for an order.

```http
POST /api/machines/laser-welding/thresholds
Content-Type: application/json

{
  "order_id": "ORD-20260227123456",
  "temperature_threshold": 80,
  "vibration_threshold": 50
}
```

**Response:**

```json
{
  "status": "ok",
  "order_id": "ORD-20260227123456",
  "temperature_threshold": 80,
  "vibration_threshold": 50
}
```

#### Get Thresholds

```http
GET /api/machines/laser-welding/thresholds?order_id=ORD-20260227123456
```

#### Send Metrics (Simulate Sensor Values)

Sends current sensor values. Generates alert if value exceeds threshold.

```http
POST /api/machines/laser-welding/metrics
Content-Type: application/json

{
  "order_id": "ORD-20260227123456",
  "temperature": 95,
  "vibration": 45
}
```

**Response:**

```json
{
  "status": "ok",
  "alerts_generated": ["temperature"],
  "temperature": { "value": 95, "threshold": 80, "exceeded": true },
  "vibration": { "value": 45, "threshold": 50, "exceeded": false }
}
```

---

### Machine Events & Alerts

#### Get Machine Events

```http
GET /api/machines/events?order_id=ORD-20260227123456&station=Laser%20Tab%20Welding&limit=50
```

**Response:**

```json
{
  "count": 10,
  "events": [
    {
      "event_id": "uuid",
      "station": "Laser Tab Welding",
      "batch_id": 1,
      "order_id": "ORD-20260227123456",
      "metrics": { "laser_power_w": 800, "weld_ok": true },
      "ts": "2026-02-27T12:00:00Z"
    }
  ]
}
```

#### Get Alerts

```http
GET /api/alerts?order_id=ORD-20260227123456
```

**Response:**

```json
{
  "count": 2,
  "alerts": [
    {
      "alert_id": "uuid",
      "order_id": "ORD-20260227123456",
      "metric": "temperature",
      "value": 95,
      "threshold": 80,
      "severity": "warning",
      "timestamp": "2026-02-27T12:05:00Z"
    }
  ]
}
```

---

### Multi-User Support

All APIs are scoped by `order_id`, allowing multiple external apps to run simultaneously without interference. Each user creates their own order and all subsequent API calls include their `order_id`.

### Prototype UI

A built-in web UI is available at `http://localhost:5050/prototype` to:

- Create and stop orders
- Open the SCADA page for a running order
- Set predictive maintenance thresholds
- Simulate sensor values with sliders
- View alerts, machine events, and active orders

## Configuration

### Cycle Times

Default station cycle times are defined in `virtual-factory/src/simulation/line_state.py` under `DEFAULT_CYCLE_TIMES_MS`.

### Product Configuration

Products are configured in Libre MES (Postgres):

- Product ID `1`: EV-PM-4C-S (4-cell series)
- Product ID `2`: EV-PM-4C-P (4-cell parallel)

## Troubleshooting

- The first startup is slower than normal because the ERP and MES stacks restore seeded data before they are ready.
- For a clean local reset, run `make clear` and then `make start`.
- Service-specific setup and troubleshooting details live in `erp/README.md`, `mes/README.md`, and `virtual-factory/README.md`.

## Roadmap

## License

MIT License - see LICENSE file

## Contact

For questions or support, reach out to humza.akhtar@mongodb.com
