from __future__ import annotations
import json
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from time import sleep
from typing import Dict, TypedDict, Literal

from flask import Flask, jsonify, Response
from dotenv import load_dotenv
from mqtt_pub import publish_event, publish_state
from simulator import (
    simulate_cell_screening,
    simulate_tab_processing,
    simulate_zfold,
    simulate_module_pre_assembly,
    simulate_laser_welding,
    simulate_ultrasonic_welding,
    simulate_tim_and_plate,
    simulate_sealing,
    simulate_leak_test,
    simulate_pack_eol,
)

# Load environment
load_dotenv()

# Get ORDER_ID from environment (for container mode)
ORDER_ID = os.getenv("ORDER_ID", "")
TARGET_QUANTITY = int(os.getenv("QUANTITY", "0"))  # 0 means infinite (manual mode)

# --- Types
Status = Literal["stopped", "running"]

class StationResult(TypedDict):
    station: str
    batch_id: int
    order_id: str  # Added for multi-order support
    metrics: Dict[str, float | int | str | bool]
    ok: bool
    ts_iso: str
 
@dataclass
class FactoryState:
    status: Status = "stopped"
    batch_id: int = 0
    last_results: Dict[str, StationResult] = field(default_factory=dict)
    buffers: Dict[str, int] = field(default_factory=lambda: {
        "graded_cells_ready": 0,
        "processed_tabs_ready": 0,
        "stacks_ready": 0,
    })
    cycle_times_ms: Dict[str, int] = field(default_factory=lambda: {
        "Cell Screening": 200,
        "Tab Processing": 200,
        "Z-Fold Stacking": 200,
        "Module Pre-Assembly": 200,
        "Laser Tab Welding": 200,
        "Ultrasonic Busbar Welding": 200,
        "TIM Dispensing & Cooling Plate Assembly": 200,
        "Pouch / Pack Sealing": 200,
        "Helium Leak Test": 200,
        "Pack EOL Test": 200,
    })
    current_stack_inflight: bool = False
    current_stage_label: str = ""
    completed_this_cycle: bool = False
    # Tracking cell IDs for stations 1 and 2
    next_cell_id: int = 1
    # Index of current stack stage 4..10 when inflight; 0 means none
    current_stage_idx: int = 0
    # Prep phase scheduler: 1=Cell Screening, 2=Tab Processing, 3=Z-Fold attempt
    current_prep_step: int = 1
    # Lineage tracking
    processed_cell_ids: list[int] = field(default_factory=list)
    current_stack_cell_ids: list[int] = field(default_factory=list)

# --- Global state & lock
STATE = FactoryState()
LOCK = threading.Lock()
LOOP_THREAD: threading.Thread | None = None
STOP_EVENT = threading.Event()

DATA_LOG_PATH = Path("data/events.jsonl")
DATA_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

# --- Helpers
def snapshot() -> Dict:
    with LOCK:
        return {
            "status": STATE.status,
            "batch_id": STATE.batch_id,
            "last_results": dict(STATE.last_results),
            "buffers": dict(STATE.buffers),
            "cycle_times_ms": dict(STATE.cycle_times_ms),
            "current_stack_inflight": STATE.current_stack_inflight,
            "current_stage_label": STATE.current_stage_label,
        }

def append_event(result: StationResult) -> None:
    line = json.dumps(result, separators=(",", ":"))
    with open(DATA_LOG_PATH, "a", buffering=1) as f:
        f.write(line + "\n")
    
def station_cell_screening(batch_id: int) -> StationResult:
    sleep(STATE.cycle_times_ms["Cell Screening"] / 1000)
    with LOCK:
        cell_id = STATE.next_cell_id
        STATE.next_cell_id += 1
        STATE.buffers["graded_cells_ready"] += 1
    metrics = simulate_cell_screening(cell_id)
    res: StationResult = {
        "station": "Cell Screening",
        "batch_id": 0,
        "order_id": ORDER_ID,
        "metrics": metrics,
        "ok": True,
        "ts_iso": datetime.utcnow().isoformat(),
    }
    return res


