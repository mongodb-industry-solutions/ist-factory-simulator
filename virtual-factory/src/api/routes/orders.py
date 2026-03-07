from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from api.schemas import CreateOrderRequest, StopOrderRequest


router = APIRouter(tags=["orders"])


def _order_service(request: Request):
    return request.app.state.order_service


@router.post("/api/orders/create", status_code=status.HTTP_201_CREATED)
def create_order(payload: CreateOrderRequest, request: Request):
    try:
        return _order_service(request).create_order(payload.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/api/orders/stop")
def stop_order(payload: StopOrderRequest, request: Request):
    try:
        return _order_service(request).stop_order(payload.order_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/orders")
def list_orders(request: Request):
    try:
        return _order_service(request).list_orders()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/orders/{order_id}")
def get_order(order_id: str, request: Request):
    try:
        return _order_service(request).get_order(order_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
