"""Metric simulation utilities for EV pouch battery line.
Provides functions returning dicts of metrics within realistic ranges.
"""
from __future__ import annotations
import random
from typing import Dict
from math import exp

RNG = random.Random(20241201)

_module_id_counter = 1

GRADE_CODES = {0: "A", 1: "B", 2: "C", 3: "Reject"}

# Helper probability function
def _prob(p: float) -> bool:
    return RNG.random() < p

# Cell Screening
def simulate_cell_screening(cell_id: int) -> Dict[str, float | int | str]:
    ocv = round(RNG.uniform(3.60, 3.75), 3)
    ir_milliohm = round(RNG.uniform(1.0, 4.0), 3)
    # Weighted grade (most cells A/B)
    r = RNG.random()
    if r < 0.60:
        grade_code = 0
    elif r < 0.85:
        grade_code = 1
    elif r < 0.97:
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

# Tab Processing
def simulate_tab_processing(cell_id: int) -> Dict[str, float | int | str | bool]:
    # Updated ranges: deviation ±0.05–±0.20 mm, cleanliness 0.85–1.00
    deviation = round(RNG.uniform(0.05, 0.20), 3) * (1 if _prob(0.5) else -1)
    cleanliness = round(RNG.uniform(0.85, 1.00), 3)
    # Keep a realistic high OK probability (96–99%)
    process_ok = _prob(RNG.uniform(0.96, 0.99))
    return {
        "cell_id": cell_id,
        "trim_dev_mm": deviation,
        "cleanliness_score": cleanliness,
        "process_ok": process_ok,
    }

# Z-Fold Stacking
def simulate_zfold(layer_count: int) -> Dict[str, float | int]:
    # Updated: fixed 4 layers externally; alignment 0.0–0.15 mm; height 8–14 mm
    alignment_err_mm = round(RNG.uniform(0.0, 0.15), 3)
    stack_height_mm = round(RNG.uniform(8.0, 14.0), 3)
    return {
        "layer_count": layer_count,
        "alignment_err_mm": alignment_err_mm,
        "stack_height_mm": stack_height_mm,
    }

# Module Pre-Assembly
def simulate_module_pre_assembly(batch_id: int) -> Dict[str, float | int | str]:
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

# Laser Tab Welding
def simulate_laser_welding() -> Dict[str, float | int | bool]:
    laser_power_w = int(RNG.uniform(300, 800))
    weld_ok = _prob(RNG.uniform(0.97, 0.995))
    weld_points = RNG.randint(4, 8)
    return {
        "laser_power_w": laser_power_w,
        "weld_ok": weld_ok,
        "weld_points": weld_points,
    }

# Ultrasonic Busbar Welding
def simulate_ultrasonic_welding() -> Dict[str, float | int | bool]:
    weld_energy_j = round(RNG.uniform(150, 350), 2)
    weld_time_ms = int(RNG.uniform(70, 180))
    weld_ok = _prob(RNG.uniform(0.97, 0.99))
    return {
        "weld_energy_j": weld_energy_j,
        "weld_time_ms": weld_time_ms,
        "weld_ok": weld_ok,
    }

# TIM Dispensing & Cooling Plate
def simulate_tim_and_plate() -> Dict[str, float]:
    tim_volume_ml = round(RNG.uniform(0.6, 1.5), 3)
    tim_thickness_mm = round(RNG.uniform(0.10, 0.25), 3)
    align_offset_mm = round(RNG.uniform(0.0, 0.15), 3)
    return {
        "tim_volume_ml": tim_volume_ml,
        "tim_thickness_mm": tim_thickness_mm,
        "align_offset_mm": align_offset_mm,
    }

# Pouch / Pack Sealing
def simulate_sealing() -> Dict[str, float | int | bool]:
    seal_temp_c = int(RNG.uniform(140, 170))
    seal_pressure_bar = round(RNG.uniform(2.0, 3.5), 3)
    seal_ok = _prob(RNG.uniform(0.98, 0.998))
    return {
        "seal_temp_c": seal_temp_c,
        "seal_pressure_bar": seal_pressure_bar,
        "seal_ok": seal_ok,
    }

# Helium Leak Test
def simulate_leak_test() -> Dict[str, float | int | bool]:
    leak_rate_pa_m3_s = RNG.uniform(1e-7, 1e-6)
    test_pressure_kpa = int(RNG.uniform(70, 180))
    # Pass if leak rate below threshold nearer lower end
    pass_bool = leak_rate_pa_m3_s < 6e-7
    return {
        "leak_rate_pa_m3_s": leak_rate_pa_m3_s,
        "test_pressure_kpa": test_pressure_kpa,
        "pass": pass_bool,
    }

# Pack EOL Test
def simulate_pack_eol() -> Dict[str, float | int]:
    # Randomly choose configuration: 4S or 1S4P
    config = RNG.choice(["4S", "1S4P"])
    if config == "4S":
        pack_voltage_v = round(RNG.uniform(14.5, 14.95), 3)  # Always in passing range
        pack_ir_milliohm = round(RNG.uniform(4.0, 10.0), 3)  # Always in passing range
        pass_bool = True  # Always pass
    else:
        pack_voltage_v = round(RNG.uniform(3.62, 3.74), 3)  # Always in passing range
        pack_ir_milliohm = round(RNG.uniform(0.6, 1.3), 3)  # Always in passing range
        pass_bool = True  # Always pass
    return {
        "config": config,
        "pack_voltage_v": pack_voltage_v,
        "pack_ir_milliohm": pack_ir_milliohm,
        "pass": pass_bool,
    }