def station_tab_processing(batch_id: int) -> StationResult:
    sleep(STATE.cycle_times_ms["Tab Processing"] / 1000)
    with LOCK:
        # For simplicity, reuse latest screened cell_id when available
        if STATE.buffers["graded_cells_ready"] > 0:
            STATE.buffers["graded_cells_ready"] -= 1
            STATE.buffers["processed_tabs_ready"] += 1
            ok = True
            # approximate cell id: previous produced id - remaining graded
            cell_id = STATE.next_cell_id - STATE.buffers["graded_cells_ready"] - 1
        else:
            ok = False
            cell_id = None
    metrics = simulate_tab_processing(cell_id) | {"process_ok": ok}
    # Record lineage only for successful tab processing
    if ok and cell_id is not None:
        with LOCK:
            STATE.processed_cell_ids.append(cell_id)
    res: StationResult = {
        "station": "Tab Processing",
        "batch_id": 0,
        "order_id": ORDER_ID,
        "metrics": metrics,
        "ok": ok,
        "ts_iso": datetime.utcnow().isoformat(),
    }
    return res


def station_zfold(batch_id: int) -> StationResult | None:
    sleep(STATE.cycle_times_ms["Z-Fold Stacking"] / 1000)
    formed = False
    with LOCK:
        if STATE.buffers["processed_tabs_ready"] >= 4:
            STATE.buffers["processed_tabs_ready"] -= 4
            STATE.buffers["stacks_ready"] += 1
            STATE.current_stack_inflight = True
            STATE.current_stage_label = "One completed stack"
            formed = True
    if not formed:
        # No stack formed, do not emit a result
        return None
    # Consume exactly four processed cell IDs for lineage
    with LOCK:
        if len(STATE.processed_cell_ids) >= 4:
            STATE.current_stack_cell_ids = STATE.processed_cell_ids[:4]
            STATE.processed_cell_ids = STATE.processed_cell_ids[4:]
        else:
            # Fallback: insufficient lineage (should not happen normally)
            STATE.current_stack_cell_ids = []
    metrics = simulate_zfold(4) | {"cell_ids": STATE.current_stack_cell_ids}
    return {
        "station": "Z-Fold Stacking",
        "batch_id": batch_id,
        "order_id": ORDER_ID,
        "metrics": metrics,
        "ok": True,
        "ts_iso": datetime.utcnow().isoformat(),
    }


def station_stage(name: str, metrics: Dict[str, float | int | str | bool], batch_id: int, label: str) -> StationResult | None:
    sleep(STATE.cycle_times_ms[name] / 1000)
    with LOCK:
        if not STATE.current_stack_inflight:
            # No stack to process; do not emit a result
            return None
        STATE.current_stage_label = label
        if name == "Pack EOL Test":
            STATE.current_stack_inflight = False
            STATE.completed_this_cycle = True
    # Attach lineage if a stack is inflight
    with LOCK:
        lineage = list(STATE.current_stack_cell_ids) if STATE.current_stack_cell_ids else []
    enriched = dict(metrics)
    if lineage:
        enriched["cell_ids"] = lineage
    return {
        "station": name,
        "batch_id": batch_id,
        "order_id": ORDER_ID,
        "metrics": enriched,
        "ok": True,
        "ts_iso": datetime.utcnow().isoformat(),
    }

