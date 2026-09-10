from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from api.routes.machines import router as machines_router
from api.routes.metrics import router as metrics_router
from api.routes.orders import router as orders_router
from api.routes.scada import router as scada_router
from api.routes.system import router as system_router
from config import Settings, get_settings
from integrations.erp import ErpGateway
from integrations.influx import InfluxGateway
from integrations.mongo import MongoStore
from integrations.mqtt import MqttGateway
from runtime.lifecycle import BackgroundWorkers
from runtime.registry import RuntimeRegistry
from services.aggregation_service import AggregationService
from services.alert_service import AlertService
from services.machine_service import MachineService
from services.order_service import OrderService
from simulation.line_state import STATIONS


def create_app(
    settings: Settings | None = None,
    *,
    start_workers: bool | None = None,
    initialize_storage: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    mongo = MongoStore(settings)
    mqtt_gateway = MqttGateway(settings)
    influx_gateway = InfluxGateway(settings)
    erp_gateway = ErpGateway(settings)
    machine_service = MachineService(mongo)
    registry = RuntimeRegistry(
        publish_event=mqtt_gateway.publish_event,
        publish_state=mqtt_gateway.publish_state,
        laser_welding_quality_ok=machine_service.laser_welding_quality_ok,
    )
    aggregation_service = AggregationService(mongo)
    alert_service = AlertService(machine_service)
    order_service = OrderService(settings, mongo, registry, influx_gateway, erp_gateway)
    registry.set_on_order_completed(order_service.handle_order_completed)
    workers = BackgroundWorkers(settings, mongo, mqtt_gateway, influx_gateway, aggregation_service)

    effective_start_workers = settings.enable_background_workers if start_workers is None else start_workers

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if initialize_storage:
            mongo.ensure_indexes()
            order_service.reconcile_stale_orders()
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        if effective_start_workers:
            workers.start()
        yield
        registry.shutdown()
        workers.stop()
        mqtt_gateway.stop()

    app = FastAPI(
        title="Virtual Factory Simulator",
        description="Single-service virtual factory simulator with multi-order runtimes",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.mount("/static", StaticFiles(directory=settings.static_dir), name="static")
    app.state.settings = settings
    app.state.mongo = mongo
    app.state.registry = registry
    app.state.order_service = order_service
    app.state.machine_service = machine_service
    app.state.alert_service = alert_service
    app.state.aggregation_service = aggregation_service
    app.state.workers = workers
    app.state.templates = Jinja2Templates(directory=str(settings.templates_dir))
    app.state.stations = STATIONS

    app.include_router(system_router)
    app.include_router(orders_router)
    app.include_router(machines_router)
    app.include_router(metrics_router)
    app.include_router(scada_router)

    return app


app = create_app()
