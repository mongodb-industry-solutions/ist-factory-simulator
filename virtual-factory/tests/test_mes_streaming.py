from __future__ import annotations

from types import SimpleNamespace

from runtime.lifecycle import BackgroundWorkers


class _FakeOrdersCollection:
    def find_one(self, query: dict[str, str]) -> dict[str, object] | None:
        if query != {"order_id": "ORD-TEST"}:
            return None
        return {
            "order_id": "ORD-TEST",
            "mes_order_id": "000001",
            "product_id": "1",
            "quantity": 3,
        }


class _FakeMongo:
    def __init__(self) -> None:
        self.orders = _FakeOrdersCollection()


class _FakeInfluxGateway:
    def __init__(self) -> None:
        self.performance_calls: list[dict[str, float | str]] = []

    def write_performance(self, **kwargs) -> None:
        self.performance_calls.append(kwargs)

    def write_quality(self, good_qty: int) -> None:
        del good_qty

    def write_order_performance(self, context: dict[str, object], issued_qty: int, *, state: str = "running") -> None:
        del context, issued_qty, state

    def write_availability(self, **kwargs) -> None:
        del kwargs


def test_station_events_refresh_live_line_performance(test_settings):
    influx_gateway = _FakeInfluxGateway()
    workers = BackgroundWorkers(
        test_settings,
        _FakeMongo(),
        SimpleNamespace(),
        influx_gateway,
        SimpleNamespace(),
    )

    workers._handle_influx_message(
        {
            "event_type": "station_event",
            "station": "Cell Screening",
            "order_id": "ORD-TEST",
            "metrics": {},
        },
        "factory/ev-line/stations/cell-screening",
    )

    assert influx_gateway.performance_calls == [
        {"status": "execute", "planned_rate": 60.0, "actual_rate": 60.0}
    ]