STATION_FUNCS = [
    station_cell_screening,
    station_tab_processing,
    station_zfold,
    lambda b: station_stage("Module Pre-Assembly", {"fit_align_mm": 0.2, "clamp_force_n": 150, "module_id": f"M-{b}"}, b, "Mechanically assembled module"),
    lambda b: station_stage("Laser Tab Welding", {"laser_power_w": 800, "weld_ok": True, "weld_points": 24}, b, "Welded module"),
    lambda b: station_stage("Ultrasonic Busbar Welding", {"weld_energy_j": 120, "weld_time_ms": 300, "weld_ok": True}, b, "Electrically complete module"),
    lambda b: station_stage("TIM Dispensing & Cooling Plate Assembly", {"tim_volume_ml": 3.0, "tim_thickness_mm": 0.8, "align_offset_mm": 0.1}, b, "Module with cooling plate"),
    lambda b: station_stage("Pouch / Pack Sealing", {"seal_temp_c": 180, "seal_pressure_kpa": 200, "seal_ok": True}, b, "Sealed pack"),
    lambda b: station_stage("Helium Leak Test", {"leak_rate_pa_l_s": 1.0, "test_pressure_kpa": 100, "pass": True}, b, "Leak-OK or Leak-NG pack"),
    lambda b: station_stage("Pack EOL Test", {"pack_voltage_v": 14.8, "pack_ir_milliohm": 120, "pass": True}, b, "Final validated pack"),
]

# --- Main loop (single background thread, guarded by LOCK)

def run_line_loop():
    # Initialize batch_id=1 on first start
    with LOCK:
        if STATE.batch_id == 0:
            STATE.batch_id = 1
    while not STOP_EVENT.is_set():
        with LOCK:
            running = STATE.status == "running"
            current_batch = STATE.batch_id
        if not running:
            sleep(0.1)
            continue
        # Advance exactly ONE station per loop iteration to avoid double updates
        ran_any = False
        # Always try prep stations first when no stack inflight
        with LOCK:
            inflight = STATE.current_stack_inflight
            stage_idx = STATE.current_stage_idx
        if not inflight:
            # Deterministic round-robin of prep steps: 1 -> 2 -> 3 -> 1 ...
            with LOCK:
                prep_step = STATE.current_prep_step
            if prep_step == 1:
                result = station_cell_screening(current_batch)
                #append_event(result)
                publish_event(result)
                with LOCK:
                    STATE.last_results[result["station"]] = result
                    STATE.current_prep_step = 2
            elif prep_step == 2:
                result = station_tab_processing(current_batch)
                #append_event(result)
                publish_event(result)
                with LOCK:
                    STATE.last_results[result["station"]] = result
                    STATE.current_prep_step = 3
            else:  # prep_step == 3
                result = station_zfold(current_batch)
                if result is not None:
                    #append_event(result)
                    publish_event(result)
                    with LOCK:
                        STATE.last_results[result["station"]] = result
                        STATE.current_stage_idx = 4
                # Always advance prep step back to 1 regardless of success to avoid sticking
                with LOCK:
                    STATE.current_prep_step = 1
        else:
            # Stack inflight: run exactly one stage function based on current_stage_idx
            name_by_idx = {
                4: ("Module Pre-Assembly", lambda b: station_stage("Module Pre-Assembly", simulate_module_pre_assembly(b), b, "Mechanically assembled module")),
                5: ("Laser Tab Welding", lambda b: station_stage("Laser Tab Welding", simulate_laser_welding(), b, "Welded module")),
                6: ("Ultrasonic Busbar Welding", lambda b: station_stage("Ultrasonic Busbar Welding", simulate_ultrasonic_welding(), b, "Electrically complete module")),
                7: ("TIM Dispensing & Cooling Plate Assembly", lambda b: station_stage("TIM Dispensing & Cooling Plate Assembly", simulate_tim_and_plate(), b, "Module with cooling plate")),
                8: ("Pouch / Pack Sealing", lambda b: station_stage("Pouch / Pack Sealing", simulate_sealing(), b, "Sealed pack")),
                9: ("Helium Leak Test", lambda b: station_stage("Helium Leak Test", simulate_leak_test(), b, "Leak-OK or Leak-NG pack")),
                10: ("Pack EOL Test", lambda b: station_stage("Pack EOL Test", simulate_pack_eol(), b, "Final validated pack")),
            }
            _, func = name_by_idx.get(stage_idx, (None, None))
            if func is not None:
                result = func(current_batch)
                if result is not None:
                    #append_event(result)
                    publish_event(result)
                    with LOCK:
                        STATE.last_results[result["station"]] = result
                        # Advance stage index; if finished at 10, allow batch increment on next check
                        if stage_idx < 10:
                            STATE.current_stage_idx = stage_idx + 1
                ran_any = True
        # After finishing EOL, increment batch id
        with LOCK:
            if STATE.completed_this_cycle:
                STATE.batch_id += 1
                STATE.completed_this_cycle = False
                STATE.current_stage_idx = 0
                # Clear current stack lineage after batch completion
                STATE.current_stack_cell_ids.clear()
                
                # Auto-stop if target quantity reached (container mode)
                # Note: batch_id was just incremented, so we check > not >=
                if TARGET_QUANTITY > 0 and STATE.batch_id > TARGET_QUANTITY:
                    print(f"✓ Target quantity ({TARGET_QUANTITY}) reached. Auto-stopping production.")
                    sleep(2.0)  # Let MQTT finish
                    STATE.status = "stopped"
                    
                    # Publish stop event
                    publish_state({
                        "event_type": "line_state",
                        "status": "stopped",
                        "order_id": ORDER_ID,
                        "reason": "target_quantity_reached",
                        "ts_iso": datetime.utcnow().isoformat()
                    })
                    
                    print(f"Production stopped. {STATE.batch_id} batches completed.")

