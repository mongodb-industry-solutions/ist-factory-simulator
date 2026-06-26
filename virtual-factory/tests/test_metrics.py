from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pymongo
import pytest

from integrations.mongo import MongoStore
from services.aggregation_service import AggregationService


def _mongo_or_skip(settings) -> MongoStore:
    """Return a MongoStore, skipping the test when no Mongo is reachable.

    build_metrics_overview runs server-side aggregation pipelines ($facet,
    $dateTrunc), so it is exercised against a real MongoDB instance rather than
    an in-memory fake.
    """
    try:
        probe = pymongo.MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=800)
        probe.admin.command("ping")
        probe.close()
    except Exception:
        pytest.skip("MongoDB not available for metrics integration test")
    return MongoStore(settings)


def _unit(order_id, batch_id, completed_at, cycle, status, grades, process):
    return {
        "order_id": order_id,
        "batch_id": batch_id,
        "completed_at": completed_at,
        "cycle_time_sec": cycle,
        "final_status": status,
        "cells": [{"grade": grade} for grade in grades],
        "process": process,
    }


def test_build_metrics_overview(test_settings):
    store = _mongo_or_skip(test_settings)
    order_id = "ORD-METRICS-TEST"

    store.production_units.delete_many({})
    store.orders.delete_many({})
    store.alerts.delete_many({})

    # Anchor the sample data to the current UTC day so it falls inside the
    # day window that build_metrics_overview filters on. The two units sit in
    # distinct hours to exercise the hourly throughput buckets.
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    t1 = day_start + timedelta(hours=1)
    t2 = day_start + timedelta(hours=2)
    try:
        store.production_units.insert_many(
            [
                _unit(
                    order_id,
                    1,
                    t1,
                    50.0,
                    "pass",
                    ["A", "A", "B", "C"],
                    {
                        "z_fold": {"alignment_ok": True},
                        "laser_welding": {"weld_ok": True},
                        "busbar_welding": {"weld_ok": False},
                        "pack_sealing": {"seal_ok": True},
                        "leak_test": {"pass": True},
                    },
                ),
                _unit(
                    order_id,
                    2,
                    t2,
                    60.0,
                    "fail",
                    ["A", "Reject", "B", "A"],
                    {
                        "z_fold": {"alignment_ok": False},
                        "laser_welding": {"weld_ok": True},
                        "busbar_welding": {"weld_ok": True},
                        "pack_sealing": {"seal_ok": False},
                        "leak_test": {"pass": True},
                    },
                ),
            ]
        )
        store.orders.insert_one({"order_id": order_id, "status": "running"})
        store.alerts.insert_many(
            [
                {"order_id": order_id, "metric": "temperature", "timestamp": t1},
                {"order_id": order_id, "metric": "vibration", "timestamp": t2},
            ]
        )

        service = AggregationService(store)
        result = service.build_metrics_overview(order_id=order_id, limit=100)

        kpis = result["kpis"]
        assert kpis["total_units"] == 2
        assert kpis["first_pass_yield"] == 50.0
        assert kpis["avg_cycle_time_sec"] == 55.0
        assert kpis["active_orders"] == 1
        assert kpis["open_alerts"] == 2

        assert result["yield"] == {"pass": 1, "fail": 1}
        assert result["grade_distribution"] == {"A": 4, "B": 2, "C": 1, "Reject": 1}

        defects = {entry["station"]: entry for entry in result["defects_by_station"]}
        assert defects["Z-Fold Stacking"] == {"station": "Z-Fold Stacking", "defects": 1, "total": 2}
        assert defects["Ultrasonic Busbar Welding"]["defects"] == 1
        assert defects["Pouch / Pack Sealing"]["defects"] == 1
        assert defects["Laser Tab Welding"]["defects"] == 0
        assert defects["Helium Leak Test"]["defects"] == 0

        assert len(result["throughput"]) == 2
        assert all(point["count"] == 1 for point in result["throughput"])

        trend = result["cycle_time_trend"]
        assert [point["cycle_time_sec"] for point in trend] == [50.0, 60.0]

        pipelines = result["pipelines"]
        assert pipelines["collection"] == "production_units"
        for key in ("throughput", "yield", "cycle_time", "grade", "defects"):
            assert isinstance(pipelines[key], list) and pipelines[key]
            stage_match = pipelines[key][0]["$match"]
            assert stage_match["order_id"] == order_id
            assert "completed_at" in stage_match
    finally:
        store.production_units.delete_many({})
        store.orders.delete_many({})
        store.alerts.delete_many({})
        store.client.close()
