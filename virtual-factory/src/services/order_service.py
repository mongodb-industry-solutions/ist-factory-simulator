from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from config import Settings
from integrations.erp import ErpGateway
from integrations.influx import InfluxGateway
from integrations.mongo import MongoStore, serialize_document
from runtime.models import OrderMetadata
from runtime.registry import RuntimeRegistry


class OrderService:
    def __init__(
        self,
        settings: Settings,
        mongo: MongoStore,
        registry: RuntimeRegistry,
        influx: InfluxGateway,
        erp: ErpGateway,
    ) -> None:
        self.settings = settings
        self.mongo = mongo
        self.registry = registry
        self.influx = influx
        self.erp = erp

    @staticmethod
    def _normalize_product_id(product_id: str) -> str:
        if product_id == "EV-PM-4C-S":
            return "1"
        if product_id == "EV-PM-4C-P":
            return "2"
        return product_id

    @staticmethod
    def generate_order_id() -> str:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"ORD-{timestamp}"

    def create_order(self, data: dict[str, Any]) -> dict[str, Any]:
        product_id = self._normalize_product_id(str(data.get("product_id", "1")))
        quantity = int(data.get("quantity", 10))
        customer = str(data.get("customer", "H Motors"))
        customer_po = str(data.get("customer_po", ""))
        delivery_date = str(data.get("delivery_date", ""))

        order_id = self.generate_order_id()
        mes_order_id = self.influx.create_mes_order(order_id, product_id, quantity)
        erp_result = self.erp.create_sales_order(
            mes_order_id=mes_order_id,
            product_id=product_id,
            quantity=quantity,
            customer=customer,
            customer_po=customer_po,
            delivery_date=delivery_date,
        )
        if not erp_result.get("success"):
            raise RuntimeError(f"Failed to create ERP sales order: {erp_result.get('error', 'unknown error')}")
        if erp_result.get("sales_order") and not erp_result.get("mock"):
            submit_result = self.erp.submit_sales_order(erp_result["sales_order"])
            if not submit_result.get("success"):
                raise RuntimeError(f"Failed to submit ERP sales order: {submit_result.get('error', 'unknown error')}")

        scada_path = f"/scada/{order_id}"
        scada_url = f"{self.settings.public_base_url.rstrip('/')}{scada_path}"
        metadata = OrderMetadata(
            order_id=order_id,
            mes_order_id=mes_order_id,
            product_id=product_id,
            quantity=quantity,
            customer=erp_result.get("customer", customer),
            customer_po=erp_result.get("customer_po", customer_po),
            delivery_date=erp_result.get("delivery_date", delivery_date),
            sales_order=erp_result.get("sales_order"),
            scada_path=scada_path,
            scada_url=scada_url,
        )
        self.registry.register(metadata)
        self.registry.start_order(order_id)

        order_doc = {
            "order_id": order_id,
            "mes_order_id": mes_order_id,
            "runtime_id": f"runtime-{order_id}",
            "product_id": product_id,
            "quantity": quantity,
            "status": "running",
            "created_at": metadata.created_at,
            "sales_order": erp_result.get("sales_order"),
            "customer": erp_result.get("customer", customer),
            "delivery_date": erp_result.get("delivery_date", delivery_date),
            "customer_po": erp_result.get("customer_po", customer_po),
            "order_value": erp_result.get("order_value"),
            "currency": erp_result.get("currency"),
            "scada_path": scada_path,
            "scada_url": scada_url,
            "service_port": self.settings.port,
        }
        self.mongo.orders.update_one({"order_id": order_id}, {"$set": order_doc}, upsert=True)
        self.mongo.orders_current.update_one(
            {"order.id": mes_order_id},
            {
                "$set": {
                    "order": {
                        "id": mes_order_id,
                        "order_id": order_id,
                        "product_id": product_id,
                        "quantity": quantity,
                        "state": "running",
                    },
                    "erp_sales_order": erp_result.get("sales_order"),
                    "erp_customer": erp_result.get("customer", customer),
                    "erp_delivery_date": erp_result.get("delivery_date", delivery_date),
                    "erp_customer_po": erp_result.get("customer_po", customer_po),
                    "erp_order_value": erp_result.get("order_value"),
                    "erp_currency": erp_result.get("currency"),
                    "updated_at": metadata.created_at,
                }
            },
            upsert=True,
        )
        return {
            "order_id": order_id,
            "mes_order_id": mes_order_id,
            "sales_order": erp_result.get("sales_order"),
            "customer": erp_result.get("customer", customer),
            "scada_url": scada_url,
            "scada_path": scada_path,
            "container_id": f"runtime-{order_id}",
            "port": self.settings.port,
            "status": "running",
        }

    def stop_order(self, order_id: str) -> dict[str, Any]:
        order = self.mongo.orders.find_one({"order_id": order_id})
        if not order:
            raise KeyError("Order not found")
        self.registry.stop_order(order_id)
        mes_order_id = self._finalize_order_completion(order)
        return {"order_id": order_id, "mes_order_id": mes_order_id, "status": "stopped"}

    def handle_order_completed(self, order_id: str) -> None:
        order = self.mongo.orders.find_one({"order_id": order_id})
        if not order:
            return
        self._finalize_order_completion(order)

    def _finalize_order_completion(self, order: dict[str, Any]) -> str | None:
        order_id = str(order.get("order_id", ""))
        mes_order_id = order.get("mes_order_id")
        product_id = self._normalize_product_id(str(order.get("product_id", "1")))
        quantity = int(order.get("quantity", 0))
        if mes_order_id:
            self.influx.update_mes_order_status(str(mes_order_id), "complete", quantity, product_id)
        now = datetime.now(timezone.utc)
        self.mongo.orders.update_one(
            {"order_id": order_id},
            {"$set": {"status": "stopped", "stopped_at": now}},
        )
        self.mongo.orders_current.update_one(
            {"order.order_id": order_id},
            {"$set": {"order.state": "complete", "updated_at": now}},
        )
        return str(mes_order_id) if mes_order_id else None

    def reconcile_stale_orders(self) -> int:
        reconciled = 0
        rows = self.mongo.orders.find({"status": {"$in": ["running", "paused"]}})
        for order in rows:
            order_id = order.get("order_id")
            if not order_id or self.registry.get_runtime(str(order_id)) is not None:
                continue
            self._finalize_order_completion(order)
            reconciled += 1
        return reconciled

    def list_orders(self) -> dict[str, Any]:
        rows = list(
            self.mongo.orders.find(
                {"status": {"$in": ["running", "paused"]}},
                {
                    "_id": 0,
                    "order_id": 1,
                    "runtime_id": 1,
                    "service_port": 1,
                    "created_at": 1,
                    "customer": 1,
                    "sales_order": 1,
                    "scada_url": 1,
                    "scada_path": 1,
                },
            )
        )
        active_rows = []
        for row in rows:
            order_id = row.get("order_id")
            if not order_id:
                continue
            if self.registry.get_runtime(order_id) is None:
                continue
            active_rows.append(row)
        return {"active_orders": [serialize_document(row) for row in active_rows]}

    def get_order(self, order_id: str) -> dict[str, Any]:
        row = self.mongo.orders.find_one({"order_id": order_id}, {"_id": 0})
        if not row:
            raise KeyError("Order not found")
        runtime = self.registry.get_runtime(order_id)
        data = serialize_document(row) or {}
        if runtime is not None:
            data["runtime"] = runtime.snapshot()
        return data

    def system_status(self) -> dict[str, Any]:
        active_count = self.mongo.orders.count_documents({"status": "running"})
        return {
            "active_containers": active_count,
            "available_ports": None,
            "port_range": "single-service",
            "docker_connected": False,
            "service_mode": "in_process",
        }

    def start_runtime(self, order_id: str) -> dict[str, Any]:
        if self.mongo.orders.find_one({"order_id": order_id}) is None:
            raise KeyError("Order not found")
        runtime = self.registry.start_order(order_id)
        self.mongo.orders.update_one({"order_id": order_id}, {"$set": {"status": "running"}})
        self.mongo.orders_current.update_one(
            {"order.order_id": order_id},
            {"$set": {"order.state": "running", "updated_at": datetime.now(timezone.utc)}},
        )
        return runtime.snapshot()

    def pause_runtime(self, order_id: str) -> dict[str, Any]:
        if self.mongo.orders.find_one({"order_id": order_id}) is None:
            raise KeyError("Order not found")
        runtime = self.registry.pause_order(order_id)
        self.mongo.orders.update_one({"order_id": order_id}, {"$set": {"status": "paused"}})
        self.mongo.orders_current.update_one(
            {"order.order_id": order_id},
            {"$set": {"order.state": "paused", "updated_at": datetime.now(timezone.utc)}},
        )
        return runtime.snapshot()
