from __future__ import annotations

import pytest

from runtime.models import OrderMetadata
from runtime.registry import RuntimeRegistry
from services.order_service import OrderService


class FakeOrdersCollection:
    def __init__(self, rows: list[dict]):
        self.rows = rows
        self.updates: list[tuple[dict, dict, bool]] = []

    @staticmethod
    def _get(row: dict, key: str):
        value = row
        for part in key.split("."):
            if not isinstance(value, dict):
                return None
            value = value.get(part)
        return value

    @staticmethod
    def _set(row: dict, key: str, value) -> None:
        target = row
        parts = key.split(".")
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value

    def _matches(self, row: dict, query: dict) -> bool:
        for key, expected in query.items():
            value = self._get(row, key)
            if isinstance(expected, dict) and "$in" in expected:
                if value not in expected["$in"]:
                    return False
            elif value != expected:
                return False
        return True

    def find(self, query: dict, projection: dict | None = None) -> list[dict]:
        statuses = set(query.get("status", {}).get("$in", []))
        projected_rows = []
        for row in self.rows:
            if statuses and row.get("status") not in statuses:
                continue
            if not self._matches(row, query):
                continue
            if projection is None:
                projected_rows.append(dict(row))
                continue
            projected = {}
            for key, enabled in projection.items():
                if enabled and key in row:
                    projected[key] = row[key]
            projected_rows.append(projected)
        return projected_rows

    def find_one(self, query: dict) -> dict | None:
        for row in self.rows:
            if self._matches(row, query):
                return row
        return None

    def update_one(self, query: dict, update: dict, upsert: bool = False) -> None:
        self.updates.append((query, update, upsert))
        row = self.find_one(query)
        if row is None:
            if not upsert:
                return
            row = {}
            self.rows.append(row)
        for key, value in update.get("$set", {}).items():
            self._set(row, key, value)

    def count_documents(self, query: dict) -> int:
        return len(self.find(query))


class FakeMongo:
    def __init__(self, rows: list[dict], current_rows: list[dict] | None = None):
        self.orders = FakeOrdersCollection(rows)
        self.orders_current = FakeOrdersCollection(current_rows or [])


class DummyGateway:
    pass


class FakeInfluxGateway:
    def __init__(self) -> None:
        self.status_updates: list[tuple[str, str, int, str]] = []

    def create_mes_order(self, order_id: str, product_id: str, quantity: int) -> str:
        return "000001"

    def update_mes_order_status(self, mes_order_id: str, status: str, quantity: int = 0, product_id: str = "1") -> None:
        self.status_updates.append((mes_order_id, status, quantity, product_id))


class FailingCreateErpGateway:
    def create_sales_order(self, **_kwargs):
        return {"success": False, "error": "ERP unavailable"}


class FailingSubmitErpGateway:
    def create_sales_order(self, **_kwargs):
        return {
            "success": True,
            "sales_order": "SAL-1",
            "customer": "Demo Customer",
            "delivery_date": "2026-03-10",
        }

    def submit_sales_order(self, _sales_order_name: str):
        return {"success": False, "error": "Submit failed"}


def test_list_orders_only_returns_live_runtimes(test_settings):
    registry = RuntimeRegistry(
        publish_event=lambda _event: None,
        publish_state=lambda _state: None,
    )
    registry.register(
        OrderMetadata(
            order_id="ORD-RUNNING",
            mes_order_id="000001",
            product_id="1",
            quantity=1,
            customer="Demo",
            customer_po="PO-1",
            delivery_date="2026-03-10",
        )
    )
    registry.register(
        OrderMetadata(
            order_id="ORD-PAUSED",
            mes_order_id="000002",
            product_id="1",
            quantity=1,
            customer="Demo",
            customer_po="PO-2",
            delivery_date="2026-03-10",
        )
    )

    mongo = FakeMongo(
        [
            {
                "order_id": "ORD-RUNNING",
                "status": "running",
                "customer": "Demo",
                "sales_order": "SAL-1",
                "scada_path": "/scada/ORD-RUNNING",
            },
            {
                "order_id": "ORD-PAUSED",
                "status": "paused",
                "customer": "Demo",
                "sales_order": "SAL-2",
                "scada_path": "/scada/ORD-PAUSED",
            },
            {
                "order_id": "ORD-STALE",
                "status": "running",
                "customer": "Demo",
                "sales_order": "SAL-3",
                "scada_path": "/scada/ORD-STALE",
            },
            {
                "order_id": "ORD-COMPLETE",
                "status": "stopped",
                "customer": "Demo",
                "sales_order": "SAL-4",
                "scada_path": "/scada/ORD-COMPLETE",
            },
        ]
    )

    service = OrderService(test_settings, mongo, registry, DummyGateway(), DummyGateway())

    result = service.list_orders()

    assert result == {
        "active_orders": [
            {
                "order_id": "ORD-RUNNING",
                "customer": "Demo",
                "sales_order": "SAL-1",
                "scada_path": "/scada/ORD-RUNNING",
            },
            {
                "order_id": "ORD-PAUSED",
                "customer": "Demo",
                "sales_order": "SAL-2",
                "scada_path": "/scada/ORD-PAUSED",
            },
        ]
    }


