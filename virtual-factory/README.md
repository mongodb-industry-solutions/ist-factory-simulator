# Virtual Factory

This refactor turns the virtual factory into a single `FastAPI` service that runs:

- the order API
- the per-order SCADA frontend
- the in-process multi-order simulation runtime
- the MQTT, MongoDB, MES/Influx, and aggregation workers

`mosquitto` and `mongodb` remain separate services in Docker Compose.

## Structure

```text
virtual-factory/
  docker-compose.yml
  Dockerfile
  pyproject.toml
  src/
    main.py
    api/routes/
    runtime/
    simulation/
    integrations/
    services/
    web/
  tests/
```

## Local Development

1. Create the environment and install dependencies:

```bash
uv sync
```

2. Copy the env file and adjust endpoints if needed:

```bash
cp .env.example .env
```

3. Run the simulator service:

```bash
PYTHONPATH=src uv run uvicorn main:app --host 0.0.0.0 --port 5050
```

4. Open:

- API root: `http://localhost:5050/`
- FastAPI docs: `http://localhost:5050/docs`
- Testing prototype: `http://localhost:5050/prototype`
- SCADA page for an order after creation: `http://localhost:5050/scada/<order_id>`

## Docker Compose

Start the local stack:

```bash
docker compose up --build
```

This starts:

- `mongodb`
- `mongodb-rs-init`
- `mosquitto`
- `simulator`

The `simulator` container connects to Libre MES and ERP through the host-published ports.
By default the compose file maps those integrations to `host.docker.internal`, while MongoDB and Mosquitto stay on the local compose network.

If your MES or ERP ports/hosts differ, set these in `virtual-factory/.env` before starting the stack:

- `SIMULATOR_INFLUX_HOST`
- `SIMULATOR_LIBRE_PG_HOST`
- `SIMULATOR_ERPNEXT_URL`

For the default `mes/.env.example`, the expected published ports are:

- Postgres: `5432`
- InfluxDB: `8086`

## Key Changes

- Replaced Flask entrypoints with one `FastAPI` app.
- Replaced Docker-spawned per-order SCADA containers with in-process order runtimes.
- Moved SCADA UI into template and static files.
- Switched package management from `requirements.txt` to `uv`.
- Made the bridge and aggregation logic explicitly `order_id` aware.

## Main Endpoints

- `POST /api/orders/create`
- `POST /api/orders/stop`
- `GET /api/orders`
- `GET /api/orders/{order_id}`
- `GET /api/status`
- `GET /scada/{order_id}`
- `GET /scada/{order_id}/api/state`
- `POST /scada/{order_id}/api/start`
- `POST /scada/{order_id}/api/stop`
- `POST /api/machines/laser-welding/thresholds`
- `GET /api/machines/laser-welding/thresholds`
- `POST /api/machines/laser-welding/metrics`
- `GET /api/machines/events`
- `GET /api/alerts`
