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

.PHONY: help up start start-local start-atlas stop clear \
	up-erp up-mes up-virtual-factory-local up-virtual-factory-atlas \
	stop-erp stop-mes stop-virtual-factory \
	clear-erp clear-mes clear-virtual-factory \
	restart restart-local restart-atlas \
	restart-erp restart-mes restart-virtual-factory restart-virtual-factory-atlas \
	erp mes virtual-factory

help:
	@printf "Available targets:\n"
	@printf "  make start-local          Start ERP, MES, and virtual factory with local MongoDB\n"
	@printf "  make start-atlas          Start ERP, MES, and virtual factory with MongoDB Atlas\n"
	@printf "  make stop                 Stop all stacks and keep volumes\n"
	@printf "  make clear                Stop all stacks and remove volumes\n"
	@printf "  make restart              Restart all stacks (local MongoDB)\n"
	@printf "  make restart-atlas        Restart all stacks (MongoDB Atlas)\n"
	@printf "  make up-erp               Start only ERP (alias: make up erp)\n"
	@printf "  make up-mes               Start only MES (alias: make up mes)\n"
	@printf "  make up-virtual-factory-local Start only virtual factory locally\n"
	@printf "  make up-virtual-factory-atlas Start only virtual factory with Atlas\n"
	@printf "  make stop-erp             Stop only ERP\n"
	@printf "  make stop-mes             Stop only MES\n"
	@printf "  make stop-virtual-factory Stop only virtual factory\n"
	@printf "  make restart-erp          Restart only ERP\n"
	@printf "  make restart-mes          Restart only MES\n"
	@printf "  make restart-virtual-factory       Restart only virtual factory (local)\n"
	@printf "  make restart-virtual-factory-atlas Restart only virtual factory (Atlas)\n"
	@printf "  make clear-erp            Reset only ERP\n"
	@printf "  make clear-mes            Reset only MES\n"
	@printf "  make clear-virtual-factory Reset only virtual factory\n"

up:
	@:

up-erp:
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" up -d

up-mes:
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" up -d

up-virtual-factory-local:
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" --profile local -f "$(VF_COMPOSE)" up -d --build

up-virtual-factory-atlas:
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" --profile atlas -f "$(VF_COMPOSE)" up -d --build

erp: up-erp

mes: up-mes

virtual-factory-local: up-virtual-factory-local

virtual-factory-atlas: up-virtual-factory-atlas

start-local: up-erp up-mes up-virtual-factory-local

start-atlas: up-erp up-mes up-virtual-factory-atlas

start: start-local

stop-erp:
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" down --remove-orphans

stop-mes:
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" down --remove-orphans

stop-virtual-factory:
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" --profile local --profile atlas -f "$(VF_COMPOSE)" down --remove-orphans

stop: stop-virtual-factory stop-mes stop-erp

clear-erp:
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" down --volumes --remove-orphans

clear-mes:
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" down --volumes --remove-orphans

clear-virtual-factory:
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" --profile local --profile atlas -f "$(VF_COMPOSE)" down --volumes --remove-orphans

clear: clear-virtual-factory clear-mes clear-erp

restart-erp: stop-erp up-erp

restart-mes: stop-mes up-mes

restart-virtual-factory: stop-virtual-factory up-virtual-factory-local

restart-virtual-factory-atlas: stop-virtual-factory up-virtual-factory-atlas

restart-local: stop start-local

restart-atlas: stop start-atlas

restart: restart-local
