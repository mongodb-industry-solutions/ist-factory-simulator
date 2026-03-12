from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from api.schemas import LaserMetricsRequest, ThresholdsRequest


router = APIRouter(tags=["machines"])


def _machine_service(request: Request):
    return request.app.state.machine_service


def _alert_service(request: Request):
    return request.app.state.alert_service


def _aggregation_service(request: Request):
    return request.app.state.aggregation_service


@router.post("/api/machines/laser-welding/thresholds")
def set_laser_welding_thresholds(payload: ThresholdsRequest, request: Request):
    try:
        return _machine_service(request).set_laser_welding_thresholds(
            payload.order_id,
            payload.temperature_threshold,
            payload.vibration_threshold,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/machines/laser-welding/thresholds")
def get_laser_welding_thresholds(request: Request, order_id: str = Query(...)):
    try:
        return _machine_service(request).get_laser_welding_thresholds(order_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/api/machines/laser-welding/metrics")
def send_laser_welding_metrics(payload: LaserMetricsRequest, request: Request):
    try:
        return _machine_service(request).send_laser_welding_metrics(
            payload.order_id,
            payload.temperature,
            payload.vibration,
        )
    except LookupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/machines/events")
def get_machine_events(
    request: Request,
    order_id: str | None = Query(default=None),
    station: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
):
    try:
        return _machine_service(request).get_machine_events(order_id=order_id, station=station, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/production-units")
def get_production_units(
    request: Request,
    limit: int = Query(default=10, ge=1, le=100),
):
    try:
        return _aggregation_service(request).list_production_units(limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/alerts")
def get_alerts(
    request: Request,
    order_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
):
    try:
        return _alert_service(request).list_alerts(order_id=order_id, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
