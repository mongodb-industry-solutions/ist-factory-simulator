from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateOrderRequest(BaseModel):
    product_id: str = "1"
    quantity: int = Field(default=10, ge=1)
    customer: str = "H Motors"
    customer_po: str = ""
    delivery_date: str = ""


class StopOrderRequest(BaseModel):
    order_id: str


class ThresholdsRequest(BaseModel):
    order_id: str
    temperature_threshold: float = 100
    vibration_threshold: float = 50


class LaserMetricsRequest(BaseModel):
    order_id: str
    temperature: float = 0
    vibration: float = 0


class ErrorResponse(BaseModel):
    error: str


class JsonDictResponse(BaseModel):
    data: dict[str, Any]
