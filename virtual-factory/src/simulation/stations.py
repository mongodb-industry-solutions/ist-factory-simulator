"""Metric simulation utilities for the EV pouch battery line."""

from __future__ import annotations

import random
from typing import Any


RNG = random.Random(20241201)
_module_id_counter = 1

GRADE_CODES = {0: "A", 1: "B", 2: "C", 3: "Reject"}


def _prob(probability: float) -> bool:
    return RNG.random() < probability


def simulate_cell_screening(cell_id: int) -> dict[str, Any]:
    ocv = round(RNG.uniform(3.60, 3.75), 3)
    ir_milliohm = round(RNG.uniform(1.0, 4.0), 3)
    roll = RNG.random()
    if roll < 0.60:
        grade_code = 0
    elif roll < 0.85:
        grade_code = 1
    elif roll < 0.97:
        grade_code = 2
    else:
        grade_code = 3
    return {
        "cell_id": cell_id,
        "ocv_v": ocv,
        "ir_milliohm": ir_milliohm,
        "grade_code": grade_code,
        "grade": GRADE_CODES[grade_code],
    }


def simulate_tab_processing(cell_id: int | None) -> dict[str, Any]:
    deviation = round(RNG.uniform(0.05, 0.20), 3) * (1 if _prob(0.5) else -1)
    cleanliness = round(RNG.uniform(0.85, 1.00), 3)
    process_ok = _prob(RNG.uniform(0.96, 0.99))
    return {
        "cell_id": cell_id,
        "trim_dev_mm": deviation,
        "cleanliness_score": cleanliness,
        "process_ok": process_ok,
    }


def simulate_zfold(layer_count: int) -> dict[str, Any]:
    alignment_err_mm = round(RNG.uniform(0.0, 0.15), 3)
    return {
        "layer_count": layer_count,
        "alignment_err_mm": alignment_err_mm,
        "alignment_ok": alignment_err_mm <= 0.10,
        "stack_height_mm": round(RNG.uniform(8.0, 14.0), 3),
    }


def simulate_module_pre_assembly(batch_id: int) -> dict[str, Any]:
    del batch_id
    global _module_id_counter
    fit_align_mm = round(RNG.uniform(0.0, 0.4), 3)
    clamp_force_n = int(RNG.uniform(200, 800))
    module_id = _module_id_counter
    _module_id_counter += 1
    return {
        "fit_align_mm": fit_align_mm,
        "clamp_force_n": clamp_force_n,
        "module_id": module_id,
    }


def simulate_laser_welding() -> dict[str, Any]:
    laser_power_w = int(RNG.uniform(300, 800))
    weld_ok = _prob(RNG.uniform(0.97, 0.995))
    weld_points = RNG.randint(4, 8)
    return {
        "laser_power_w": laser_power_w,
        "weld_ok": weld_ok,
        "weld_points": weld_points,
    }


def simulate_ultrasonic_welding() -> dict[str, Any]:
    weld_energy_j = round(RNG.uniform(150, 350), 2)
    weld_time_ms = int(RNG.uniform(70, 180))
    weld_ok = _prob(RNG.uniform(0.97, 0.99))
    return {
        "weld_energy_j": weld_energy_j,
        "weld_time_ms": weld_time_ms,
        "weld_ok": weld_ok,
    }


def simulate_tim_and_plate() -> dict[str, Any]:
    return {
        "tim_volume_ml": round(RNG.uniform(0.6, 1.5), 3),
        "tim_thickness_mm": round(RNG.uniform(0.10, 0.25), 3),
        "align_offset_mm": round(RNG.uniform(0.0, 0.15), 3),
    }


def simulate_sealing() -> dict[str, Any]:
    seal_pressure_bar = round(RNG.uniform(2.0, 3.5), 3)
    return {
        "seal_temp_c": int(RNG.uniform(140, 170)),
        "seal_pressure_bar": seal_pressure_bar,
        "seal_pressure_kpa": round(seal_pressure_bar * 100, 3),
        "seal_ok": _prob(RNG.uniform(0.98, 0.998)),
    }


def simulate_leak_test() -> dict[str, Any]:
    leak_rate_pa_m3_s = RNG.uniform(1e-7, 1e-6)
    pass_bool = leak_rate_pa_m3_s < 6e-7
    return {
        "leak_rate_pa_m3_s": leak_rate_pa_m3_s,
        "leak_rate_pa_l_s": leak_rate_pa_m3_s * 1000,
        "test_pressure_kpa": int(RNG.uniform(70, 180)),
        "pass": pass_bool,
    }


def simulate_pack_eol() -> dict[str, Any]:
    config = RNG.choice(["4S", "1S4P"])
    if config == "4S":
        pack_voltage_v = round(RNG.uniform(14.5, 14.95), 3)
        pack_ir_milliohm = round(RNG.uniform(4.0, 10.0), 3)
    else:
        pack_voltage_v = round(RNG.uniform(3.62, 3.74), 3)
        pack_ir_milliohm = round(RNG.uniform(0.6, 1.3), 3)
    return {
        "config": config,
        "pack_voltage_v": pack_voltage_v,
        "pack_ir_milliohm": pack_ir_milliohm,
        "pack_current_a": round(RNG.uniform(20.0, 35.0), 3),
        "pack_resistance_mohm": pack_ir_milliohm,
        "insulation_resistance_mohm": round(RNG.uniform(500.0, 900.0), 3),
        "pass": True,
    }
