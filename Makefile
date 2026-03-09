SHELL := /bin/bash

COMPOSE := docker compose

ERP_PROJECT := factory-erp
ERP_ENV := erp/.env
ERP_ENV_EXAMPLE := erp/.env.example
ERP_COMPOSE := erp/docker-compose.yml

MES_PROJECT := factory-mes
MES_ENV := mes/.env
MES_ENV_EXAMPLE := mes/.env.example
MES_COMPOSE := mes/docker-compose.yml

VF_PROJECT := factory-virtual-factory
VF_ENV := virtual-factory/.env
VF_ENV_EXAMPLE := virtual-factory/.env.example
VF_COMPOSE := virtual-factory/docker-compose.yml

.DEFAULT_GOAL := help

.PHONY: help up start down clear \
	up-erp up-mes up-virtual-factory \
	down-erp down-mes down-virtual-factory \
	clear-erp clear-mes clear-virtual-factory \
	erp mes virtual-factory \
	ensure-erp-env ensure-mes-env ensure-virtual-factory-env \
	validate-erp-env validate-mes-env

help:
	@printf "Available targets:\n"
	@printf "  make start                Create missing env files and start all stacks\n"
	@printf "  make down                 Stop all stacks and keep volumes\n"
	@printf "  make clear                Stop all stacks and remove volumes\n"
	@printf "  make up-erp               Start only ERP (alias: make up erp)\n"
	@printf "  make up-mes               Start only MES (alias: make up mes)\n"
	@printf "  make up-virtual-factory   Start only virtual factory (alias: make up virtual-factory)\n"
	@printf "  make down-erp             Stop only ERP\n"
	@printf "  make down-mes             Stop only MES\n"
	@printf "  make down-virtual-factory Stop only virtual factory\n"
	@printf "  make clear-erp            Reset only ERP\n"
	@printf "  make clear-mes            Reset only MES\n"
	@printf "  make clear-virtual-factory Reset only virtual factory\n"

up:
	@:

ensure-erp-env:
	@if [ ! -f "$(ERP_ENV)" ]; then cp "$(ERP_ENV_EXAMPLE)" "$(ERP_ENV)"; echo "Created $(ERP_ENV) from $(ERP_ENV_EXAMPLE)"; fi

ensure-mes-env:
	@if [ ! -f "$(MES_ENV)" ]; then cp "$(MES_ENV_EXAMPLE)" "$(MES_ENV)"; echo "Created $(MES_ENV) from $(MES_ENV_EXAMPLE)"; fi

ensure-virtual-factory-env:
	@if [ ! -f "$(VF_ENV)" ]; then cp "$(VF_ENV_EXAMPLE)" "$(VF_ENV)"; echo "Created $(VF_ENV) from $(VF_ENV_EXAMPLE)"; fi

validate-erp-env:
	@if grep -Fq '<your-password>' "$(ERP_ENV)"; then \
		echo "Update placeholder values in $(ERP_ENV) before starting ERP."; \
		exit 1; \
	fi

validate-mes-env:
	@if grep -Fq '<your-password>' "$(MES_ENV)"; then \
		echo "Update placeholder values in $(MES_ENV) before starting MES."; \
		exit 1; \
	fi

up-erp: ensure-erp-env validate-erp-env
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" up -d

up-mes: ensure-mes-env validate-mes-env
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" up -d

up-virtual-factory: ensure-virtual-factory-env
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" -f "$(VF_COMPOSE)" up -d --build

erp: up-erp

mes: up-mes

virtual-factory: up-virtual-factory

start: up-erp up-mes up-virtual-factory

down-erp: ensure-erp-env
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" down --remove-orphans

down-mes: ensure-mes-env
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" down --remove-orphans

down-virtual-factory: ensure-virtual-factory-env
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" -f "$(VF_COMPOSE)" down --remove-orphans

down: down-virtual-factory down-mes down-erp

clear-erp: ensure-erp-env
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" down --volumes --remove-orphans

clear-mes: ensure-mes-env
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" down --volumes --remove-orphans

clear-virtual-factory: ensure-virtual-factory-env
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" -f "$(VF_COMPOSE)" down --volumes --remove-orphans

clear: clear-virtual-factory clear-mes clear-erp