# --- Flask app
app = Flask(__name__)
load_dotenv()

@app.get("/api/state")
def api_state() -> Response:
    return jsonify(snapshot())

@app.post("/api/start")
def api_start() -> Response:
    with LOCK:
        STATE.status = "running"
    # Publish line state change to MQTT
    state_event = {
        "event_type": "line_state",
        "status": "running",
        "ts_iso": datetime.utcnow().isoformat(),
    }
    publish_state(state_event)
    return jsonify({"ok": True})

@app.post("/api/stop")
def api_stop() -> Response:
    with LOCK:
        STATE.status = "stopped"
    # Publish line state change to MQTT
    state_event = {
        "event_type": "line_state",
        "status": "stopped",
        "ts_iso": datetime.utcnow().isoformat(),
    }
    publish_state(state_event)
    return jsonify({"ok": True})

@app.get("/")
def index() -> Response:
    return Response(
                """
                <!doctype html>
                <html>
                <head>
                        <meta charset="utf-8" />
                        <title>EV Pouch Line SCADA</title>
                        <style>
                                body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 2rem; }
                                h1 { margin-bottom: 1rem; }
                                .controls { margin-bottom: 1rem; }
                                button { margin-right: .5rem; padding: .5rem 1rem; }
                                table { border-collapse: collapse; width: 100%; }
                                th, td { border: 1px solid #ddd; padding: .5rem; text-align: left; }
                                th { background: #f0f0f0; }
                        </style>
                </head>
                <body>
                        <h1>EV Pouch Battery Assembly Line</h1>
                        <div class="controls">
                            <button onclick="start()">Start</button>
                            <button onclick="stop()">Stop</button>
                        </div>
                                                <table>
                            <thead>
                                <tr>
                                      <th>Machine</th>
                                      <th>Cell ID</th>
                                      <th>Current Batch ID</th>
                                    <th>Step</th>
                                                <th>Output</th>
                                                <th>Metrics</th>
                                </tr>
                            </thead>
                            <tbody id="rows"></tbody>
                        </table>
                        <script>
                                const stations = [
                                    { name: 'Cell Screening', step: 'Cell Screening', outputLabel: 'Graded cells' },
                                    { name: 'Tab Processing', step: 'Tab Processing', outputLabel: 'Cells with processed tabs' },
                                    { name: 'Z-Fold Stacking', step: 'Z-Fold Stacking', outputLabel: 'One completed stack' },
                                    { name: 'Module Pre-Assembly', step: 'Module Pre-Assembly', outputLabel: 'Mechanically assembled module' },
                                    { name: 'Laser Tab Welding', step: 'Laser Tab Welding', outputLabel: 'Welded module' },
                                    { name: 'Ultrasonic Busbar Welding', step: 'Ultrasonic Busbar Welding', outputLabel: 'Electrically complete module' },
                                    { name: 'TIM Dispensing & Cooling Plate Assembly', step: 'TIM Dispensing & Cooling Plate Assembly', outputLabel: 'Module with cooling plate' },
                                    { name: 'Pouch / Pack Sealing', step: 'Pouch / Pack Sealing', outputLabel: 'Sealed pack' },
                                    { name: 'Helium Leak Test', step: 'Helium Leak Test', outputLabel: 'Leak-OK or Leak-NG pack' },
                                    { name: 'Pack EOL Test', step: 'Pack EOL Test', outputLabel: 'Final validated pack' },
                                ];

                                function render(data) {
                                        const tbody = document.getElementById('rows');
                                        tbody.innerHTML = '';
                                        stations.forEach(st => {
                                                const lr = data.last_results?.[st.name] || null;
                                        let batchId = lr ? lr.batch_id : data.batch_id;
                                        // For prep stations 1 & 2, hide batch id if 0
                                        if ((st.name === 'Cell Screening' || st.name === 'Tab Processing') && lr && lr.batch_id === 0) {
                                            batchId = '';
                                        }
                                                                                                const output = lr ? st.outputLabel : '';
                                                                                                // Show cell_id separately only for first two stations
                                                                                                let cellId = '';
                                                                                                if (lr && (st.name === 'Cell Screening' || st.name === 'Tab Processing')) {
                                                                                                        cellId = lr.metrics?.cell_id ?? '';
                                                                                                }
                                                                                                const metrics = lr ? JSON.stringify(lr.metrics) : '';
                                                const tr = document.createElement('tr');
                                                tr.innerHTML = `
                                                    <td>${st.name}</td>
                                                      <td>${cellId}</td>
                                                      <td>${batchId ?? ''}</td>
                                                    <td>${st.step}</td>
                                                                            <td>${output}</td>
                                                                            <td>${metrics}</td>
                                                `;
                                                tbody.appendChild(tr);
                                        });
                                }

                                async function refresh() {
                                        const res = await fetch('/api/state');
                                        const data = await res.json();
                                        render(data);
                                }
                                async function start() { await fetch('/api/start', {method: 'POST'}); }
                                async function stop() { await fetch('/api/stop', {method: 'POST'}); }
                                setInterval(refresh, 1000);
                                refresh();
                        </script>
                </body>
                </html>
                """,
        mimetype="text/html",
    )

# --- Entrypoint
if __name__ == "__main__":
    # Start the background loop thread once
    LOOP_THREAD = threading.Thread(target=run_line_loop, daemon=True)
    LOOP_THREAD.start()
    
    # Get port from environment (for container mode) or use default
    port = int(os.getenv("PORT", "5003"))
    host = os.getenv("HOST", "0.0.0.0")  # Listen on all interfaces in container
    
    print(f"Starting SCADA on {host}:{port}")
    if ORDER_ID:
        print(f"Running in container mode with ORDER_ID: {ORDER_ID}")
        # Auto-start production when running in container mode
        with LOCK:
            STATE.status = "running"
            STATE.batch_id = 1
        # Publish auto-start event
        publish_state({
            "event_type": "line_state",
            "status": "running",
            "order_id": ORDER_ID,
            "ts_iso": datetime.utcnow().isoformat()
        })
        print(f"Auto-started production for order {ORDER_ID}")
    
    app.run(host=host, port=port)
