from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request


router = APIRouter(tags=["metrics"])


def _aggregation_service(request: Request):
    return request.app.state.aggregation_service


@router.get("/api/metrics/overview")
def get_metrics_overview(
    request: Request,
    order_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
):
    try:
        return _aggregation_service(request).build_metrics_overview(order_id=order_id, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
