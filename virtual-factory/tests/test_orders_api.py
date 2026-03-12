from __future__ import annotations

from fastapi.testclient import TestClient

from main import create_app


def test_create_order_endpoint(test_settings):
    app = create_app(test_settings, start_workers=False, initialize_storage=False)

    expected = {
        "order_id": "ORD-TEST",
        "mes_order_id": "000001",
        "sales_order": "SAL-1",
        "customer": "Demo Customer",
        "scada_url": "http://localhost:5050/scada/ORD-TEST",
        "scada_path": "/scada/ORD-TEST",
        "container_id": "runtime-ORD-TEST",
        "port": 5050,
        "status": "running",
    }

    app.state.order_service.create_order = lambda data: expected

    with TestClient(app) as client:
        response = client.post(
            "/api/orders/create",
            json={"product_id": "1", "quantity": 5, "customer": "Demo Customer"},
        )

    assert response.status_code == 201
    assert response.json() == expected


def test_list_orders_endpoint(test_settings):
    app = create_app(test_settings, start_workers=False, initialize_storage=False)
    app.state.order_service.list_orders = lambda: {"active_orders": [{"order_id": "ORD-TEST"}]}

    with TestClient(app) as client:
        response = client.get("/api/orders")

    assert response.status_code == 200
    assert response.json() == {"active_orders": [{"order_id": "ORD-TEST"}]}


def test_prototype_page_is_served(test_settings):
    app = create_app(test_settings, start_workers=False, initialize_storage=False)

    with TestClient(app) as client:
        response = client.get("/prototype")

    assert response.status_code == 200
    assert "Leafy Factory" in response.text


def test_list_production_units_endpoint(test_settings):
    app = create_app(test_settings, start_workers=False, initialize_storage=False)
    captured = {}

    def fake_list_production_units(limit):
        captured["limit"] = limit
        return {
            "production_units": [
                {
                    "order_id": "ORD-TEST",
                    "batch_id": 7,
                    "final_status": "pass",
                }
            ],
            "count": 1,
        }

    app.state.aggregation_service.list_production_units = fake_list_production_units

    with TestClient(app) as client:
        response = client.get("/api/production-units?limit=5")

    assert response.status_code == 200
    assert captured["limit"] == 5
    assert response.json() == {
        "production_units": [
            {
                "order_id": "ORD-TEST",
                "batch_id": 7,
                "final_status": "pass",
            }
        ],
        "count": 1,
    }


def test_root_page_lists_navigation_options(test_settings):
    app = create_app(test_settings, start_workers=False, initialize_storage=False)

    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert 'href="/docs"' in response.text
    assert 'href="/prototype"' in response.text
    assert 'href="/scada"' in response.text
    assert 'class="card"' in response.text
    assert "Available APIs" not in response.text
