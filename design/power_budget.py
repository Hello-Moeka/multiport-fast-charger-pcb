"""First-pass power and buck-ripple calculations; not measured performance."""
import json
import math
from pathlib import Path

targets = json.loads(Path(__file__).with_name('design_targets.json').read_text(encoding='utf8'))
ports = {name: p['hardware_budget_W'] for name, p in targets['ports'].items()}
total = sum(ports.values())
vin = targets['input']['voltage_V']
auxiliary_w = targets['aux_input_budget_W']
supply_w = vin * targets['input']['provisional_current_A']
efficiency_cases = []
for efficiency in (0.92, 0.94, 0.95):
    converter_in = total / efficiency
    efficiency_cases.append({
        "assumed_efficiency": efficiency,
        "converter_input_w": round(converter_in, 2),
        "converter_loss_w": round(converter_in - total, 2),
        "input_including_aux_w": round(converter_in + auxiliary_w, 2),
        "input_current_a_at_nominal": round((converter_in + auxiliary_w) / vin, 2),
        "input_current_a_at_minimum": round((converter_in + auxiliary_w) / targets['input']['min_V'], 2),
        "supply_headroom_w": round(supply_w - converter_in - auxiliary_w, 2),
    })

# CCM ideal buck: delta_I = Vout*(1-Vout/Vin)/(L*f).
# Sweep the mathematical worst ripple point as well as common output voltages.
# 5A here is a conservative power-stage envelope, not a promised PDO at all voltages.
ripple_cases = []
for condition, input_v, inductance_h, frequency_hz in (
    ("nominal", vin, 10e-6, 180e3),
    ("C_tolerance_corner_V1.0.1", targets['input']['max_V'], 8e-6, 160e3),
    ("A_nominal_SW3516H", vin, 22e-6, 125e3),
    ("A_tolerance_corner_SW3516H", targets['input']['max_V'], 17.6e-6, 110e3),
):
    for output_v in sorted({5.0, 9.0, 12.0, 15.0, 20.0, 28.0, input_v / 2}):
        if condition.startswith('A_') and output_v>20.5:
            continue
        delta = output_v * (1 - output_v / input_v) / (inductance_h * frequency_hz)
        load_a = 5.0
        ripple_cases.append({
            "condition": condition, "vin_v": input_v, "vout_v": output_v,
            "inductance_uh": inductance_h * 1e6, "switching_khz": frequency_hz / 1e3,
            "load_a_envelope": load_a, "delta_i_pp_a": round(delta, 3),
            "inductor_peak_a": round(load_a + delta / 2, 3),
            "inductor_rms_a": round(math.sqrt(load_a**2 + delta**2 / 12), 3),
        })

result = {
    "status": "engineering_estimate_unvalidated",
    "port_hardware_budget_w": ports, "total_hardware_budget_w": total,
    "confirmed_C_target_w": 560, "A_protocol_rating_w": None,
    "provisional_supply": {"voltage_v": vin, "current_a": targets['input']['provisional_current_A'], "power_w": supply_w},
    "auxiliary_budget_w": auxiliary_w,
    "efficiency_cases": efficiency_cases, "buck_ripple_cases": ripple_cases,
    "limitations": [
        "Efficiency is assumed; losses depend on voltage, current, temperature and layout.",
        "Inductance and frequency corners must be checked against final parts and firmware.",
        "Ideal ripple calculation omits inductor saturation, parasitics and control-loop dynamics.",
        "Five amps across the voltage sweep is a conservative envelope, not a protocol claim.",
        "A ports follow default configuration; 100W per A is hardware allowance only.",
    ],
}
out = Path(__file__).with_name("power_budget.json")
out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Output target: {total:g} W; provisional supply: {supply_w:g} W")
for case in efficiency_cases:
    print(f"Assumed efficiency {case['assumed_efficiency']:.0%}: input incl. auxiliary "
          f"{case['input_including_aux_w']:.2f} W, converter heat {case['converter_loss_w']:.2f} W")
worst = max(ripple_cases, key=lambda x: x["inductor_peak_a"])
print(f"Worst ideal inductor peak in sweep: {worst['inductor_peak_a']:.3f} A")
