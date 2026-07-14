from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from config import Settings
from integrations.influx import InfluxGateway
from integrations.mes import MesPoller
from integrations.mongo import MongoStore
from integrations.mqtt import MqttGateway
from services.aggregation_service import AggregationService


class BackgroundWorkers:
    def __init__(
        self,
        settings: Settings,
        mongo: MongoStore,
        mqtt_gateway: MqttGateway,
        influx_gateway: InfluxGateway,
        aggregation_service: AggregationService,
    ) -> None:
        self.settings = settings
        self.mongo = mongo
        self.mqtt_gateway = mqtt_gateway
        self.influx_gateway = influx_gateway
        self.aggregation_service = aggregation_service
        self.mes_poller = MesPoller(settings, mqtt_gateway, influx_gateway)
        self._order_contexts: dict[str, dict[str, Any]] = {}
        self._good_qty: defaultdict[str, int] = defaultdict(int)
        self._order_completed: dict[str, bool] = {}

    def _write_live_performance(self, context: dict[str, Any]) -> None:
        self.influx_gateway.write_performance(
            status="execute",
            planned_rate=context["planned_rate"],
            actual_rate=context["planned_rate"],
        )

    def start(self) -> None:
        if not self.settings.enable_background_workers:
            return
        self.mqtt_gateway.start_listener(
            name="mongo-consumer",
            topics=[f"{self.settings.mqtt_root}/stations/#", f"{self.settings.mqtt_root}/mes/#"],
            on_message=self._handle_mongo_message,
        )
        self.mqtt_gateway.start_listener(
            name="influx-bridge",
            topics=[f"{self.settings.mqtt_root}/stations/#", f"{self.settings.mqtt_root}/state"],
            on_message=self._handle_influx_message,
        )
        self.mes_poller.start()

    def stop(self) -> None:
        self.mes_poller.stop()

    def _handle_mongo_message(self, payload: dict[str, Any], topic: str) -> None:
        del topic
        event_type = payload.get("event_type")
        if event_type == "order_update":
            self._handle_order_update(payload)
            return
        if event_type == "product_update":
            self._handle_product_update(payload)
            return
        station = payload.get("station")
        if not station:
            return
        ts_iso = payload.get("ts_iso")
        try:
            ts = datetime.fromisoformat(ts_iso.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            ts = datetime.now(timezone.utc)
        doc = {
            "event_id": payload.get("event_id"),
            "station": station,
            "batch_id": payload.get("batch_id", 0),
            "order_id": payload.get("order_id"),
            "ts": ts,
            "ok": bool(payload.get("ok", True)),
            "metrics": payload.get("metrics", {}),
        }
        try:
            self.mongo.machine_events.insert_one(doc)
        except Exception as exc:
            print(f"[mongo-consumer] insert error: {exc}")
            return
        # Build the production unit only after the triggering event has been
        # persisted, so the aggregation always sees the full batch (including
        # this Pack EOL event). Running it on this same listener guarantees the
        # write-before-read ordering that a separate listener could not.
        try:
            self.aggregation_service.handle_station_event(payload)
        except Exception as exc:
            print(f"[mongo-consumer] aggregation error: {exc}")

    def _handle_order_update(self, payload: dict[str, Any]) -> None:
        order_data = payload.get("order", {})
        order_id = order_data.get("id")
        if not order_id:
            return
        timestamp = payload.get("timestamp")
        try:
            ts = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            ts = datetime.now(timezone.utc)
        # Merge MES-owned fields field-by-field instead of replacing the whole
        # "order" subdocument. The MES payload does not carry order_id, sales
        # order or customer data, so a wholesale $set would wipe the fields that
        # create_order wrote (notably order.order_id, which is the lookup key
        # used to attach order context to production units).
        update: dict[str, Any] = {"last_updated": ts}
        for key, value in order_data.items():
            update[f"order.{key}"] = value
        self.mongo.orders_current.update_one(
            {"order.id": order_id},
            {"$set": update, "$setOnInsert": {"order.order_id": order_id}},
            upsert=True,
        )

    def _handle_product_update(self, payload: dict[str, Any]) -> None:
        product_data = payload.get("product", {})
        product_id = product_data.get("id")
        if not product_id:
            return
        timestamp = payload.get("timestamp")
        try:
            ts = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            ts = datetime.now(timezone.utc)
        self.mongo.products.update_one(
            {"product.id": product_id},
            {"$set": {"product": product_data, "last_updated": ts}},
            upsert=True,
        )

    def _lookup_order_context(self, simulator_order_id: str) -> dict[str, Any] | None:
        if simulator_order_id in self._order_contexts:
            return self._order_contexts[simulator_order_id]
        order = self.mongo.orders.find_one({"order_id": simulator_order_id})
        if not order:
            return None
        now_ms = datetime.now(timezone.utc).timestamp() * 1000
        context = {
            "order_id": order["mes_order_id"],
            "product_id": str(order.get("product_id", "1")),
            "order_qty": int(order.get("quantity", 0)),
            "planned_rate": 60.0,
            "product_desc": "EV-PM-4C-S" if str(order.get("product_id", "1")) == "1" else "EV-PM-4C-P",
            "order_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "planned_changeover_time": "0:02:00",
            "production_line": f"{self.settings.factory_site} | {self.settings.factory_area} | {self.settings.factory_line}",
            "scheduled_start_datetime": now_ms,
            "actual_start_datetime": now_ms,
        }
        self._order_contexts[simulator_order_id] = context
        return context

    def _order_is_stopped(self, simulator_order_id: str) -> bool:
        order = self.mongo.orders.find_one({"order_id": simulator_order_id}, {"status": 1})
        return bool(order and order.get("status") == "stopped")

    def _handle_influx_message(self, payload: dict[str, Any], topic: str) -> None:
        if topic.endswith("/state") and payload.get("event_type") == "line_state":
            order_id = payload.get("order_id")
            if not order_id:
                return
            context = self._lookup_order_context(order_id)
            status = payload.get("status")
            if status == "running" and context:
                self._good_qty[order_id] = 0
                self._order_completed[order_id] = False
                self.influx_gateway.write_availability(status="execute")
                self._write_live_performance(context)
            elif status == "stopped":
                self.influx_gateway.write_availability(status="stopped")
                if context:
                    self.influx_gateway.write_performance(
                        status="stopped",
                        planned_rate=context["planned_rate"],
                        actual_rate=0.0,
                    )
            return

        station = payload.get("station")
        simulator_order_id = payload.get("order_id")
        if not station or not simulator_order_id:
            return
        context = self._lookup_order_context(simulator_order_id)
        if not context:
            return
        if self._order_is_stopped(simulator_order_id):
            self.influx_gateway.write_order_performance(context, int(context["order_qty"]), state="complete")
            return
        self._write_live_performance(context)
        if station != "Pack EOL Test":
            return
        if payload.get("metrics", {}).get("pass", False):
            self._good_qty[simulator_order_id] += 1
            self.influx_gateway.write_quality(self._good_qty[simulator_order_id])
            self.influx_gateway.write_order_performance(context, self._good_qty[simulator_order_id], state="running")
            if (
                self._good_qty[simulator_order_id] >= context["order_qty"]
                and not self._order_completed.get(simulator_order_id, False)
            ):
                self.influx_gateway.write_order_performance(
                    context,
                    self._good_qty[simulator_order_id],
                    state="complete",
                )
                self._order_completed[simulator_order_id] = True
        else:
            self.influx_gateway.write_availability(
                status="held",
                equipment="eol_tester",
                category="Unplanned",
                reason="EOL_FAIL",
                comment="EOL test fail",
            )
