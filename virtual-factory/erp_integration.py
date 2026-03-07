"""
ERPNext Integration Module
Auto-creates Sales Orders and retrieves customer info
"""

import os
import requests
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from dotenv import load_dotenv

load_dotenv()

ERPNEXT_URL = os.getenv("ERPNEXT_URL", "http://localhost:8080")
ERPNEXT_API_KEY = os.getenv("ERPNEXT_API_KEY", "")
ERPNEXT_API_SECRET = os.getenv("ERPNEXT_API_SECRET", "")

# ERPNext configuration (from your instance)
ERPNEXT_COMPANY = "EV Battery Maker"
ERPNEXT_WAREHOUSE = "Stores - EV"
ERPNEXT_PRICE_LIST = "Standard Selling"
ERPNEXT_CURRENCY = "CAD"

# Product mapping
PRODUCT_MAP = {
    "1": {"item_code": "EV-PM-4C-S", "item_name": "EV Battery Module 4-Cell Series", "rate": 550.00},
    "2": {"item_code": "EV-PM-4C-P", "item_name": "EV Battery Module 4-Cell Parallel", "rate": 575.00},
    "EV-PM-4C-S": {"item_code": "EV-PM-4C-S", "item_name": "EV Battery Module 4-Cell Series", "rate": 550.00},
    "EV-PM-4C-P": {"item_code": "EV-PM-4C-P", "item_name": "EV Battery Module 4-Cell Parallel", "rate": 575.00},
}


def get_headers() -> Dict[str, str]:
    """Get authorization headers for ERPNext API"""
    return {
        "Authorization": f"token {ERPNEXT_API_KEY}:{ERPNEXT_API_SECRET}",
        "Content-Type": "application/json"
    }


def is_erpnext_configured() -> bool:
    """Check if ERPNext credentials are configured"""
    return bool(ERPNEXT_API_KEY and ERPNEXT_API_SECRET)


def get_customers() -> List[Dict[str, str]]:
    """
    Get list of customers from ERPNext
    
    Returns:
        List of customer dicts with name and customer_name
    """
    if not is_erpnext_configured():
        return [{"name": "Demo Customer", "customer_name": "Demo Customer"}]
    
    try:
        response = requests.get(
            f"{ERPNEXT_URL}/api/resource/Customer",
            headers=get_headers(),
            params={"fields": '["name", "customer_name"]', "limit_page_length": 100},
            timeout=10
        )
        
        if response.status_code == 200:
            return response.json().get("data", [])
        return []
    except requests.exceptions.RequestException:
        return []


