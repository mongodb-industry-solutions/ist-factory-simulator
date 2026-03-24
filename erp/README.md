# ERP Demo Setup

This directory contains a self-contained ERPNext demo that restores a preloaded site automatically with Docker Compose.

The committed demo data includes:
- customer data
- bills of materials
- sales orders

## Prerequisites

- Docker Desktop or Docker Engine with Compose
- about 4 GB of RAM available

## Quick Start

1. Copy the example environment file:

```bash
cp erp/.env.example erp/.env
```

2. Start the demo:

```bash
docker compose -f erp/docker-compose.yml up -d
```

3. Follow the bootstrap logs until the restore finishes:

```bash
docker compose -f erp/docker-compose.yml logs -f configurator
```

Wait until you see `ERPNext setup complete and data restored!`.

4. Open [http://localhost:8080](http://localhost:8080).

## Login

- Username: `Administrator`
- Password: the value of `ADMIN_PASSWORD` in `erp/.env`

If you use the committed `erp/.env.example` values, the default login is `Administrator` / `admin`.

## Reset From Scratch

If you want to reseed the demo from the committed backups, run:

```bash
docker compose -f erp/docker-compose.yml down
docker volume rm erp_erp-site-data
docker compose -f erp/docker-compose.yml up -d
```

## Public Repo Notes

This repo is set up so a user can clone it and start the demo immediately.

Files intentionally kept out of git:
- `erp/.env`
- `erp/backups/*-site_config_backup.json`
- compressed local backup copies such as `erp/backups/*.sql.gz`

Files required by the current automated restore flow:
- `erp/backups/20260305_133141-frontend-database.sql`
- `erp/backups/20260305_133141-frontend-files.tar`
- `erp/backups/20260305_133141-frontend-private-files.tar`

The compose bootstrap restores the SQL dump, re-applies the demo admin password from `erp/.env`, restores the file archives, and runs `bench migrate`.

## Troubleshooting

Check service status:

```bash
docker compose -f erp/docker-compose.yml ps
```

Follow bootstrap logs:

```bash
docker compose -f erp/docker-compose.yml logs -f configurator
```

If the UI is not responding after startup:

```bash
docker compose -f erp/docker-compose.yml logs --tail 100 frontend
docker compose -f erp/docker-compose.yml logs --tail 100 backend
```
