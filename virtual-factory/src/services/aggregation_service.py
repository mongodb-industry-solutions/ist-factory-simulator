from __future__ import annotations

import logging
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError

from integrations.mongo import MongoStore, serialize_document

logger = logging.getLogger(__name__)


class AggregationService:
    def __init__(self, mongo: MongoStore) -> None:
        self.mongo = mongo

    def aggregate_batch_events(self, order_id: str, batch_id: int) -> dict[str, Any]:
        events = list(
            self.mongo.machine_events.find(
                {"order_id": order_id, "batch_id": batch_id}
            ).sort("ts", ASCENDING)
        )
        if not events:
            return {}

        started_at = events[0]["ts"]
        completed_at = events[-1]["ts"]
        cells: list[dict[str, Any]] = []
        for event in events:
            if event.get("station") != "Z-Fold Stacking":
                continue
            cell_ids = event.get("metrics", {}).get("cell_ids", [])
            for cell_id in cell_ids:
                cell_event = self.mongo.machine_events.find_one(
                    {
                        "order_id": order_id,
                        "station": "Cell Screening",
                        "metrics.cell_id": cell_id,
                    }
                )
                if cell_event:
                    metrics = cell_event["metrics"]
                    cells.append(
                        {
                            "cell_id": metrics.get("cell_id"),
                            "ocv_v": metrics.get("ocv_v"),
                            "ir_milliohm": metrics.get("ir_milliohm"),
                            "grade": metrics.get("grade"),
                            "screened_at": cell_event["ts"],
                        }
                    )
            break

        process: dict[str, Any] = {}
        for event in events:
            station = event.get("station")
            metrics = event.get("metrics", {})
            if station == "Z-Fold Stacking":
                process["z_fold"] = {
                    "timestamp": event["ts"],
                    "layer_count": metrics.get("layer_count"),
                    "stack_height_mm": metrics.get("stack_height_mm"),
                    "alignment_ok": metrics.get("alignment_ok"),
                }
            elif station == "Laser Tab Welding":
                process["laser_welding"] = {
                    "timestamp": event["ts"],
                    "laser_power_w": metrics.get("laser_power_w"),
                    "weld_points": metrics.get("weld_points"),
                    "weld_ok": metrics.get("weld_ok"),
                }
            elif station == "Ultrasonic Busbar Welding":
                process["busbar_welding"] = {
                    "timestamp": event["ts"],
                    "weld_energy_j": metrics.get("weld_energy_j"),
                    "weld_time_ms": metrics.get("weld_time_ms"),
                    "weld_ok": metrics.get("weld_ok"),
                }
            elif station == "Module Pre-Assembly":
                process["module_assembly"] = {
                    "timestamp": event["ts"],
                    "fit_align_mm": metrics.get("fit_align_mm"),
                    "clamp_force_n": metrics.get("clamp_force_n"),
                    "module_id": metrics.get("module_id"),
                }
            elif station == "TIM Dispensing & Cooling Plate Assembly":
                process["tim_dispensing"] = {
                    "timestamp": event["ts"],
                    "tim_volume_ml": metrics.get("tim_volume_ml"),
                    "tim_thickness_mm": metrics.get("tim_thickness_mm"),
                    "align_offset_mm": metrics.get("align_offset_mm"),
                }
            elif station == "Pouch / Pack Sealing":
                process["pack_sealing"] = {
                    "timestamp": event["ts"],
                    "seal_temp_c": metrics.get("seal_temp_c"),
                    "seal_pressure_kpa": metrics.get("seal_pressure_kpa"),
                    "seal_ok": metrics.get("seal_ok"),
                }
            elif station == "Helium Leak Test":
                process["leak_test"] = {
                    "timestamp": event["ts"],
                    "leak_rate_pa_l_s": metrics.get("leak_rate_pa_l_s"),
                    "test_pressure_kpa": metrics.get("test_pressure_kpa"),
                    "pass": metrics.get("pass"),
                }
            elif station == "Pack EOL Test":
                process["eol_test"] = {
                    "timestamp": event["ts"],
                    "pack_voltage_v": metrics.get("pack_voltage_v"),
                    "pack_current_a": metrics.get("pack_current_a"),
                    "pack_resistance_mohm": metrics.get("pack_resistance_mohm"),
                    "insulation_resistance_mohm": metrics.get("insulation_resistance_mohm"),
                    "passed": metrics.get("pass"),
                }

        return {
            "started_at": started_at,
            "completed_at": completed_at,
            "cycle_time_sec": (completed_at - started_at).total_seconds(),
            "cells": cells,
            "process": process,
            "final_status": "pass" if process.get("eol_test", {}).get("passed") else "fail",
            "event_ids": [row["event_id"] for row in events],
        }

    def get_order_context(self, order_id: str) -> dict[str, Any]:
        order_doc = self.mongo.orders_current.find_one({"order.order_id": order_id})
        if not order_doc:
            return {}
        order = dict(order_doc.get("order", {}))
        if order_doc.get("erp_sales_order"):
            order["sales_order"] = order_doc.get("erp_sales_order")
        if order_doc.get("erp_customer"):
            order["customer"] = order_doc.get("erp_customer")
        if order_doc.get("erp_delivery_date"):
            order["delivery_date"] = order_doc.get("erp_delivery_date")
        if order_doc.get("erp_customer_po"):
            order["customer_po"] = order_doc.get("erp_customer_po")
        if order_doc.get("erp_order_value"):
            order["order_value"] = order_doc.get("erp_order_value")
        if order_doc.get("erp_currency"):
            order["currency"] = order_doc.get("erp_currency")
        return order

    def create_production_unit(self, order_id: str, batch_id: int) -> dict[str, Any] | None:
        batch_data = self.aggregate_batch_events(order_id, batch_id)
        if not batch_data:
            return None
        unit = {
            "order": self.get_order_context(order_id),
            "order_id": order_id,
            "batch_id": batch_id,
            "started_at": batch_data["started_at"],
            "completed_at": batch_data["completed_at"],
            "cycle_time_sec": batch_data["cycle_time_sec"],
            "cells": batch_data["cells"],
            "process": batch_data["process"],
            "final_status": batch_data["final_status"],
            "event_ids": batch_data["event_ids"],
        }
        try:
            self.mongo.production_units.update_one(
                {"order_id": order_id, "batch_id": batch_id},
                {"$set": unit},
                upsert=True,
            )
        except DuplicateKeyError:
            logger.warning("Duplicate production unit for order=%s batch=%s, skipping", order_id, batch_id)
        return serialize_document(unit)

    def list_production_units(self, limit: int = 25) -> dict[str, Any]:
        docs = list(
            self.mongo.production_units.find({})
            .sort("completed_at", DESCENDING)
            .limit(limit)
        )
        return {
            "production_units": [serialize_document(doc) for doc in docs],
            "count": len(docs),
        }

    def handle_station_event(self, payload: dict[str, Any]) -> None:
        if payload.get("station") != "Pack EOL Test":
            return
        if not payload.get("metrics", {}).get("pass", False):
            return
        order_id = payload.get("order_id")
        batch_id = payload.get("batch_id")
        if not order_id or not batch_id:
            return
        self.create_production_unit(order_id, int(batch_id))
