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
	erp mes virtual-factory

help:
	@printf "Available targets:\n"
	@printf "  make start                Start ERP, MES, and virtual factory\n"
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

up-erp:
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" up -d

up-mes:
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" up -d

up-virtual-factory:
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" -f "$(VF_COMPOSE)" up -d --build

erp: up-erp

mes: up-mes

virtual-factory: up-virtual-factory

start: up-erp up-mes up-virtual-factory

down-erp:
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" down --remove-orphans

down-mes:
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" down --remove-orphans

down-virtual-factory:
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" -f "$(VF_COMPOSE)" down --remove-orphans

down: down-virtual-factory down-mes down-erp

clear-erp:
	$(COMPOSE) --project-name "$(ERP_PROJECT)" --env-file "$(ERP_ENV)" -f "$(ERP_COMPOSE)" down --volumes --remove-orphans

clear-mes:
	$(COMPOSE) --project-name "$(MES_PROJECT)" --env-file "$(MES_ENV)" -f "$(MES_COMPOSE)" down --volumes --remove-orphans

clear-virtual-factory:
	$(COMPOSE) --project-name "$(VF_PROJECT)" --env-file "$(VF_ENV)" -f "$(VF_COMPOSE)" down --volumes --remove-orphans

clear: clear-virtual-factory clear-mes clear-erp
