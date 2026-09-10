from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError

from integrations.mongo import MongoStore, serialize_document

logger = logging.getLogger(__name__)

# (station label, process key, boolean flag key) used to derive per-station
# defect counts from the embedded process block of each production unit.
DEFECT_STATIONS = [
    ("Z-Fold Stacking", "z_fold", "alignment_ok"),
    ("Laser Tab Welding", "laser_welding", "weld_ok"),
    ("Ultrasonic Busbar Welding", "busbar_welding", "weld_ok"),
    ("Pouch / Pack Sealing", "pack_sealing", "seal_ok"),
    ("Helium Leak Test", "leak_test", "pass"),
]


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
                    "critical_sensor_alert": metrics.get("critical_sensor_alert", False),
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

        eol_passed = bool(process.get("eol_test", {}).get("passed"))
        critical_sensor_alert = bool(
            process.get("laser_welding", {}).get("critical_sensor_alert", False)
        )
        return {
            "started_at": started_at,
            "completed_at": completed_at,
            "cycle_time_sec": (completed_at - started_at).total_seconds(),
            "cells": cells,
            "process": process,
            "final_status": "pass" if eol_passed and not critical_sensor_alert else "fail",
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

    @staticmethod
    def _iso(value: Any) -> Any:
        return value.isoformat() if hasattr(value, "isoformat") else value

    def build_metrics_overview(self, order_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        """Aggregate plant-ops KPIs for the production analytics dashboard.

        All figures are scoped to the current production day (UTC midnight to
        now) so the KPIs and every chart are consistent and reflect a single
        shift/day of output, as a real plant operations view would. The heavy
        lifting runs inside one MongoDB ``$facet`` aggregation so the
        computation happens database-side; Python only reshapes the result.
        """
        day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        unit_match: dict[str, Any] = {"completed_at": {"$gte": day_start}}
        alert_match: dict[str, Any] = {"timestamp": {"$gte": day_start}}
        if order_id:
            unit_match["order_id"] = order_id
            alert_match["order_id"] = order_id

        # Defect counters are built programmatically so the per-station flags
        # stay in sync with DEFECT_STATIONS.
        defect_group: dict[str, Any] = {"_id": None}
        for _, proc_key, flag_key in DEFECT_STATIONS:
            field = f"$process.{proc_key}.{flag_key}"
            defect_group[f"{proc_key}__total"] = {
                "$sum": {"$cond": [{"$ne": [field, None]}, 1, 0]}
            }
            defect_group[f"{proc_key}__defects"] = {
                "$sum": {"$cond": [{"$eq": [field, False]}, 1, 0]}
            }

        # Each facet branch is defined once and reused both to run the
        # aggregation and to expose the effective pipeline to the UI. The day
        # filter in the prefix keeps KPIs and all charts on the same window.
        prefix: list[dict[str, Any]] = [{"$match": unit_match}]
        summary_branch = [
            {
                "$group": {
                    "_id": None,
                    "units": {"$sum": 1},
                    "pass": {"$sum": {"$cond": [{"$eq": ["$final_status", "pass"]}, 1, 0]}},
                    "fail": {"$sum": {"$cond": [{"$ne": ["$final_status", "pass"]}, 1, 0]}},
                    "avg_cycle": {"$avg": "$cycle_time_sec"},
                }
            }
        ]
        throughput_branch = [
            {
                "$group": {
                    "_id": {"$dateTrunc": {"date": "$completed_at", "unit": "hour"}},
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"_id": ASCENDING}},
        ]
        cycle_time_branch = [
            {"$sort": {"completed_at": DESCENDING}},
            {"$limit": int(limit)},
            {"$sort": {"completed_at": ASCENDING}},
            {
                "$project": {
                    "_id": 0,
                    "label": {
                        "$concat": [
                            {"$toString": {"$ifNull": ["$order_id", ""]}},
                            " #",
                            {"$toString": {"$ifNull": ["$batch_id", ""]}},
                        ]
                    },
                    "completed_at": "$completed_at",
                    "cycle_time_sec": "$cycle_time_sec",
                }
            },
        ]
        grade_branch = [
            {"$unwind": "$cells"},
            {"$group": {"_id": "$cells.grade", "count": {"$sum": 1}}},
        ]
        defects_branch = [{"$group": defect_group}]

        pipeline: list[dict[str, Any]] = prefix + [
            {
                "$facet": {
                    "summary": summary_branch,
                    "throughput": throughput_branch,
                    "cycle_time_trend": cycle_time_branch,
                    "grade_distribution": grade_branch,
                    "defects": defects_branch,
                }
            }
        ]

        facet = next(iter(self.mongo.production_units.aggregate(pipeline)), {})

        summary_rows = facet.get("summary") or []
        summary = summary_rows[0] if summary_rows else {}
        units_today = int(summary.get("units", 0) or 0)
        pass_count = int(summary.get("pass", 0) or 0)
        fail_count = int(summary.get("fail", 0) or 0)
        avg_cycle = round(float(summary.get("avg_cycle") or 0.0), 2)
        first_pass_yield = round(pass_count / units_today * 100, 1) if units_today else 0.0

        throughput = [
            {"bucket": self._iso(row.get("_id")), "count": int(row.get("count", 0))}
            for row in facet.get("throughput", [])
        ]

        cycle_time_trend = [
            {
                "label": row.get("label"),
                "completed_at": self._iso(row.get("completed_at")),
                "cycle_time_sec": round(float(row.get("cycle_time_sec") or 0.0), 2),
            }
            for row in facet.get("cycle_time_trend", [])
        ]

        grade_distribution = {"A": 0, "B": 0, "C": 0, "Reject": 0}
        for row in facet.get("grade_distribution", []):
            grade = row.get("_id")
            if grade in grade_distribution:
                grade_distribution[grade] = int(row.get("count", 0))

        defect_rows = facet.get("defects") or []
        defect_doc = defect_rows[0] if defect_rows else {}
        defects_by_station = [
            {
                "station": label,
                "defects": int(defect_doc.get(f"{proc_key}__defects", 0) or 0),
                "total": int(defect_doc.get(f"{proc_key}__total", 0) or 0),
            }
            for label, proc_key, _ in DEFECT_STATIONS
        ]

        return {
            "kpis": {
                "total_units": units_today,
                "first_pass_yield": first_pass_yield,
                "avg_cycle_time_sec": avg_cycle,
                "active_orders": self.mongo.orders.count_documents({"status": "running"}),
                "open_alerts": self.mongo.alerts.count_documents(alert_match),
            },
            "yield": {"pass": pass_count, "fail": fail_count},
            "throughput": throughput,
            "cycle_time_trend": cycle_time_trend,
            "grade_distribution": grade_distribution,
            "defects_by_station": defects_by_station,
            # Effective aggregation pipeline behind each chart, surfaced so the
            # UI can display exactly how every visualization is computed.
            "pipelines": {
                "collection": "production_units",
                "throughput": prefix + throughput_branch,
                "yield": prefix + summary_branch,
                "cycle_time": prefix + cycle_time_branch,
                "grade": prefix + grade_branch,
                "defects": prefix + defects_branch,
            },
        }
