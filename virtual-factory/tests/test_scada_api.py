from __future__ import annotations

import time
from types import SimpleNamespace

from fastapi.testclient import TestClient

from main import create_app
from runtime.models import OrderMetadata


def test_scada_active_orders_page_lists_orders(test_settings):
    app = create_app(test_settings, start_workers=False, initialize_storage=False)
    app.state.order_service.list_orders = lambda: {
        "active_orders": [
            {
                "order_id": "ORD-SCADA",
                "customer": "Demo",
                "sales_order": "SAL-1",
                "scada_path": "/scada/ORD-SCADA",
                "created_at": "2026-03-07T10:00:00Z",
            }
        ]
    }

    with TestClient(app) as client:
        response = client.get("/scada")

    assert response.status_code == 200
    assert "Select an active order" in response.text
    assert 'href="/scada/ORD-SCADA"' in response.text
    assert "SAL-1" in response.text
    assert "Home" not in response.text
    assert "Prototype" not in response.text


def test_missing_scada_order_redirects_to_orders_page(test_settings):
    app = create_app(test_settings, start_workers=False, initialize_storage=False)
    app.state.mongo = SimpleNamespace(
        orders=SimpleNamespace(find_one=lambda *_args, **_kwargs: {"status": "stopped"})
    )

    with TestClient(app) as client:
        response = client.get("/scada/ORD-DONE")

    assert response.status_code == 200
    assert "SCADA Unavailable" in response.text
    assert "already finished" in response.text
    assert 'href="/scada"' in response.text


def test_scada_routes(test_settings):
    app = create_app(test_settings, start_workers=False, initialize_storage=False)
    runtime = app.state.registry.register(
        OrderMetadata(
            order_id="ORD-SCADA",
            mes_order_id="000002",
            product_id="1",
            quantity=1,
            customer="Demo",
            customer_po="PO-1",
            delivery_date="2026-03-10",
        )
    )
    for station in runtime.state.cycle_times_ms:
        runtime.state.cycle_times_ms[station] = 1

    app.state.order_service.start_runtime = lambda order_id: app.state.registry.start_order(order_id).snapshot()
    app.state.order_service.pause_runtime = lambda order_id: app.state.registry.pause_order(order_id).snapshot()

    with TestClient(app) as client:
        page = client.get("/scada/ORD-SCADA")
        assert page.status_code == 200
        assert 'href="/scada"' in page.text

        start = client.post("/scada/ORD-SCADA/api/start")
        assert start.status_code == 200
        time.sleep(0.05)

        state = client.get("/scada/ORD-SCADA/api/state")
        assert state.status_code == 200
        assert state.json()["order_id"] == "ORD-SCADA"

        stop = client.post("/scada/ORD-SCADA/api/stop")
        assert stop.status_code == 200
