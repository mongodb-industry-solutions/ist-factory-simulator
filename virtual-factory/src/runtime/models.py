from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal

from simulation.event_schema import StationEvent
from simulation.line_state import DEFAULT_CYCLE_TIMES_MS


RuntimeStatus = Literal["stopped", "running"]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class OrderMetadata:
    order_id: str
    mes_order_id: str
    product_id: str
    quantity: int
    customer: str
    customer_po: str
    delivery_date: str
    sales_order: str | None = None
    scada_path: str = ""
    scada_url: str = ""
    created_at: datetime = field(default_factory=utcnow)


@dataclass
class FactoryState:
    status: RuntimeStatus = "stopped"
    batch_id: int = 0
    last_results: dict[str, StationEvent] = field(default_factory=dict)
    buffers: dict[str, int] = field(
        default_factory=lambda: {
            "graded_cells_ready": 0,
            "processed_tabs_ready": 0,
            "stacks_ready": 0,
        }
    )
    cycle_times_ms: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_CYCLE_TIMES_MS))
    current_stack_inflight: bool = False
    current_stage_label: str = ""
    completed_this_cycle: bool = False
    next_cell_id: int = 1
    current_stage_idx: int = 0
    current_prep_step: int = 1
    processed_cell_ids: list[int] = field(default_factory=list)
    current_stack_cell_ids: list[int] = field(default_factory=list)


@dataclass
class OrderRuntime:
    metadata: OrderMetadata
    state: FactoryState = field(default_factory=FactoryState)
    lock: threading.Lock = field(default_factory=threading.Lock)
    stop_event: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    started_at: datetime | None = None
    stopped_at: datetime | None = None

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            return {
                "order_id": self.metadata.order_id,
                "mes_order_id": self.metadata.mes_order_id,
                "product_id": self.metadata.product_id,
                "quantity": self.metadata.quantity,
                "status": self.state.status,
                "batch_id": self.state.batch_id,
                "last_results": dict(self.state.last_results),
                "buffers": dict(self.state.buffers),
                "cycle_times_ms": dict(self.state.cycle_times_ms),
                "current_stack_inflight": self.state.current_stack_inflight,
                "current_stage_label": self.state.current_stage_label,
                "created_at": self.metadata.created_at.isoformat(),
                "started_at": self.started_at.isoformat() if self.started_at else None,
                "stopped_at": self.stopped_at.isoformat() if self.stopped_at else None,
            }
