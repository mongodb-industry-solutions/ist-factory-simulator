from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import requests
from influxdb_client import InfluxDBClient
from influxdb_client.client.write_api import SYNCHRONOUS

from config import Settings


class InfluxGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _client_and_bucket(self) -> tuple[InfluxDBClient, str]:
        token = f"{self.settings.influx_user}:{self.settings.influx_pass}"
        bucket = f"{self.settings.influx_db}/autogen"
        url = f"http://{self.settings.influx_host}:{self.settings.influx_port}"
        client = InfluxDBClient(url=url, token=token, org="-")
        return client, bucket

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def create_mes_order(self, order_id: str, product_id: str, quantity: int) -> str:
        mes_order_id = f"{int(self._now().timestamp() * 1000) % 1000000:06d}"
        client, bucket = self._client_and_bucket()
        now = self._now()
        timestamp_ms = now.timestamp() * 1000
        json_body = [
            {
                "measurement": "OrderPerformance",
                "tags": {"order_id": mes_order_id, "product_id": product_id},
                "time": now.isoformat(),
                "fields": {
                    "issued_qty": 0,
                    "order_qty": float(quantity),
                    "order_state": "running",
                    "setpoint_rate": 60.0,
                    "production_line": f"{self.settings.factory_site} | {self.settings.factory_area} | {self.settings.factory_line}",
                    "scheduled_start_datetime": timestamp_ms,
                    "actual_start_datetime": timestamp_ms,
                    "product_desc": "EV-PM-4C-S" if product_id == "1" else "EV-PM-4C-P",
                    "order_date": now.strftime("%Y-%m-%d"),
                    "planned_changeover_time": "0:02:00",
                    "target_quantity": float(quantity),
                    "scheduled_end_datetime": float(timestamp_ms + (quantity * 60 * 1000)),
                },
            }
        ]
        try:
            with client.write_api(write_options=SYNCHRONOUS) as write_api:
                write_api.write(bucket=bucket, org="-", record=json_body)
        except Exception as exc:
            print(f"[influx] Error creating MES order: {exc}")
        finally:
            client.close()
        return mes_order_id

    def update_mes_order_status(self, mes_order_id: str, status: str, quantity: int = 0, product_id: str = "1") -> None:
        client, bucket = self._client_and_bucket()
        now = self._now()
        fields: dict[str, Any] = {
            "order_state": status,
            "issued_qty": quantity,
            "order_qty": float(quantity),
            "setpoint_rate": 60.0,
            "production_line": f"{self.settings.factory_site} | {self.settings.factory_area} | {self.settings.factory_line}",
            "product_desc": "EV-PM-4C-S" if product_id == "1" else "EV-PM-4C-P",
            "order_date": now.strftime("%Y-%m-%d"),
            "planned_changeover_time": "0:02:00",
        }
        if status == "complete":
            timestamp_ms = now.timestamp() * 1000
            fields.update(
                {
                    "actual_end_datetime": timestamp_ms,
                    "scheduled_start_datetime": timestamp_ms,
                    "scheduled_end_datetime": float(timestamp_ms + (quantity * 60 * 1000)),
                    "target_quantity": float(quantity),
                }
            )
        point = {
            "measurement": "OrderPerformance",
            "tags": {"order_id": mes_order_id, "product_id": product_id},
            "time": now.isoformat(),
            "fields": fields,
        }
        try:
            with client.write_api(write_options=SYNCHRONOUS) as write_api:
                write_api.write(bucket=bucket, org="-", record=[point])
        except Exception as exc:
            print(f"[influx] Error updating MES order: {exc}")
        finally:
            client.close()

    def write_availability(
        self,
        *,
        status: str,
        equipment: str | None = None,
        category: str = "",
        reason: str = "",
        parent_reason: str = "",
        comment: str = "",
    ) -> None:
        flags = {"idle": 0, "stopped": 0, "held": 0, "execute": 0, "complete": 0}
        if status in flags:
            flags[status] = 1
        tags = {"Site": self.settings.factory_site, "Area": self.settings.factory_area, "Line": self.settings.factory_line}
        if equipment:
            tags["equipment"] = equipment
        point = {
            "measurement": "Availability",
            "tags": tags,
            "fields": {
                **flags,
                "status": status,
                "category": category,
                "reason": reason,
                "parentReason": parent_reason,
                "comment": comment,
            },
            "time": self._now().isoformat(),
        }
        client, bucket = self._client_and_bucket()
        try:
            with client.write_api(write_options=SYNCHRONOUS) as write_api:
                write_api.write(bucket=bucket, org="-", record=[point])
        except Exception as exc:
            print(f"[influx] Error writing availability: {exc}")
        finally:
            client.close()

    def write_performance(self, *, status: str, planned_rate: float, actual_rate: float, equipment: str | None = None) -> None:
        flags = {"idle": 0, "stopped": 0, "held": 0, "execute": 0, "complete": 0}
        if status in flags:
            flags[status] = 1
        tags = {"Site": self.settings.factory_site, "Area": self.settings.factory_area, "Line": self.settings.factory_line}
        if equipment:
            tags["equipment"] = equipment
        point = {
            "measurement": "Performance",
            "tags": tags,
            "fields": {
                **flags,
                "status": status,
                "planned_rate": float(planned_rate),
                "actual_rate": float(actual_rate),
            },
            "time": self._now().isoformat(),
        }
        client, bucket = self._client_and_bucket()
        try:
            with client.write_api(write_options=SYNCHRONOUS) as write_api:
                write_api.write(bucket=bucket, org="-", record=[point])
        except Exception as exc:
            print(f"[influx] Error writing performance: {exc}")
        finally:
            client.close()

    def write_quality(self, good_qty: int) -> None:
        point = {
            "measurement": "Quality",
            "tags": {"Site": self.settings.factory_site, "Area": self.settings.factory_area, "Line": self.settings.factory_line},
            "fields": {"Temp": int(good_qty)},
            "time": self._now().isoformat(),
        }
        client, bucket = self._client_and_bucket()
        try:
            with client.write_api(write_options=SYNCHRONOUS) as write_api:
                write_api.write(bucket=bucket, org="-", record=[point])
        except Exception as exc:
            print(f"[influx] Error writing quality: {exc}")
        finally:
            client.close()

    def write_order_performance(self, order_context: dict[str, Any], issued_qty: int, *, state: str = "running") -> None:
        now = self._now()
        fields: dict[str, Any] = {
            "issued_qty": int(issued_qty),
            "order_qty": float(order_context.get("order_qty", 0)),
            "order_state": state,
            "setpoint_rate": float(order_context.get("planned_rate", 60.0)),
            "production_line": order_context.get(
                "production_line",
                f"{self.settings.factory_site} | {self.settings.factory_area} | {self.settings.factory_line}",
            ),
            "scheduled_start_datetime": float(order_context.get("scheduled_start_datetime", now.timestamp() * 1000)),
            "actual_start_datetime": float(order_context.get("actual_start_datetime", now.timestamp() * 1000)),
            "product_desc": order_context.get("product_desc", "EV-PM-4C-S"),
            "order_date": order_context.get("order_date", now.strftime("%Y-%m-%d")),
            "planned_changeover_time": order_context.get("planned_changeover_time", "0:02:00"),
        }
        if state == "complete":
            fields["actual_end_datetime"] = float(now.timestamp() * 1000)
        point = {
            "measurement": "OrderPerformance",
            "tags": {"order_id": order_context["order_id"], "product_id": order_context["product_id"]},
            "fields": fields,
            "time": now.isoformat(),
        }
        client, bucket = self._client_and_bucket()
        try:
            with client.write_api(write_options=SYNCHRONOUS) as write_api:
                write_api.write(bucket=bucket, org="-", record=[point])
        except Exception as exc:
            print(f"[influx] Error writing order performance: {exc}")
        finally:
            client.close()

    def query_last_order_performance(self) -> dict[tuple[str, str], dict[str, Any]]:
        query = "SELECT last(*) FROM OrderPerformance GROUP BY order_id, product_id"
        url = f"http://{self.settings.influx_host}:{self.settings.influx_port}/query"
        auth = (self.settings.influx_user, self.settings.influx_pass)
        params = {"db": self.settings.influx_db, "q": query}
        results: dict[tuple[str, str], dict[str, Any]] = {}
        try:
            resp = requests.get(url, params=params, auth=auth)
            resp.raise_for_status()
            data = resp.json()
            for result in data.get("results", []):
                for series in result.get("series", []):
                    tags = series.get("tags", {})
                    order_id = tags.get("order_id")
                    product_id = tags.get("product_id")
                    if not order_id or not product_id:
                        continue
                    cols = series.get("columns", [])
                    vals = series.get("values", [])
                    if vals:
                        results[(order_id, product_id)] = dict(zip(cols, vals[0]))
        except Exception as exc:
            print(f"[influx] Error querying order performance: {exc}")
        return results

    def query_last_line_performance(self) -> list[tuple[dict[str, str], dict[str, Any]]]:
        query = """
            SELECT last(actual_rate) as actual_rate, last(planned_rate) as planned_rate
            FROM Performance
            WHERE time > now() - 15m
            GROUP BY Site, Area, Line
        """
        url = f"http://{self.settings.influx_host}:{self.settings.influx_port}/query"
        auth = (self.settings.influx_user, self.settings.influx_pass)
        params = {"db": self.settings.influx_db, "q": query}
        rows: list[tuple[dict[str, str], dict[str, Any]]] = []
        try:
            resp = requests.get(url, params=params, auth=auth)
            resp.raise_for_status()
            data = resp.json()
            for result in data.get("results", []):
                for series in result.get("series", []):
                    tags = series.get("tags", {})
                    cols = series.get("columns", [])
                    vals = series.get("values", [])
                    if vals:
                        rows.append((tags, dict(zip(cols, vals[0]))))
        except Exception as exc:
            print(f"[influx] Error querying line performance: {exc}")
        return rows
