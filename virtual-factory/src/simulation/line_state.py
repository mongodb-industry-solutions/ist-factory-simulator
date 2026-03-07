from __future__ import annotations


STATIONS = [
    {"name": "Cell Screening", "step": "Cell Screening", "output_label": "Graded cells"},
    {"name": "Tab Processing", "step": "Tab Processing", "output_label": "Cells with processed tabs"},
    {"name": "Z-Fold Stacking", "step": "Z-Fold Stacking", "output_label": "One completed stack"},
    {"name": "Module Pre-Assembly", "step": "Module Pre-Assembly", "output_label": "Mechanically assembled module"},
    {"name": "Laser Tab Welding", "step": "Laser Tab Welding", "output_label": "Welded module"},
    {"name": "Ultrasonic Busbar Welding", "step": "Ultrasonic Busbar Welding", "output_label": "Electrically complete module"},
    {"name": "TIM Dispensing & Cooling Plate Assembly", "step": "TIM Dispensing & Cooling Plate Assembly", "output_label": "Module with cooling plate"},
    {"name": "Pouch / Pack Sealing", "step": "Pouch / Pack Sealing", "output_label": "Sealed pack"},
    {"name": "Helium Leak Test", "step": "Helium Leak Test", "output_label": "Leak-OK or Leak-NG pack"},
    {"name": "Pack EOL Test", "step": "Pack EOL Test", "output_label": "Final validated pack"},
]

DEFAULT_CYCLE_TIMES_MS = {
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
}
