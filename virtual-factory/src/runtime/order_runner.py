from __future__ import annotations

from collections.abc import Callable
from time import sleep

from runtime.models import OrderRuntime, utcnow
from simulation.event_schema import make_line_state_event, make_station_event
from simulation.stations import (
    simulate_cell_screening,
    simulate_laser_welding,
    simulate_leak_test,
    simulate_module_pre_assembly,
    simulate_pack_eol,
    simulate_sealing,
    simulate_tab_processing,
    simulate_tim_and_plate,
    simulate_ultrasonic_welding,
    simulate_zfold,
)


PublishCallback = Callable[[dict], None]
CompletionCallback = Callable[[str], None]
QualityCallback = Callable[[str], bool]


class OrderRunner:
    def __init__(
        self,
        runtime: OrderRuntime,
        *,
        publish_event: PublishCallback,
        publish_state: PublishCallback,
        on_order_completed: CompletionCallback | None = None,
        laser_welding_quality_ok: QualityCallback | None = None,
    ) -> None:
        self.runtime = runtime
        self._publish_event = publish_event
        self._publish_state = publish_state
        self._on_order_completed = on_order_completed
        self._laser_welding_quality_ok = laser_welding_quality_ok or (lambda _order_id: True)

    def set_completion_callback(self, callback: CompletionCallback | None) -> None:
        self._on_order_completed = callback

    def start(self) -> None:
        with self.runtime.lock:
            if self.runtime.state.batch_id == 0:
                self.runtime.state.batch_id = 1
            self.runtime.state.status = "running"
            self.runtime.started_at = self.runtime.started_at or utcnow()
            should_spawn = self.runtime.thread is None or not self.runtime.thread.is_alive()
        if should_spawn:
            import threading

            self.runtime.stop_event.clear()
            self.runtime.thread = threading.Thread(
                target=self._run_loop,
                daemon=True,
                name=f"order-runner-{self.runtime.metadata.order_id}",
            )
            self.runtime.thread.start()
        self._publish_state(make_line_state_event("running", self.runtime.metadata.order_id))

    def pause(self) -> None:
        with self.runtime.lock:
            self.runtime.state.status = "stopped"
        self._publish_state(make_line_state_event("stopped", self.runtime.metadata.order_id, reason="manual_pause"))

    def terminate(self, reason: str = "manual_stop") -> None:
        with self.runtime.lock:
            self.runtime.state.status = "stopped"
            self.runtime.stopped_at = utcnow()
        self.runtime.stop_event.set()
        self._publish_state(make_line_state_event("stopped", self.runtime.metadata.order_id, reason=reason))
        if self.runtime.thread and self.runtime.thread.is_alive():
            self.runtime.thread.join(timeout=2)

    def _run_loop(self) -> None:
        while not self.runtime.stop_event.is_set():
            with self.runtime.lock:
                if self.runtime.state.status != "running":
                    should_sleep = True
                else:
                    current_batch = self.runtime.state.batch_id
                    inflight = self.runtime.state.current_stack_inflight
                    stage_idx = self.runtime.state.current_stage_idx
                    prep_step = self.runtime.state.current_prep_step
                    should_sleep = False
            if should_sleep:
                sleep(0.1)
                continue

            if not inflight:
                if prep_step == 1:
                    event = self._station_cell_screening()
                    self._record_event(event)
                    with self.runtime.lock:
                        self.runtime.state.current_prep_step = 2
                elif prep_step == 2:
                    event = self._station_tab_processing()
                    self._record_event(event)
                    with self.runtime.lock:
                        self.runtime.state.current_prep_step = 3
                else:
                    event = self._station_zfold(current_batch)
                    if event is not None:
                        self._record_event(event)
                        with self.runtime.lock:
                            self.runtime.state.current_stage_idx = 4
                    with self.runtime.lock:
                        self.runtime.state.current_prep_step = 1
            else:
                stage_events = {
                    4: ("Module Pre-Assembly", simulate_module_pre_assembly(current_batch), "Mechanically assembled module"),
                    5: ("Laser Tab Welding", simulate_laser_welding(), "Welded module"),
                    6: ("Ultrasonic Busbar Welding", simulate_ultrasonic_welding(), "Electrically complete module"),
                    7: ("TIM Dispensing & Cooling Plate Assembly", simulate_tim_and_plate(), "Module with cooling plate"),
                    8: ("Pouch / Pack Sealing", simulate_sealing(), "Sealed pack"),
                    9: ("Helium Leak Test", simulate_leak_test(), "Leak-OK or Leak-NG pack"),
                    10: ("Pack EOL Test", simulate_pack_eol(), "Final validated pack"),
                }
                stage = stage_events.get(stage_idx)
                if stage:
                    name, metrics, label = stage
                    event = self._station_stage(name, metrics, current_batch, label)
                    if event is not None:
                        self._record_event(event)
                        with self.runtime.lock:
                            if stage_idx < 10:
                                self.runtime.state.current_stage_idx = stage_idx + 1

            self._finalize_completed_cycle_if_needed()

    def _sleep_station(self, station_name: str) -> None:
        with self.runtime.lock:
            duration_ms = self.runtime.state.cycle_times_ms[station_name]
        sleep(duration_ms / 1000)

    def _station_cell_screening(self) -> dict:
        self._sleep_station("Cell Screening")
        with self.runtime.lock:
            cell_id = self.runtime.state.next_cell_id
            self.runtime.state.next_cell_id += 1
            self.runtime.state.buffers["graded_cells_ready"] += 1
        return make_station_event(
            "Cell Screening",
            0,
            self.runtime.metadata.order_id,
            simulate_cell_screening(cell_id),
            ok=True,
        )

    def _station_tab_processing(self) -> dict:
        self._sleep_station("Tab Processing")
        with self.runtime.lock:
            if self.runtime.state.buffers["graded_cells_ready"] > 0:
                self.runtime.state.buffers["graded_cells_ready"] -= 1
                self.runtime.state.buffers["processed_tabs_ready"] += 1
                ok = True
                cell_id = self.runtime.state.next_cell_id - self.runtime.state.buffers["graded_cells_ready"] - 1
                self.runtime.state.processed_cell_ids.append(cell_id)
            else:
                ok = False
                cell_id = None
        metrics = simulate_tab_processing(cell_id)
        metrics["process_ok"] = ok
        return make_station_event("Tab Processing", 0, self.runtime.metadata.order_id, metrics, ok=ok)

    def _station_zfold(self, batch_id: int) -> dict | None:
        self._sleep_station("Z-Fold Stacking")
        with self.runtime.lock:
            if self.runtime.state.buffers["processed_tabs_ready"] < 4:
                return None
            self.runtime.state.buffers["processed_tabs_ready"] -= 4
            self.runtime.state.buffers["stacks_ready"] += 1
            self.runtime.state.current_stack_inflight = True
            self.runtime.state.current_stage_label = "One completed stack"
            self.runtime.state.current_stack_cell_ids = self.runtime.state.processed_cell_ids[:4]
            self.runtime.state.processed_cell_ids = self.runtime.state.processed_cell_ids[4:]
            lineage = list(self.runtime.state.current_stack_cell_ids)
        metrics = simulate_zfold(4)
        metrics["cell_ids"] = lineage
        return make_station_event("Z-Fold Stacking", batch_id, self.runtime.metadata.order_id, metrics, ok=True)

    def _station_stage(self, name: str, metrics: dict, batch_id: int, label: str) -> dict | None:
        self._sleep_station(name)
        with self.runtime.lock:
            if not self.runtime.state.current_stack_inflight:
                return None
            self.runtime.state.current_stage_label = label
            if name == "Pack EOL Test":
                self.runtime.state.current_stack_inflight = False
                self.runtime.state.completed_this_cycle = True
            lineage = list(self.runtime.state.current_stack_cell_ids)
        if name == "Laser Tab Welding":
            metrics = dict(metrics)
            critical_sensor_alert = not self._laser_welding_quality_ok(
                self.runtime.metadata.order_id
            )
            metrics["critical_sensor_alert"] = critical_sensor_alert
            if critical_sensor_alert:
                metrics["weld_ok"] = False
        if lineage:
            metrics = dict(metrics)
            metrics["cell_ids"] = lineage
        return make_station_event(name, batch_id, self.runtime.metadata.order_id, metrics, ok=True)

    def _record_event(self, event: dict) -> None:
        with self.runtime.lock:
            self.runtime.state.last_results[event["station"]] = event
        self._publish_event(event)

    def _finalize_completed_cycle_if_needed(self) -> None:
        should_complete = False
        with self.runtime.lock:
            if not self.runtime.state.completed_this_cycle:
                return
            self.runtime.state.batch_id += 1
            self.runtime.state.completed_this_cycle = False
            self.runtime.state.current_stage_idx = 0
            self.runtime.state.current_stack_cell_ids.clear()
            if self.runtime.metadata.quantity > 0 and self.runtime.state.batch_id > self.runtime.metadata.quantity:
                self.runtime.state.status = "stopped"
                self.runtime.stopped_at = utcnow()
                should_complete = True
        if should_complete:
            self._publish_state(
                make_line_state_event(
                    "stopped",
                    self.runtime.metadata.order_id,
                    reason="target_quantity_reached",
                )
            )
            self.runtime.stop_event.set()
            if self._on_order_completed is not None:
                self._on_order_completed(self.runtime.metadata.order_id)
