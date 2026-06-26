from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

import requests

from config import Settings


ERPNEXT_COMPANY = "EV Battery Maker"
ERPNEXT_WAREHOUSE = "Stores - EV"
ERPNEXT_PRICE_LIST = "Standard Selling"
ERPNEXT_CURRENCY = "CAD"
ERPNEXT_RETRY_ATTEMPTS = 12
ERPNEXT_RETRY_DELAY_SEC = 5

PRODUCT_MAP = {
    "1": {"item_code": "EV-PM-4C-S", "item_name": "EV Battery Module 4-Cell Series", "rate": 550.00},
    "2": {"item_code": "EV-PM-4C-P", "item_name": "EV Battery Module 4-Cell Parallel", "rate": 575.00},
    "EV-PM-4C-S": {"item_code": "EV-PM-4C-S", "item_name": "EV Battery Module 4-Cell Series", "rate": 550.00},
    "EV-PM-4C-P": {"item_code": "EV-PM-4C-P", "item_name": "EV Battery Module 4-Cell Parallel", "rate": 575.00},
}


class ErpGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"token {self.settings.erpnext_api_key}:{self.settings.erpnext_api_secret}",
            "Content-Type": "application/json",
        }

    def is_configured(self) -> bool:
        return bool(self.settings.erpnext_api_key and self.settings.erpnext_api_secret)

    @staticmethod
    def _is_retryable_auth_response(response: requests.Response) -> bool:
        return response.status_code in {401, 403} and "AuthenticationError" in response.text

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        last_attempt = ERPNEXT_RETRY_ATTEMPTS - 1
        for attempt in range(ERPNEXT_RETRY_ATTEMPTS):
            try:
                response = requests.request(method, url, **kwargs)
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
                if attempt == last_attempt:
                    raise
                time.sleep(ERPNEXT_RETRY_DELAY_SEC)
                continue
            if self._is_retryable_auth_response(response) and attempt < last_attempt:
                time.sleep(ERPNEXT_RETRY_DELAY_SEC)
                continue
            return response
        raise RuntimeError("unreachable ERPNext retry state")

    def _mock_order(
        self,
        *,
        mes_order_id: str,
        product_id: str,
        quantity: int,
        customer: str,
        customer_po: str,
        delivery_date: str,
    ) -> dict[str, Any]:
        product = PRODUCT_MAP.get(product_id, PRODUCT_MAP["1"])
        return {
            "success": True,
            "mock": True,
            "sales_order": f"SAL-ORD-MOCK-{mes_order_id}",
            "customer": customer or "Demo Customer",
            "delivery_date": delivery_date,
            "customer_po": customer_po or f"MES-{mes_order_id}",
            "order_value": quantity * product.get("rate", 550.00),
            "currency": ERPNEXT_CURRENCY,
            "item_code": product["item_code"],
            "quantity": quantity,
        }

    def get_or_create_customer(self, customer_name: str) -> dict[str, Any]:
        if not self.is_configured():
            return {
                "success": True,
                "mock": True,
                "name": customer_name,
                "customer_name": customer_name,
            }
        try:
            response = self._request(
                "GET",
                f"{self.settings.erpnext_url}/api/resource/Customer/{quote(customer_name)}",
                headers=self._headers(),
                timeout=10,
            )
            if response.status_code == 200:
                data = response.json().get("data", {})
                return {"success": True, "name": data.get("name"), "customer_name": data.get("customer_name")}
        except requests.exceptions.RequestException:
            pass
        try:
            response = self._request(
                "POST",
                f"{self.settings.erpnext_url}/api/resource/Customer",
                json={"doctype": "Customer", "customer_name": customer_name, "customer_type": "Company"},
                headers=self._headers(),
                timeout=10,
            )
            if response.status_code == 200:
                data = response.json().get("data", {})
                return {"success": True, "name": data.get("name"), "customer_name": data.get("customer_name")}
            return {"success": False, "error": response.text}
        except requests.exceptions.RequestException as exc:
            return {"success": False, "error": str(exc)}

    def create_sales_order(
        self,
        *,
        mes_order_id: str,
        product_id: str,
        quantity: int,
        customer: str,
        customer_po: str = "",
        delivery_date: str = "",
    ) -> dict[str, Any]:
        product = PRODUCT_MAP.get(product_id, PRODUCT_MAP["1"])
        if not delivery_date:
            delivery_date = (datetime.utcnow() + timedelta(days=7)).strftime("%Y-%m-%d")
        if not self.is_configured():
            return self._mock_order(
                mes_order_id=mes_order_id,
                product_id=product_id,
                quantity=quantity,
                customer=customer,
                customer_po=customer_po,
                delivery_date=delivery_date,
            )

        customer_result = self.get_or_create_customer(customer)
        if not customer_result.get("success"):
            return {"success": False, "error": f"Failed to get/create customer: {customer_result.get('error')}"}

        payload = {
            "doctype": "Sales Order",
            "customer": customer_result.get("name", customer),
            "delivery_date": delivery_date,
            "po_no": customer_po if customer_po else f"MES-{mes_order_id}",
            "company": ERPNEXT_COMPANY,
            "currency": ERPNEXT_CURRENCY,
            "selling_price_list": ERPNEXT_PRICE_LIST,
            "order_type": "Sales",
            "items": [
                {
                    "item_code": product["item_code"],
                    "qty": quantity,
                    "rate": product["rate"],
                    "delivery_date": delivery_date,
                    "warehouse": ERPNEXT_WAREHOUSE,
                }
            ],
        }
        try:
            response = self._request(
                "POST",
                f"{self.settings.erpnext_url}/api/resource/Sales%20Order",
                json=payload,
                headers=self._headers(),
                timeout=10,
            )
            if response.status_code == 200:
                data = response.json().get("data", {})
                return {
                    "success": True,
                    "sales_order": data.get("name"),
                    "customer": data.get("customer"),
                    "delivery_date": data.get("delivery_date"),
                    "customer_po": data.get("po_no", ""),
                    "order_value": data.get("grand_total"),
                    "currency": data.get("currency", ERPNEXT_CURRENCY),
                    "item_code": product["item_code"],
                    "quantity": quantity,
                }
            error_msg = response.text
            try:
                error_data = response.json()
                if "_server_messages" in error_data:
                    messages = json.loads(error_data["_server_messages"])
                    if messages:
                        error_msg = json.loads(messages[0]).get("message", error_msg)
            except Exception:
                pass
            print(f"[erp] Failed to create Sales Order: {error_msg}")
            return {"success": False, "error": error_msg}
        except requests.exceptions.RequestException as exc:
            print(f"[erp] Connection error: {exc}")
            return {"success": False, "error": str(exc)}

    def submit_sales_order(self, sales_order_name: str) -> dict[str, Any]:
        if not self.is_configured():
            return {"success": True, "mock": True}
        try:
            response = self._request(
                "PUT",
                f"{self.settings.erpnext_url}/api/resource/Sales%20Order/{quote(sales_order_name)}",
                json={"docstatus": 1},
                headers=self._headers(),
                timeout=10,
            )
            if response.status_code == 200:
                return {"success": True, "submitted": True}
            print(f"[erp] Failed to submit Sales Order: {response.text}")
            return {"success": False, "error": response.text}
        except requests.exceptions.RequestException as exc:
            print(f"[erp] Connection error submitting Sales Order: {exc}")
            return {"success": False, "error": str(exc)}
