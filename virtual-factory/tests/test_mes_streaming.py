from __future__ import annotations

from types import SimpleNamespace

from runtime.lifecycle import BackgroundWorkers


class _FakeOrdersCollection:
    def __init__(self, status: str = "running") -> None:
        self.status = status

    def find_one(self, query: dict[str, str], *_args, **_kwargs) -> dict[str, object] | None:
        if query != {"order_id": "ORD-TEST"}:
            return None
        return {
            "order_id": "ORD-TEST",
            "mes_order_id": "000001",
            "product_id": "1",
            "quantity": 3,
            "status": self.status,
        }


class _FakeMongo:
    def __init__(self, status: str = "running") -> None:
        self.orders = _FakeOrdersCollection(status)


class _FakeInfluxGateway:
    def __init__(self) -> None:
        self.performance_calls: list[dict[str, float | str]] = []
        self.order_performance_calls: list[tuple[dict[str, object], int, str]] = []

    def write_performance(self, **kwargs) -> None:
        self.performance_calls.append(kwargs)

    def write_quality(self, good_qty: int) -> None:
        del good_qty

    def write_order_performance(self, context: dict[str, object], issued_qty: int, *, state: str = "running") -> None:
        self.order_performance_calls.append((context, issued_qty, state))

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


def test_stopped_orders_do_not_rewrite_running_order_performance(test_settings):
    influx_gateway = _FakeInfluxGateway()
    workers = BackgroundWorkers(
        test_settings,
        _FakeMongo(status="stopped"),
        SimpleNamespace(),
        influx_gateway,
        SimpleNamespace(),
    )

    workers._handle_influx_message(
        {
            "event_type": "station_event",
            "station": "Pack EOL Test",
            "order_id": "ORD-TEST",
            "metrics": {"pass": True},
        },
        "factory/ev-line/stations/Pack-EOL-Test",
    )

    assert influx_gateway.performance_calls == []
    assert influx_gateway.order_performance_calls[0][1:] == (3, "complete")
