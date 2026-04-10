from __future__ import annotations

import time

from runtime.models import OrderMetadata
from runtime.registry import RuntimeRegistry


def test_runtime_registry_runs_order():
    published_events: list[dict] = []
    published_states: list[dict] = []

    registry = RuntimeRegistry(
        publish_event=published_events.append,
        publish_state=published_states.append,
    )
    runtime = registry.register(
        OrderMetadata(
            order_id="ORD-TEST",
            mes_order_id="000001",
            product_id="1",
            quantity=1,
            customer="Test Customer",
            customer_po="PO-1",
            delivery_date="2026-03-10",
        )
    )
    for station in runtime.state.cycle_times_ms:
        runtime.state.cycle_times_ms[station] = 1

    registry.start_order("ORD-TEST")
    time.sleep(0.2)

    assert published_states
    assert published_states[0]["status"] == "running"
    assert published_events
    assert runtime.snapshot()["batch_id"] >= 1

    registry.stop_order("ORD-TEST")
    assert runtime.snapshot()["status"] == "stopped"
