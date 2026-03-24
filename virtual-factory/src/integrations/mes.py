from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

import psycopg2
import psycopg2.extras

from config import Settings
from integrations.influx import InfluxGateway
from integrations.mqtt import MqttGateway


class MesPoller:
    def __init__(self, settings: Settings, mqtt_gateway: MqttGateway, influx_gateway: InfluxGateway) -> None:
        self.settings = settings
        self.mqtt_gateway = mqtt_gateway
        self.influx_gateway = influx_gateway
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_order_performance: dict[str, Any] = {}
        self._last_products: dict[str, Any] = {}

    def _pg_conn(self):
        return psycopg2.connect(
            host=self.settings.libre_pg_host,
            port=self.settings.libre_pg_port,
            dbname=self.settings.libre_pg_db,
            user=self.settings.libre_pg_user,
            password=self.settings.libre_pg_pass,
        )

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="mes-poller")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _run(self) -> None:
        print(f"[mes] Polling Libre every {self.settings.mes_poll_interval_sec}s")
        pg_conn = None
        while not self._stop_event.is_set():
            try:
                if pg_conn is None or pg_conn.closed:
                    pg_conn = self._pg_conn()
                self._poll_order_performance()
                self._poll_line_performance()
                self._poll_products(pg_conn)
            except Exception as exc:
                print(f"[mes] Polling error: {exc}")
                if pg_conn is not None:
                    try:
                        pg_conn.close()
                    except Exception:
                        pass
                    pg_conn = None
            self._stop_event.wait(self.settings.mes_poll_interval_sec)
        if pg_conn is not None:
            try:
                pg_conn.close()
            except Exception:
                pass

    def _publish(self, topic: str, payload: dict[str, Any]) -> None:
        self.mqtt_gateway.publish(topic, payload)

    def _poll_order_performance(self) -> None:
        data = self.influx_gateway.query_last_order_performance()
        for (order_id, product_id), point in data.items():
            payload = {
                "event_type": "order_update",
                "source": "mes",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "order": {
                    "id": order_id,
                    "product_id": product_id,
                    "product_desc": point.get("last_product_desc", ""),
                    "line": point.get("last_production_line", ""),
                    "state": point.get("last_order_state", ""),
                    "quantity": int(point.get("last_order_qty", 0) or 0),
                    "issued_qty": int(point.get("last_issued_qty", 0) or 0),
                    "planned_rate": float(point.get("last_setpoint_rate", 0) or 0),
                    "scheduled_start": point.get("last_scheduled_start_datetime"),
                    "actual_start": point.get("last_actual_start_datetime"),
                },
            }
            cache_key = f"{order_id}:{product_id}"
            if self._last_order_performance.get(cache_key) != payload:
                self._publish(f"{self.settings.mqtt_root}/mes/orders/{order_id}", payload)
                self._last_order_performance[cache_key] = payload

    def _poll_line_performance(self) -> None:
        for tags, point in self.influx_gateway.query_last_line_performance():
            payload = {
                "event_type": "line_performance",
                "source": "mes",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "line": f"{tags.get('Site', '')} | {tags.get('Area', '')} | {tags.get('Line', '')}",
                "actual_rate": point.get("actual_rate", 0),
                "planned_rate": point.get("planned_rate", 0),
            }
            topic = f"{self.settings.mqtt_root}/mes/performance/{tags.get('Line', 'unknown')}"
            self._publish(topic, payload)

    def _poll_products(self, pg_conn) -> None:
        with pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM product")
            for product in cur.fetchall():
                product_id = product.get("id")
                if not product_id:
                    continue
                payload = {
                    "event_type": "product_update",
                    "source": "mes",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "product": {
                        "id": product_id,
                        "description": product.get("description", ""),
                        "product_group": product.get("product_group"),
                    },
                }
                cache_key = str(product_id)
                if self._last_products.get(cache_key) != payload:
                    self._publish(f"{self.settings.mqtt_root}/mes/products/{product_id}", payload)
                    self._last_products[cache_key] = payload
