from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any

from integrations.mongo import MongoStore, serialize_document


class MachineService:
    def __init__(self, mongo: MongoStore, rng: random.Random | None = None) -> None:
        self.mongo = mongo
        self._rng = rng or random.Random()

    def _sensor_reading(self, setpoint: float, *, minimum_span: float) -> float:
        """Return a slightly noisy reading centred on the configured value."""
        span = max(abs(setpoint) * 0.02, minimum_span)
        return round(max(0.0, self._rng.uniform(setpoint - span, setpoint + span)), 2)

    def set_laser_welding_thresholds(self, order_id: str, temperature_threshold: float, vibration_threshold: float) -> dict[str, Any]:
        self.mongo.thresholds.update_one(
            {"order_id": order_id, "machine": "Laser Tab Welding"},
            {
                "$set": {
                    "order_id": order_id,
                    "machine": "Laser Tab Welding",
                    "temperature_threshold": temperature_threshold,
                    "vibration_threshold": vibration_threshold,
                    "temperature_alert_active": False,
                    "vibration_alert_active": False,
                    "temperature_critical_active": False,
                    "vibration_critical_active": False,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )
        return {
            "order_id": order_id,
            "machine": "Laser Tab Welding",
            "temperature_threshold": temperature_threshold,
            "vibration_threshold": vibration_threshold,
            "status": "thresholds_set",
        }

    def get_laser_welding_thresholds(self, order_id: str) -> dict[str, Any]:
        doc = self.mongo.thresholds.find_one(
            {"order_id": order_id, "machine": "Laser Tab Welding"},
            {"_id": 0},
        )
        if not doc:
            raise LookupError("No thresholds set for this order")
        return serialize_document(doc) or {}

    def send_laser_welding_metrics(self, order_id: str, temperature: float, vibration: float) -> dict[str, Any]:
        thresholds = self.mongo.thresholds.find_one({"order_id": order_id, "machine": "Laser Tab Welding"})
        if not thresholds:
            raise LookupError("No thresholds set for this order. Call /api/machines/laser-welding/thresholds first")

        temperature = self._sensor_reading(temperature, minimum_span=0.5)
        vibration = self._sensor_reading(vibration, minimum_span=0.2)
        temp_threshold = thresholds.get("temperature_threshold", 100)
        vibration_threshold = thresholds.get("vibration_threshold", 50)
        temp_alert_active = thresholds.get("temperature_alert_active", False)
        vibration_alert_active = thresholds.get("vibration_alert_active", False)
        temp_critical_active = thresholds.get("temperature_critical_active", False)
        vibration_critical_active = thresholds.get("vibration_critical_active", False)
        temp_exceeded = temperature > temp_threshold
        vibration_exceeded = vibration > vibration_threshold
        temp_critical = temp_exceeded and temperature >= temp_threshold * 1.5
        vibration_critical = vibration_exceeded and vibration >= vibration_threshold * 1.5

        now = datetime.now(timezone.utc)
        alerts_generated: list[str] = []
        if temp_exceeded and (not temp_alert_active or (temp_critical and not temp_critical_active)):
            self.mongo.alerts.insert_one(
                {
                    "order_id": order_id,
                    "machine": "Laser Tab Welding",
                    "metric": "temperature",
                    "value": temperature,
                    "threshold": temp_threshold,
                    "status": "anomaly",
                    "severity": "critical" if temp_critical else "warning",
                    "timestamp": now,
                }
            )
            alerts_generated.append("temperature")

        if vibration_exceeded and (
            not vibration_alert_active or (vibration_critical and not vibration_critical_active)
        ):
            self.mongo.alerts.insert_one(
                {
                    "order_id": order_id,
                    "machine": "Laser Tab Welding",
                    "metric": "vibration",
                    "value": vibration,
                    "threshold": vibration_threshold,
                    "status": "anomaly",
                    "severity": "critical" if vibration_critical else "warning",
                    "timestamp": now,
                }
            )
            alerts_generated.append("vibration")

        self.mongo.thresholds.update_one(
            {"order_id": order_id, "machine": "Laser Tab Welding"},
            {
                "$set": {
                    "temperature_alert_active": temp_exceeded,
                    "vibration_alert_active": vibration_exceeded,
                    "temperature_critical_active": temp_critical,
                    "vibration_critical_active": vibration_critical,
                }
            },
        )

        return {
            "order_id": order_id,
            "temperature": temperature,
            "vibration": vibration,
            "alerts_generated": alerts_generated,
            "temperature_alert_active": temp_exceeded,
            "vibration_alert_active": vibration_exceeded,
            "temperature_critical_active": temp_critical,
            "vibration_critical_active": vibration_critical,
        }

    def laser_welding_quality_ok(self, order_id: str) -> bool:
        thresholds = self.mongo.thresholds.find_one(
            {"order_id": order_id, "machine": "Laser Tab Welding"}
        )
        if not thresholds:
            return True
        return not (
            thresholds.get("temperature_critical_active", False)
            or thresholds.get("vibration_critical_active", False)
        )

    def get_machine_events(self, *, order_id: str | None, station: str | None, limit: int) -> dict[str, Any]:
        query: dict[str, Any] = {}
        if order_id:
            query["order_id"] = order_id
        if station:
            query["station"] = station
        rows = list(self.mongo.machine_events.find(query, {"_id": 0}).sort("ts", -1).limit(limit))
        return {"events": [serialize_document(row) for row in rows], "count": len(rows)}

    def get_alerts(self, *, order_id: str | None, limit: int) -> dict[str, Any]:
        query: dict[str, Any] = {}
        if order_id:
            query["order_id"] = order_id
        rows = list(self.mongo.alerts.find(query, {"_id": 0}).sort("timestamp", -1).limit(limit))
        return {"alerts": [serialize_document(row) for row in rows], "count": len(rows)}
