from __future__ import annotations
import importlib.util, json, math, pathlib, sys

ROOT = pathlib.Path(r"E:\OpenCode\多口快充模块pcb设计\psu_v2_2")
OUT = pathlib.Path(__file__).resolve().parent
SRC = ROOT / "sim" / "run_psu_v2_2_sims.py"
spec = importlib.util.spec_from_file_location("psu_existing_sims", SRC)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
mod.SIM_DIR = OUT
ng = mod.NgSpiceRunner()
summary = {
    "metadata": {
        "audit_date": "2026-12-12",
        "source_script": str(SRC),
        "pcb_sha256": "2C8876CB87D5157783557B9108D435B8999FAEF64D08BDA1C6B9F2D7068B2A3C",
        "model_scope": "Replay of available subsystem models plus LLC magnetizing-inductance tolerance sweep. Not a coupled full-board/control-loop model.",
        "lm_spec_uH": "140 ±5%",
        "lm_sweep_uH": [133, 140, 147],
        "controller_model": "L6599 switching/protection behavior is not modeled; short-circuit current-sense threshold exceedance is not a protection pass."
    },
    "sim1_aux_lnk305": mod.sim1_lnk305_66khz_and_otp(ng),
    "sim2_fan_controller": mod.sim2_xl1509_buck_fan(ng),
    "sim3_sr_snubber": mod.sim3_sr_snubber(ng),
    "sim4_output_cap_ripple": mod.sim4_output_cap_ripple(ng),
    "sim5_secondary_ocp_startup_stability": mod.sim5_ocp_startup_and_stability(ng),
    "sim6_llc_lm_sweep": {"cases": {}, "controller_response_modeled": False, "short_protection_pass": False}
}
for label, vbus, fsw, rac in [
    ("rated_850W_380V_88kHz", 380.0, 88e3, 37.94),
    ("overload_989W_380V_80kHz", 380.0, 80e3, 32.62),
    ("short_5ohm_397V_100kHz", 397.0, 100e3, 5.0),
]:
    T = 1.0 / fsw
    for lm_uH in (133.0, 140.0, 147.0):
        cir = f"""* Current V2.2 LLC resonant tank fragment; {label}; Lm={lm_uH:g}uH
V_hb hb_sw 0 PULSE(0 {vbus:.1f} 0 40n 40n {0.5*T - 40e-9:.7e} {T:.7e})
L_r hb_sw res_n 22u
L_m res_n cr_ret {lm_uH:.1f}u
R_ac res_n cr_ret {rac:.2f}
C_r cr_ret 0 99n IC={vbus/2:.1f}
C_311 cr_ret isen_raw 1n IC={vbus/2:.1f}
D_304 0 isen_raw D_4148
D_305 isen_raw isen_sense D_4148
R_316 isen_sense 0 6.8
R_319 isen_sense isen_pin 100
C_312 isen_pin 0 1n
.model D_4148 D(Is=2.52n Rs=0.568 N=1.752)
.options method=gear reltol=0.004 trtol=7
.tran 20n {40*T:.7e} {32*T:.7e} uic
.end
"""
        stem = f"sim6_{label}_Lm{int(lm_uH)}uH"
        (OUT / f"{stem}.cir").write_text(cir, encoding="utf-8")
        vec = ng.run_circuit(cir, ["time", "v(isen_pin)", "i(L_r)"])
        i = vec["i(L_r)"]
        t = vec["time"]
        summary["sim6_llc_lm_sweep"]["cases"][stem] = {
            "bus_voltage_V": vbus,
            "switch_frequency_kHz": round(fsw/1e3, 3),
            "equivalent_ac_load_ohm": rac,
            "lm_uH": lm_uH,
            "i_lr_peak_A": round(max(abs(x) for x in i), 4),
            "i_lr_rms_A": round(mod.rms_uniform(t, i), 4),
            "i_sense_peak_V": round(max(vec["v(isen_pin)" ]), 5),
            "isen_ocp_threshold_V": 0.8,
            "sense_threshold_exceeded": max(vec["v(isen_pin)"]) >= 0.8,
            "interpretation": "Node-level model only; no L6599 shutdown, latch, hiccup, or restart behavior."
        }
summary["all_subsystem_models_returned_pass"] = all(summary[k].get("pass", False) for k in ["sim1_aux_lnk305", "sim2_fan_controller", "sim3_sr_snubber", "sim4_output_cap_ripple", "sim5_secondary_ocp_startup_stability"])
(OUT / "simulation_audit_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(summary, indent=2, ensure_ascii=False))
