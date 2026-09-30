from __future__ import annotations

import threading
from collections.abc import Callable

from runtime.models import OrderMetadata, OrderRuntime
from runtime.order_runner import OrderRunner


class RuntimeRegistry:
    def __init__(
        self,
        *,
        publish_event: Callable[[dict], None],
        publish_state: Callable[[dict], None],
        on_order_completed: Callable[[str], None] | None = None,
        laser_welding_quality_ok: Callable[[str], bool] | None = None,
    ) -> None:
        self._publish_event = publish_event
        self._publish_state = publish_state
        self._on_order_completed = on_order_completed
        self._laser_welding_quality_ok = laser_welding_quality_ok
        self._lock = threading.Lock()
        self._runtimes: dict[str, OrderRuntime] = {}
        self._runners: dict[str, OrderRunner] = {}

    def set_on_order_completed(self, callback: Callable[[str], None]) -> None:
        self._on_order_completed = callback
        for runner in self._runners.values():
            runner.set_completion_callback(callback)

    def register(self, metadata: OrderMetadata) -> OrderRuntime:
        runtime = OrderRuntime(metadata=metadata)
        runner = OrderRunner(
            runtime,
            publish_event=self._publish_event,
            publish_state=self._publish_state,
            on_order_completed=self._on_order_completed,
            laser_welding_quality_ok=self._laser_welding_quality_ok,
        )
        with self._lock:
            self._runtimes[metadata.order_id] = runtime
            self._runners[metadata.order_id] = runner
        return runtime

    def get_runtime(self, order_id: str) -> OrderRuntime | None:
        return self._runtimes.get(order_id)

    def get_runner(self, order_id: str) -> OrderRunner | None:
        return self._runners.get(order_id)

    def start_order(self, order_id: str) -> OrderRuntime:
        runner = self._require_runner(order_id)
        runner.start()
        return self._runtimes[order_id]

    def pause_order(self, order_id: str) -> OrderRuntime:
        runner = self._require_runner(order_id)
        runner.pause()
        return self._runtimes[order_id]

    def stop_order(self, order_id: str, *, reason: str = "manual_stop") -> OrderRuntime:
        runner = self._require_runner(order_id)
        runner.terminate(reason=reason)
        return self._runtimes[order_id]

    def list_runtimes(self) -> list[OrderRuntime]:
        return list(self._runtimes.values())

    def shutdown(self) -> None:
        for order_id in list(self._runners):
            try:
                self.stop_order(order_id, reason="service_shutdown")
            except KeyError:
                continue

    def _require_runner(self, order_id: str) -> OrderRunner:
        runner = self._runners.get(order_id)
        if runner is None:
            raise KeyError(order_id)
        return runner
