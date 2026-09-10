from __future__ import annotations

import random

from services.machine_service import MachineService


class FakeCollection:
    def __init__(self, row: dict | None = None) -> None:
        self.row = row
        self.inserted: list[dict] = []

    def find_one(self, _query: dict) -> dict | None:
        return self.row

    def insert_one(self, document: dict) -> None:
        self.inserted.append(document)

    def update_one(self, _query: dict, update: dict, upsert: bool = False) -> None:
        del upsert
        if self.row is None:
            self.row = {}
        self.row.update(update.get("$set", {}))


class FakeMongo:
    def __init__(self) -> None:
        self.thresholds = FakeCollection(
            {
                "temperature_threshold": 200,
                "vibration_threshold": 100,
                "temperature_alert_active": False,
                "vibration_alert_active": False,
            }
        )
        self.alerts = FakeCollection()


class MidpointRandom(random.Random):
    def uniform(self, lower: float, upper: float) -> float:
        return (lower + upper) / 2


def test_laser_metrics_vary_slightly_around_submitted_values() -> None:
    service = MachineService(FakeMongo(), rng=random.Random(7))

    readings = [
        service.send_laser_welding_metrics("ORD-1", temperature=100, vibration=25)
        for _ in range(5)
    ]

    temperatures = {reading["temperature"] for reading in readings}
    vibrations = {reading["vibration"] for reading in readings}
    assert len(temperatures) > 1
    assert len(vibrations) > 1
    assert all(98 <= value <= 102 for value in temperatures)
    assert all(24.5 <= value <= 25.5 for value in vibrations)


def test_only_critical_readings_fail_laser_welding_quality() -> None:
    mongo = FakeMongo()
    mongo.thresholds.row["temperature_threshold"] = 100
    mongo.thresholds.row["vibration_threshold"] = 50
    service = MachineService(mongo, rng=MidpointRandom())

    warning = service.send_laser_welding_metrics(
        "ORD-1", temperature=120, vibration=55
    )
    assert warning["temperature_critical_active"] is False
    assert warning["vibration_critical_active"] is False
    assert service.laser_welding_quality_ok("ORD-1") is True

    critical = service.send_laser_welding_metrics(
        "ORD-1", temperature=160, vibration=80
    )
    assert critical["temperature_critical_active"] is True
    assert critical["vibration_critical_active"] is True
    assert service.laser_welding_quality_ok("ORD-1") is False

    recovered = service.send_laser_welding_metrics(
        "ORD-1", temperature=90, vibration=40
    )
    assert recovered["temperature_critical_active"] is False
    assert recovered["vibration_critical_active"] is False
    assert service.laser_welding_quality_ok("ORD-1") is True
