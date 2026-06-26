from __future__ import annotations

import pytest

from runtime.models import OrderMetadata
from runtime.registry import RuntimeRegistry
from services.order_service import OrderService


class FakeOrdersCollection:
    def __init__(self, rows: list[dict]):
        self.rows = rows

    def find(self, query: dict, projection: dict) -> list[dict]:
        statuses = set(query.get("status", {}).get("$in", []))
        projected_rows = []
        for row in self.rows:
            if row.get("status") not in statuses:
                continue
            projected = {}
            for key, enabled in projection.items():
                if enabled and key in row:
                    projected[key] = row[key]
            projected_rows.append(projected)
        return projected_rows


class FakeMongo:
    def __init__(self, rows: list[dict]):
        self.orders = FakeOrdersCollection(rows)


class DummyGateway:
    pass


class FakeInfluxGateway:
    def create_mes_order(self, order_id: str, product_id: str, quantity: int) -> str:
        return "000001"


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
