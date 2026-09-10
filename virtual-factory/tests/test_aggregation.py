from __future__ import annotations

from datetime import datetime, timezone

from services.aggregation_service import AggregationService


class FakeCursor(list):
    def sort(self, key, direction):
        reverse = direction == -1
        return FakeCursor(sorted(self, key=lambda row: row[key], reverse=reverse))


class FakeCollection:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.upserts = []

    @staticmethod
    def _value(row, key):
        current = row
        for part in key.split("."):
            if not isinstance(current, dict):
                return None
            current = current.get(part)
        return current

    def find(self, query):
        def matches(row):
            return all(self._value(row, key) == value for key, value in query.items())

        return FakeCursor([row for row in self.rows if matches(row)])

    def find_one(self, query):
        for row in self.rows:
            matched = True
            for key, value in query.items():
                if self._value(row, key) != value:
                    matched = False
                    break
            if matched:
                return row
        return None

    def update_one(self, query, update, upsert=False):
        self.upserts.append((query, update, upsert))


class FakeMongo:
    def __init__(self, machine_events, orders_current):
        self.machine_events = machine_events
        self.orders_current = orders_current
        self.production_units = FakeCollection()


def test_create_production_unit_uses_order_and_batch():
    ts1 = datetime(2026, 3, 7, 10, 0, tzinfo=timezone.utc)
    ts2 = datetime(2026, 3, 7, 10, 1, tzinfo=timezone.utc)
    ts3 = datetime(2026, 3, 7, 10, 2, tzinfo=timezone.utc)
    machine_events = FakeCollection(
        [
            {
                "event_id": "1",
                "station": "Cell Screening",
                "order_id": "ORD-1",
                "batch_id": 1,
                "ts": ts1,
                "metrics": {"cell_id": 101, "ocv_v": 3.7, "ir_milliohm": 1.2, "grade": "A"},
            },
            {
                "event_id": "2",
                "station": "Z-Fold Stacking",
                "order_id": "ORD-1",
                "batch_id": 1,
                "ts": ts2,
                "metrics": {"cell_ids": [101], "layer_count": 4, "stack_height_mm": 10.0, "alignment_ok": True},
            },
            {
                "event_id": "3",
                "station": "Pack EOL Test",
                "order_id": "ORD-1",
                "batch_id": 1,
                "ts": ts3,
                "metrics": {
                    "pass": True,
                    "pack_voltage_v": 14.8,
                    "pack_current_a": 25.0,
                    "pack_resistance_mohm": 8.0,
                    "insulation_resistance_mohm": 600.0,
                },
            },
        ]
    )
    orders_current = FakeCollection(
        [
            {
                "order": {"id": "000001", "order_id": "ORD-1", "product_id": "1", "quantity": 1},
                "erp_sales_order": "SAL-1",
                "erp_customer": "Demo Customer",
            }
        ]
    )
    service = AggregationService(FakeMongo(machine_events, orders_current))

    unit = service.create_production_unit("ORD-1", 1)

    assert unit is not None
    assert unit["order"]["order_id"] == "ORD-1"
    assert unit["batch_id"] == 1
    assert unit["final_status"] == "pass"

    machine_events.rows.append(
        {
            "event_id": "4",
            "station": "Laser Tab Welding",
            "order_id": "ORD-1",
            "batch_id": 1,
            "ts": datetime(2026, 3, 7, 10, 1, 30, tzinfo=timezone.utc),
            "metrics": {
                "laser_power_w": 500,
                "weld_points": 6,
                "weld_ok": False,
                "critical_sensor_alert": True,
            },
        }
    )

    failed_unit = service.create_production_unit("ORD-1", 1)

    assert failed_unit is not None
    assert failed_unit["final_status"] == "fail"
    assert failed_unit["process"]["laser_welding"]["critical_sensor_alert"] is True