def create_customer(customer_name: str) -> Dict[str, Any]:
    """
    Create a new customer in ERPNext
    
    Args:
        customer_name: Name of the customer
    
    Returns:
        Dict with customer details or error
    """
    if not is_erpnext_configured():
        return {
            "success": True,
            "mock": True,
            "name": customer_name,
            "customer_name": customer_name
        }
    
    customer_data = {
        "doctype": "Customer",
        "customer_name": customer_name,
        "customer_type": "Company"
    }
    
    try:
        response = requests.post(
            f"{ERPNEXT_URL}/api/resource/Customer",
            json=customer_data,
            headers=get_headers(),
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json().get("data", {})
            return {
                "success": True,
                "name": data.get("name"),
                "customer_name": data.get("customer_name")
            }
        else:
            return {
                "success": False,
                "error": response.text
            }
    except requests.exceptions.RequestException as e:
        return {
            "success": False,
            "error": str(e)
        }


def get_or_create_customer(customer_name: str) -> Dict[str, Any]:
    """
    Get existing customer or create new one
    
    Args:
        customer_name: Name of the customer
    
    Returns:
        Dict with customer details
    """
    if not is_erpnext_configured():
        return {
            "success": True,
            "mock": True,
            "name": customer_name,
            "customer_name": customer_name
        }
    
    # First try to get existing customer
    try:
        response = requests.get(
            f"{ERPNEXT_URL}/api/resource/Customer/{requests.utils.quote(customer_name)}",
            headers=get_headers(),
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json().get("data", {})
            return {
                "success": True,
                "name": data.get("name"),
                "customer_name": data.get("customer_name")
            }
    except requests.exceptions.RequestException:
        pass
    
    # Customer doesn't exist, create it
    return create_customer(customer_name)


def create_sales_order(
    mes_order_id: str,
    product_id: str,
    quantity: int,
    customer: str,
    customer_po: str = "",
    delivery_date: str = ""
) -> Dict[str, Any]:
    """
    Create a Sales Order in ERPNext
    
    Args:
        mes_order_id: MES order ID (used to link with MES)
        product_id: Product ID (1 or 2)
        quantity: Number of units to produce
        customer: Customer name
        customer_po: Customer PO number (optional)
        delivery_date: Delivery date YYYY-MM-DD (optional)
    
    Returns:
        Dict with sales_order details or error
    """
    product = PRODUCT_MAP.get(product_id, PRODUCT_MAP["1"])
    
    # Default delivery date to 7 days from now if not provided
    if not delivery_date:
        delivery_date = (datetime.utcnow() + timedelta(days=7)).strftime("%Y-%m-%d")
    
    # Calculate order value
    order_value = quantity * product.get("rate", 550.00)
    
    if not is_erpnext_configured():
        # Return mock data if ERPNext not configured
        return {
            "success": True,
            "mock": True,
            "sales_order": f"SAL-ORD-MOCK-{mes_order_id}",
            "customer": customer or "Demo Customer",
            "delivery_date": delivery_date,
            "customer_po": customer_po or "",
            "order_value": order_value,
            "currency": ERPNEXT_CURRENCY,
            "item_code": product["item_code"],
            "quantity": quantity
        }
    
    # Ensure customer exists
    customer_result = get_or_create_customer(customer)
    if not customer_result.get("success"):
        return {
            "success": False,
            "error": f"Failed to get/create customer: {customer_result.get('error')}"
        }
    
    customer_name = customer_result.get("name", customer)
    
    # Build Sales Order document
    sales_order_data = {
        "doctype": "Sales Order",
        "customer": customer_name,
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
                "warehouse": ERPNEXT_WAREHOUSE
            }
        ]
    }
    
    try:
        response = requests.post(
            f"{ERPNEXT_URL}/api/resource/Sales%20Order",
            json=sales_order_data,
            headers=get_headers(),
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json().get("data", {})
            return {
                "success": True,
                "sales_order": data.get("name"),
                "customer": data.get("customer"),
                "delivery_date": data.get("delivery_date"),
                "customer_po": data.get("po_no", ""),
                "order_value": data.get("grand_total", order_value),
                "currency": data.get("currency", ERPNEXT_CURRENCY),
                "item_code": product["item_code"],
                "quantity": quantity
            }
        else:
            # Try to parse error message
            error_msg = response.text
            try:
                error_data = response.json()
                if "_server_messages" in error_data:
                    import json
                    msgs = json.loads(error_data["_server_messages"])
                    if msgs:
                        error_msg = json.loads(msgs[0]).get("message", error_msg)
            except:
                pass
            
            print(f"[erp] Failed to create Sales Order: {error_msg}")
            
            # Return mock data so simulator can continue
            return {
                "success": True,
                "mock": True,
                "erp_error": error_msg,
                "sales_order": f"SAL-ORD-MOCK-{mes_order_id}",
                "customer": customer,
                "delivery_date": delivery_date,
                "customer_po": customer_po or f"MES-{mes_order_id}",
                "order_value": order_value,
                "currency": ERPNEXT_CURRENCY,
                "item_code": product["item_code"],
                "quantity": quantity
            }
    except requests.exceptions.RequestException as e:
        print(f"[erp] Connection error: {e}")
        # Return mock data if ERPNext is not reachable
        return {
            "success": True,
            "mock": True,
            "connection_error": str(e),
            "sales_order": f"SAL-ORD-MOCK-{mes_order_id}",
            "customer": customer or "Demo Customer",
            "delivery_date": delivery_date,
            "customer_po": customer_po or f"MES-{mes_order_id}",
            "order_value": order_value,
            "currency": ERPNEXT_CURRENCY,
            "item_code": product["item_code"],
            "quantity": quantity
        }


def submit_sales_order(sales_order_name: str) -> Dict[str, Any]:
    """
    Submit a Sales Order in ERPNext (change docstatus from 0 to 1)
    
    Args:
        sales_order_name: Sales Order name (e.g., SAL-ORD-2026-00001)
    
    Returns:
        Dict with result
    """
    if not is_erpnext_configured():
        return {"success": True, "mock": True}
    
    try:
        # ERPNext uses PUT with docstatus=1 to submit
        response = requests.put(
            f"{ERPNEXT_URL}/api/resource/Sales%20Order/{requests.utils.quote(sales_order_name)}",
            json={"docstatus": 1},
            headers=get_headers(),
            timeout=10
        )
        
        if response.status_code == 200:
            return {"success": True, "submitted": True}
        else:
            print(f"[erp] Failed to submit Sales Order: {response.text}")
            return {"success": False, "error": response.text}
    except requests.exceptions.RequestException as e:
        print(f"[erp] Connection error submitting Sales Order: {e}")
        return {"success": False, "error": str(e)}


def get_sales_order(sales_order_name: str) -> Optional[Dict[str, Any]]:
    """
    Get Sales Order details from ERPNext
    
    Args:
        sales_order_name: Sales Order name (e.g., SAL-ORD-2026-00001)
    
    Returns:
        Dict with sales order details or None
    """
    if not is_erpnext_configured():
        return None
    
    try:
        response = requests.get(
            f"{ERPNEXT_URL}/api/resource/Sales%20Order/{requests.utils.quote(sales_order_name)}",
            headers=get_headers(),
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json().get("data", {})
            items = data.get("items", [])
            first_item = items[0] if items else {}
            
            return {
                "sales_order": data.get("name"),
                "customer": data.get("customer"),
                "delivery_date": data.get("delivery_date"),
                "customer_po": data.get("po_no", ""),
                "order_value": data.get("grand_total", 0),
                "currency": data.get("currency", ERPNEXT_CURRENCY),
                "status": data.get("status"),
                "item_code": first_item.get("item_code"),
                "quantity": first_item.get("qty", 0)
            }
        return None
    except requests.exceptions.RequestException:
        return None
