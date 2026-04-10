from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse


router = APIRouter(tags=["scada"])


def _registry(request: Request):
    return request.app.state.registry


def _order_service(request: Request):
    return request.app.state.order_service


def _missing_order_message(order_id: str, request: Request) -> str:
    order = request.app.state.mongo.orders.find_one({"order_id": order_id}, {"_id": 0, "status": 1})
    status = (order or {}).get("status")
    if status == "stopped":
        return f"Order {order_id} is no longer active in SCADA because it already finished."
    return f"Order {order_id} could not be opened. It may have already finished or the ID may be incorrect."


@router.get("/scada")
def scada_orders(request: Request):
    try:
        active_orders = _order_service(request).list_orders()["active_orders"]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return request.app.state.templates.TemplateResponse(
        request,
        "scada_index.html",
        {
            "request": request,
            "active_orders": active_orders,
        },
    )


@router.get("/scada/unavailable")
def scada_unavailable(request: Request):
    return request.app.state.templates.TemplateResponse(
        request,
        "scada_unavailable.html",
        {
            "request": request,
            "message": request.query_params.get(
                "message",
                "This SCADA order is not available anymore.",
            ),
        },
    )


@router.get("/scada/{order_id}")
def scada_page(order_id: str, request: Request):
    runtime = _registry(request).get_runtime(order_id)
    if runtime is None:
        return RedirectResponse(
            url=f"/scada/unavailable?{urlencode({'message': _missing_order_message(order_id, request)})}",
            status_code=303,
        )
    return request.app.state.templates.TemplateResponse(
        request,
        "scada.html",
        {
            "request": request,
            "order_id": order_id,
            "stations": request.app.state.stations,
            "orders_path": "/scada",
        },
    )


@router.get("/scada/{order_id}/api/state")
def scada_state(order_id: str, request: Request):
    runtime = _registry(request).get_runtime(order_id)
    if runtime is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return runtime.snapshot()


@router.post("/scada/{order_id}/api/start")
def scada_start(order_id: str, request: Request):
    try:
        _order_service(request).start_runtime(order_id)
        return {"ok": True}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/scada/{order_id}/api/stop")
def scada_stop(order_id: str, request: Request):
    try:
        _order_service(request).pause_runtime(order_id)
        return {"ok": True}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
