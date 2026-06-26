# MES

This folder contains the MES Docker Compose stack plus seed backups for PostgreSQL and InfluxDB.

The stack is designed to start with a single command. A one-shot `configurator` container restores the seed data automatically on first boot, then the application services start.

## Structure

- `docker-compose.yml`: the only Compose file used for MES
- `.env.example`: committed template for local configuration
- `.env`: local secrets and port overrides for MES
- `backups/postgres/libre_postgres_backup.sql`: PostgreSQL seed data
- `backups/influx/`: portable InfluxDB backup files

## Prerequisites

- Docker Desktop or Docker Engine with `docker compose`

## Environment File

Create your local env file from the example:

```bash
cp mes/.env.example mes/.env
```

Then update the placeholder password values in `mes/.env`:

- `POSTGRES_PASSWORD=<your-password>`
- `INFLUXDB_USER_PASSWORD=<your-password>`
- `GRAFANA_ADMIN_PASSWORD=<your-password>`

All values in `mes/.env.example` are required. The Compose file does not provide fallbacks.

The local `mes/.env` file is meant for deployment-specific secrets and should not be committed.

Because the Compose file is usually launched from the repository root with `-f mes/docker-compose.yml`, pass the env file explicitly.

## Start MES

From the repository root:

```bash
docker compose --env-file mes/.env -f mes/docker-compose.yml up -d
```

What happens automatically:

- `postgres` starts with the base Libre image
- `configurator` waits for PostgreSQL, recreates `smartfactory`, and restores the PostgreSQL dump from `backups/postgres/`
- `configurator` restores the InfluxDB backup from `backups/influx/`
- `influx`, `postREST`, and `grafana` start after bootstrap completes

## Access

- Grafana: `http://127.0.0.1:3000`
- PostgREST: `http://127.0.0.1:5436`
- PostgreSQL: `127.0.0.1:5432`
- InfluxDB: `127.0.0.1:8086`

Grafana anonymous access is enabled by default with the `Viewer` role so the simulator home page can open MES dashboards without prompting for login.

Use the Grafana admin credentials from `mes/.env` when you need to edit or create dashboards:

- Username: `GRAFANA_ADMIN_USER`
- Password: `GRAFANA_ADMIN_PASSWORD`

## Useful Commands

Start MES:

```bash
docker compose --env-file mes/.env -f mes/docker-compose.yml up -d
```

Stop and remove the MES containers and network:

```bash
docker compose --env-file mes/.env -f mes/docker-compose.yml down
```

Remove MES volumes as well for a fully clean reset:

```bash
docker compose --env-file mes/.env -f mes/docker-compose.yml down
docker volume rm mes_bootstrap_state mes_grafana_plugins mes_grafana_provisioning mes_influx_data mes_postgres_data
```

Bring it back up again after a reset:

```bash
docker compose --env-file mes/.env -f mes/docker-compose.yml up -d
```

Check service status:

```bash
docker compose --env-file mes/.env -f mes/docker-compose.yml ps
```

Follow logs:

```bash
docker compose --env-file mes/.env -f mes/docker-compose.yml logs -f
```

## Notes

- The first startup takes longer because the configurator restores both databases.
- If the named volumes already exist, the configurator skips the restore.
- To force a fresh restore, remove the MES volumes and start again.
- The published ports are bound to `127.0.0.1`, so the stack is only exposed locally by default.
