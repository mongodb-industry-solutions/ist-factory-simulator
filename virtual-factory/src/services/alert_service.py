from __future__ import annotations

from typing import Any

from services.machine_service import MachineService


class AlertService:
    def __init__(self, machine_service: MachineService) -> None:
        self.machine_service = machine_service

    def list_alerts(self, *, order_id: str | None, limit: int) -> dict[str, Any]:
        return self.machine_service.get_alerts(order_id=order_id, limit=limit)
