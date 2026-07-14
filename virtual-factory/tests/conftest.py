from __future__ import annotations

from pathlib import Path

import pytest

from config import Settings


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    package_dir = Path(__file__).resolve().parents[1] / "src"
    return Settings(
        host="127.0.0.1",
        port=5050,
        public_base_url="http://localhost:5050",
        mqtt_host="localhost",
        mqtt_port=1883,
        mqtt_user="",
        mqtt_pass="",
        mqtt_root="factory/ev-line",
        mqtt_qos=1,
        mqtt_retain=False,
        mongo_uri="mongodb://localhost:27017/",
        mongo_db="factory_sim_test",
        mongo_events_collection="machine_events",
        influx_host="localhost",
        influx_port=8086,
        influx_db="smart_factory",
        influx_user="",
        influx_pass="",
        libre_pg_host="localhost",
        libre_pg_port=5432,
        libre_pg_db="smartfactory",
        libre_pg_user="postgres",
        libre_pg_pass="postgres",
        mes_poll_interval_sec=10,
        factory_site="Site",
        factory_area="Area",
        factory_line="Line",
        erpnext_url="http://localhost:8080",
        erpnext_api_key="",
        erpnext_api_secret="",
        erp_web_url="http://localhost:8080",
        mes_web_url="http://localhost:3000",
        enable_background_workers=False,
        data_dir=tmp_path / "data",
        templates_dir=package_dir / "web" / "templates",
        static_dir=package_dir / "web" / "static",
    )