def test_create_order_raises_when_erp_creation_fails(test_settings):
    registry = RuntimeRegistry(
        publish_event=lambda _event: None,
        publish_state=lambda _state: None,
    )
    service = OrderService(test_settings, FakeMongo([]), registry, FakeInfluxGateway(), FailingCreateErpGateway())

    with pytest.raises(RuntimeError, match="Failed to create ERP sales order: ERP unavailable"):
        service.create_order({"product_id": "1", "quantity": 1, "customer": "Demo Customer"})


def test_create_order_raises_when_erp_submit_fails(test_settings):
    registry = RuntimeRegistry(
        publish_event=lambda _event: None,
        publish_state=lambda _state: None,
    )
    service = OrderService(test_settings, FakeMongo([]), registry, FakeInfluxGateway(), FailingSubmitErpGateway())

    with pytest.raises(RuntimeError, match="Failed to submit ERP sales order: Submit failed"):
        service.create_order({"product_id": "1", "quantity": 1, "customer": "Demo Customer"})


def test_handle_order_completed_finalizes_mongo_and_mes(test_settings):
    registry = RuntimeRegistry(
        publish_event=lambda _event: None,
        publish_state=lambda _state: None,
    )
    influx = FakeInfluxGateway()
    mongo = FakeMongo(
        [{"order_id": "ORD-DONE", "mes_order_id": "000123", "product_id": "1", "quantity": 2, "status": "running"}],
        [{"order": {"order_id": "ORD-DONE", "state": "running"}}],
    )
    service = OrderService(test_settings, mongo, registry, influx, DummyGateway())

    service.handle_order_completed("ORD-DONE")

    assert influx.status_updates == [("000123", "complete", 2, "1")]
    assert mongo.orders.rows[0]["status"] == "stopped"
    assert mongo.orders_current.rows[0]["order"]["state"] == "complete"


def test_reconcile_stale_orders_completes_only_orders_without_runtime(test_settings):
    registry = RuntimeRegistry(
        publish_event=lambda _event: None,
        publish_state=lambda _state: None,
    )
    registry.register(
        OrderMetadata(
            order_id="ORD-LIVE",
            mes_order_id="000002",
            product_id="1",
            quantity=1,
            customer="Demo",
            customer_po="PO-2",
            delivery_date="2026-03-10",
        )
    )
    influx = FakeInfluxGateway()
    mongo = FakeMongo(
        [
            {"order_id": "ORD-STALE", "mes_order_id": "000001", "product_id": "1", "quantity": 3, "status": "running"},
            {"order_id": "ORD-LIVE", "mes_order_id": "000002", "product_id": "1", "quantity": 1, "status": "running"},
        ],
        [
            {"order": {"order_id": "ORD-STALE", "state": "running"}},
            {"order": {"order_id": "ORD-LIVE", "state": "running"}},
        ],
    )
    service = OrderService(test_settings, mongo, registry, influx, DummyGateway())

    assert service.reconcile_stale_orders() == 1

    assert influx.status_updates == [("000001", "complete", 3, "1")]
    assert mongo.orders.rows[0]["status"] == "stopped"
    assert mongo.orders.rows[1]["status"] == "running"
    assert mongo.orders_current.rows[0]["order"]["state"] == "complete"
    assert mongo.orders_current.rows[1]["order"]["state"] == "running"
