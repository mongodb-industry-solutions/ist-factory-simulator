from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


def _get_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    public_base_url: str

    mqtt_host: str
    mqtt_port: int
    mqtt_user: str
    mqtt_pass: str
    mqtt_root: str
    mqtt_qos: int
    mqtt_retain: bool

    mongo_uri: str
    mongo_db: str
    mongo_events_collection: str

    influx_host: str
    influx_port: int
    influx_db: str
    influx_user: str
    influx_pass: str

    libre_pg_host: str
    libre_pg_port: int
    libre_pg_db: str
    libre_pg_user: str
    libre_pg_pass: str
    mes_poll_interval_sec: int

    factory_site: str
    factory_area: str
    factory_line: str

    erpnext_url: str
    erpnext_api_key: str
    erpnext_api_secret: str

    erp_web_url: str
    mes_web_url: str

    enable_background_workers: bool
    data_dir: Path
    templates_dir: Path
    static_dir: Path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv()
    package_dir = Path(__file__).resolve().parent
    return Settings(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "5050")),
        public_base_url=os.getenv("PUBLIC_BASE_URL", "http://localhost:5050"),
        mqtt_host=os.getenv("MQTT_HOST", "localhost"),
        mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
        mqtt_user=os.getenv("MQTT_USER", ""),
        mqtt_pass=os.getenv("MQTT_PASS", ""),
        mqtt_root=os.getenv("MQTT_ROOT", "factory/ev-line"),
        mqtt_qos=int(os.getenv("MQTT_QOS", "1")),
        mqtt_retain=_get_bool("MQTT_RETAIN", False),
        mongo_uri=os.getenv("MONGO_URI", os.getenv("MONGODB_URI", "mongodb://localhost:27017/")),
        mongo_db=os.getenv("MONGO_DB", os.getenv("MONGODB_DB", "factory_sim")),
        mongo_events_collection=os.getenv("MONGO_EVENTS_COLLECTION", os.getenv("MONGODB_COLL", "machine_events")),
        influx_host=os.getenv("INFLUX_HOST", "localhost"),
        influx_port=int(os.getenv("INFLUX_PORT", "8086")),
        influx_db=os.getenv("INFLUXDB_DB", "smart_factory"),
        influx_user=os.getenv("INFLUXDB_USER", ""),
        influx_pass=os.getenv("INFLUXDB_USER_PASSWORD", ""),
        libre_pg_host=os.getenv("LIBRE_PG_HOST", "localhost"),
        libre_pg_port=int(os.getenv("LIBRE_PG_PORT", "5432")),
        libre_pg_db=os.getenv("LIBRE_PG_DB", "smartfactory"),
        libre_pg_user=os.getenv("LIBRE_PG_USER", "postgres"),
        libre_pg_pass=os.getenv("LIBRE_PG_PASS", "postgres"),
        mes_poll_interval_sec=int(os.getenv("MES_POLL_INTERVAL", "10")),
        factory_site=os.getenv("FACTORY_SITE", "Site"),
        factory_area=os.getenv("FACTORY_AREA", "Area"),
        factory_line=os.getenv("FACTORY_LINE", "Line"),
        erpnext_url=os.getenv("ERPNEXT_URL", "http://localhost:8080"),
        erpnext_api_key=os.getenv("ERPNEXT_API_KEY", ""),
        erpnext_api_secret=os.getenv("ERPNEXT_API_SECRET", ""),
        erp_web_url=os.getenv("ERP_WEB_URL", "http://localhost:8080"),
        mes_web_url=os.getenv("MES_WEB_URL", "http://localhost:3000"),
        enable_background_workers=_get_bool("ENABLE_BACKGROUND_WORKERS", True),
        data_dir=package_dir / "data",
        templates_dir=package_dir / "web" / "templates",
        static_dir=package_dir / "web" / "static",
    )
