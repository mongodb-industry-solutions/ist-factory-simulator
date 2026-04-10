from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from integrations.mongo import MongoStore, serialize_document


class MachineService:
    def __init__(self, mongo: MongoStore) -> None:
        self.mongo = mongo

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

        temp_threshold = thresholds.get("temperature_threshold", 100)
        vibration_threshold = thresholds.get("vibration_threshold", 50)
        temp_alert_active = thresholds.get("temperature_alert_active", False)
        vibration_alert_active = thresholds.get("vibration_alert_active", False)

        now = datetime.now(timezone.utc)
        alerts_generated: list[str] = []
        if temperature > temp_threshold and not temp_alert_active:
            self.mongo.alerts.insert_one(
                {
                    "order_id": order_id,
                    "machine": "Laser Tab Welding",
                    "metric": "temperature",
                    "value": temperature,
                    "threshold": temp_threshold,
                    "status": "anomaly",
                    "severity": "warning" if temperature < temp_threshold * 1.5 else "critical",
                    "timestamp": now,
                }
            )
            self.mongo.thresholds.update_one(
                {"order_id": order_id, "machine": "Laser Tab Welding"},
                {"$set": {"temperature_alert_active": True}},
            )
            alerts_generated.append("temperature")
        elif temperature <= temp_threshold and temp_alert_active:
            self.mongo.thresholds.update_one(
                {"order_id": order_id, "machine": "Laser Tab Welding"},
                {"$set": {"temperature_alert_active": False}},
            )

        if vibration > vibration_threshold and not vibration_alert_active:
            self.mongo.alerts.insert_one(
                {
                    "order_id": order_id,
                    "machine": "Laser Tab Welding",
                    "metric": "vibration",
                    "value": vibration,
                    "threshold": vibration_threshold,
                    "status": "anomaly",
                    "severity": "warning" if vibration < vibration_threshold * 1.5 else "critical",
                    "timestamp": now,
                }
            )
            self.mongo.thresholds.update_one(
                {"order_id": order_id, "machine": "Laser Tab Welding"},
                {"$set": {"vibration_alert_active": True}},
            )
            alerts_generated.append("vibration")
        elif vibration <= vibration_threshold and vibration_alert_active:
            self.mongo.thresholds.update_one(
                {"order_id": order_id, "machine": "Laser Tab Welding"},
                {"$set": {"vibration_alert_active": False}},
            )

        return {
            "order_id": order_id,
            "temperature": temperature,
            "vibration": vibration,
            "alerts_generated": alerts_generated,
            "temperature_alert_active": temperature > temp_threshold,
            "vibration_alert_active": vibration > vibration_threshold,
        }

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
