from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from pymongo import ASCENDING, DESCENDING, MongoClient

from config import Settings

logger = logging.getLogger(__name__)


def serialize_document(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    if doc is None:
        return None
    serialized: dict[str, Any] = {}
    for key, value in doc.items():
        if key == "_id":
            continue
        if isinstance(value, datetime):
            serialized[key] = value.isoformat()
        elif isinstance(value, dict):
            serialized[key] = serialize_document(value) or {}
        elif isinstance(value, list):
            serialized[key] = [
                serialize_document(item) if isinstance(item, dict) else item for item in value
            ]
        else:
            serialized[key] = value
    return serialized


class MongoStore:
    def __init__(self, settings: Settings) -> None:
        self.client = MongoClient(settings.mongo_uri)
        self.db = self.client[settings.mongo_db]
        self.orders = self.db["simulator_orders"]
        self.thresholds = self.db["machine_thresholds"]
        self.alerts = self.db["machine_alerts"]
        self.machine_events = self.db[settings.mongo_events_collection]
        self.orders_current = self.db["orders_current"]
        self.products = self.db["products"]
        self.production_units = self.db["production_units"]

    def ensure_indexes(self) -> None:
        self._migrate_production_units_index()

        self.orders.create_index([("order_id", ASCENDING)], unique=True)
        self.orders.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
        self.thresholds.create_index([("order_id", ASCENDING), ("machine", ASCENDING)], unique=True)
        self.alerts.create_index([("order_id", ASCENDING), ("timestamp", DESCENDING)])
        self.machine_events.create_index([("event_id", ASCENDING)], unique=True)
        self.machine_events.create_index([("order_id", ASCENDING), ("ts", DESCENDING)])
        self.machine_events.create_index([("order_id", ASCENDING), ("batch_id", ASCENDING), ("ts", ASCENDING)])
        self.orders_current.create_index([("order.id", ASCENDING)], unique=True)
        self.orders_current.create_index([("order.order_id", ASCENDING)])
        self.products.create_index([("product.id", ASCENDING)], unique=True)
        self.production_units.create_index([("order_id", ASCENDING), ("batch_id", ASCENDING)], unique=True)
        self.production_units.create_index([("completed_at", ASCENDING)])

    def _migrate_production_units_index(self) -> None:
        """Drop the legacy order.order_id compound index and remove orphaned docs."""
        old_index = "order.order_id_1_batch_id_1"
        existing = {idx["name"] for idx in self.production_units.list_indexes()}
        if old_index not in existing:
            return
        result = self.production_units.delete_many({"order_id": None})
        if result.deleted_count:
            logger.info("Cleaned up %d production_units with null order_id", result.deleted_count)
        self.production_units.drop_index(old_index)
        logger.info("Dropped legacy index %s on production_units", old_index)
