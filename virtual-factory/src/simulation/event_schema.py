from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TypedDict


MetricValue = float | int | str | bool | list[int]


class StationEvent(TypedDict):
    event_id: str
    station: str
    batch_id: int
    order_id: str
    metrics: dict[str, MetricValue]
    ok: bool
    ts_iso: str


class LineStateEvent(TypedDict, total=False):
    event_type: str
    status: str
    order_id: str
    reason: str
    ts_iso: str


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_station_event(
    station: str,
    batch_id: int,
    order_id: str,
    metrics: dict[str, MetricValue],
    ok: bool = True,
) -> StationEvent:
    return {
        "event_id": str(uuid.uuid4()),
        "station": station,
        "batch_id": batch_id,
        "order_id": order_id,
        "metrics": metrics,
        "ok": ok,
        "ts_iso": utc_now_iso(),
    }


def make_line_state_event(status: str, order_id: str, reason: str | None = None) -> LineStateEvent:
    event: LineStateEvent = {
        "event_type": "line_state",
        "status": status,
        "order_id": order_id,
        "ts_iso": utc_now_iso(),
    }
    if reason:
        event["reason"] = reason
    return event
