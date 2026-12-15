import ctypes
import json
import math
import os
import pathlib
import subprocess
import sys
from PIL import Image, ImageDraw

SIM_DIR = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\sim")
DLL_DIR = r"C:\Program Files\lceda-pro-sim"

CONFIGS = [
    {"id": "A_baseline",             "label": "A: 2x470u + C:2x220u + A:1x220u (3140uF)", "n_main": 2, "n_c": 2, "n_a": 1},
    {"id": "B_main1x470",            "label": "B: 1x470u + C:2x220u + A:1x220u (2670uF)", "n_main": 1, "n_c": 2, "n_a": 1},
    {"id": "C_cport1x220_main2x470", "label": "C: 2x470u + C:1x220u + A:1x220u (2260uF)", "n_main": 2, "n_c": 1, "n_a": 1},
    {"id": "D_cport1x220_main1x470", "label": "D: 1x470u + C:1x220u + A:1x220u (1790uF)", "n_main": 1, "n_c": 1, "n_a": 1},
    {"id": "E_cport1x220_main0",     "label": "E: 0x470u + C:1x220u + A:1x220u (1320uF)", "n_main": 0, "n_c": 1, "n_a": 1},
]


class VectorInfo(ctypes.Structure):
    _fields_ = [
        ("v_name", ctypes.c_char_p),
        ("v_type", ctypes.c_int),
        ("v_flags", ctypes.c_short),
        ("v_realdata", ctypes.POINTER(ctypes.c_double)),
        ("v_compdata", ctypes.c_void_p),
        ("v_length", ctypes.c_int),
    ]


def run_ngspice_text(cir_text: str, vec_names: list[str]) -> dict:
    os.add_dll_directory(DLL_DIR)
    lib = ctypes.CDLL(os.path.join(DLL_DIR, "ngspice.dll"))

    SEND_CHAR = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    SEND_STAT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    CTRL_EXIT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)

    logs = []

    def _on_char(msg, ident, userdata):
        if msg:
            logs.append(msg.decode("utf-8", errors="ignore"))
        return 0

    def _on_stat(msg, ident, userdata):
        return 0

    def _on_exit(status, immediate, quit_flag, ident, userdata):
        return 0

    cb_char = SEND_CHAR(_on_char)
    cb_stat = SEND_STAT(_on_stat)
    cb_exit = CTRL_EXIT(_on_exit)

    lib.ngSpice_Init.argtypes = [SEND_CHAR, SEND_STAT, CTRL_EXIT, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.ngSpice_Init.restype = ctypes.c_int
    lib.ngSpice_Circ.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
    lib.ngSpice_Circ.restype = ctypes.c_int
    lib.ngSpice_Command.argtypes = [ctypes.c_char_p]
    lib.ngSpice_Command.restype = ctypes.c_int
    lib.ngGet_Vec_Info.argtypes = [ctypes.c_char_p]
    lib.ngGet_Vec_Info.restype = ctypes.POINTER(VectorInfo)

    if lib.ngSpice_Init(cb_char, cb_stat, cb_exit, None, None, None, None) != 0:
        raise RuntimeError("ngSpice_Init failed")

    lines = cir_text.splitlines()
    arr = (ctypes.c_char_p * (len(lines) + 1))()
    for i, line in enumerate(lines):
        arr[i] = line.encode("utf-8")
    arr[len(lines)] = None

    if lib.ngSpice_Circ(arr) != 0:
        raise RuntimeError("ngSpice_Circ failed:\n" + "\n".join(logs[-20:]))
    if lib.ngSpice_Command(b"run") != 0:
        raise RuntimeError("ngSpice_Command(run) failed:\n" + "\n".join(logs[-20:]))

    vectors = {}
    for name in vec_names:
        p = lib.ngGet_Vec_Info(name.encode("utf-8"))
        if not p:
            raise RuntimeError(f"Vector '{name}' not found.\n" + "\n".join(logs[-20:]))
        vi = p.contents
        if vi.v_length <= 0 or not vi.v_realdata:
            raise RuntimeError(f"Vector '{name}' empty (len={vi.v_length})")
        vectors[name] = [float(vi.v_realdata[i]) for i in range(vi.v_length)]
    return {"vectors": vectors}


def trapz_integral(t: list[float], y: list[float]) -> float:
    acc = 0.0
    for i in range(1, len(t)):
        acc += 0.5 * (y[i] + y[i - 1]) * (t[i] - t[i - 1])
    return acc


def rms_window(t: list[float], y: list[float], t_start: float) -> float:
    idx = [i for i, tv in enumerate(t) if tv >= t_start]
    if len(idx) < 2:
        return 0.0
    tw = [t[i] for i in idx]
    yw2 = [y[i] * y[i] for i in idx]
    dur = tw[-1] - tw[0]
    return math.sqrt(trapz_integral(tw, yw2) / dur) if dur > 0 else 0.0


def pp_window(t: list[float], y: list[float], t_start: float) -> float:
    vals = [y[i] for i, tv in enumerate(t) if tv >= t_start]
    return (max(vals) - min(vals)) if vals else 0.0


def main_bulk_block(n_main: int, v_init: float = 0.0) -> str:
    if n_main <= 0:
        return ""
    c_u = 470 * n_main
    r_esr = 0.027 / n_main
    l_esl = 5e-9 / n_main
    return (
        f"Rbulk bus_fused n_b1 {r_esr:.6g}\n"
        f"Lbulk n_b1 n_b2 {l_esl:.6g} IC=0\n"
        f"Cbulk n_b2 0 {c_u}u IC={v_init}\n"
    )


def run_t1(cfg: dict, lcab_uH: float) -> dict:
    n_main, n_c, n_a = cfg["n_main"], cfg["n_c"], cfg["n_a"]
    c_brc_sol = 4 * n_c * 220
    r_brc_esr = 0.020 / (4 * n_c)
    c_bra_sol = 2 * n_a * 220
    r_bra_esr = 0.020 / (2 * n_a)
    cir = f"""* T1 {cfg['id']} L={lcab_uH}uH
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vsup vin_src 0 PWL(0 0 1u 32.0)
Rcab vin_src n_cab 15m
Lcab n_cab n_xt {lcab_uH}u IC=0
Rxt n_xt n_f14 1m
Rf14 n_f14 bus_fused 1.2m

{main_bulk_block(n_main, 0.0)}
Rmlcc bus_fused n_m1 2.5m
Cmlcc n_m1 0 4.4u IC=0
Raux bus_fused n_aux 2.5m
Caux n_aux 0 4.4u IC=0

* 4x C-port branch banks (4 x [10m fuse+trace + N_c*220u solid + 20u MLCC])
RbrC bus_fused brC_cap 2.5m
CbrC_solid brC_cap brC_g {c_brc_sol}u IC=0
RbrC_esr brC_g 0 {r_brc_esr:.6g}
CbrC_mlcc brC_cap brC_mg 80u IC=0
RbrC_mesr brC_mg 0 0.5m

* 2x A-port branch banks (2 x [12m fuse+trace + N_a*220u solid + 20u MLCC])
RbrA bus_fused brA_cap 6m
CbrA_solid brA_cap brA_g {c_bra_sol}u IC=0
RbrA_esr brA_g 0 {r_bra_esr:.6g}
CbrA_mlcc brA_cap brA_mg 40u IC=0
RbrA_mesr brA_mg 0 1m

Btvs bus_fused 0 I = (v(bus_fused) > 36.7) ? ((v(bus_fused)-36.7)/0.55) : 0
Rbleed bus_fused 0 20k

.tran 200n 2.5m UIC
.end
"""
    out = run_ngspice_text(cir, ["time", "v(bus_fused)", "i(Vsup)", "v(brC_cap)"])
    t = out["vectors"]["time"]
    vb = out["vectors"]["v(bus_fused)"]
    isup = [-x for x in out["vectors"]["i(Vsup)"]]
    vc = out["vectors"]["v(brC_cap)"]
    i2t_main = trapz_integral(t, [x * x for x in isup])
    ibrc = [(vb[i] - vc[i]) / 0.0025 / 4.0 for i in range(len(t))]
    i2t_brc = trapz_integral(t, [x * x for x in ibrc])
    itvs = [max(0.0, (v - 36.7) / 0.55) for v in vb]
    etvs_mJ = trapz_integral(t, [vb[i] * itvs[i] for i in range(len(t))]) * 1e3
    return {
        "L_cable_uH": lcab_uH,
        "v_bus_peak_V": round(max(vb), 3),
        "v_c_vin_peak_V": round(max(vc), 3),
        "i_inrush_peak_A": round(max(isup), 1),
        "main_fuse_I2t_A2s": round(i2t_main, 2),
        "main_fuse_I2t_pct": round(100.0 * i2t_main / 191.0, 1),
        "c_branch_fuse_I2t_A2s": round(i2t_brc, 3),
        "tvs_peak_A": round(max(itvs), 2),
        "tvs_energy_mJ": round(etvs_mJ, 2),
        "t_ms": [x * 1e3 for x in t],
        "v_bus": vb,
        "i_sup": isup,
    }


def run_t2(cfg: dict, vout_v: float, vin_v: float) -> dict:
    # Single 140W C-port input switching ripple & capacitor RMS current stress @ 160kHz, L=8uH, 5A out
    n_main, n_c, n_a = cfg["n_main"], cfg["n_c"], cfg["n_a"]
    fsw = 160e3
    T = 1.0 / fsw
    d = min(0.95, vout_v / vin_v)
    ton = d * T
    # Triangle buck inductor current during ton around 5A average
    di = (vout_v * (1.0 - d)) / (8.0e-6 * fsw)
    i_val = 5.0 - di / 2.0
    i_pk = 5.0 + di / 2.0
    i_dc = 5.0 * d

    c_other_c = 3 * n_c * 220
    r_other_c_esr = 0.020 / (3 * n_c)
    c_a_tot = 2 * n_a * 220
    r_a_esr = 0.020 / (2 * n_a)
    c1_sol = n_c * 220
    r1_sol_esr = 0.020 / n_c

    cir = f"""* T2 {cfg['id']} Vout={vout_v}V
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear maxstep=15n
Vsup vin_src 0 {vin_v}
Rcab vin_src n_cab 15m
Lcab n_cab n_xt 0.5u IC={i_dc:.4f}
Rxtf14 n_xt bus_fused 2.2m

{main_bulk_block(n_main, vin_v)}
Rmlcc bus_fused n_m1 2.5m
Cmlcc n_m1 0 4u IC={vin_v}
Raux bus_fused n_aux 2.5m
Caux n_aux 0 4u IC={vin_v}

* Other 3 C-ports + 2 A-ports sitting on BUS_32V_FUSED
RbrC3 bus_fused brC3 3.333m
CbrC3_sol brC3 brC3_g {c_other_c}u IC={vin_v}
RbrC3_esr brC3_g 0 {r_other_c_esr:.6g}
CbrC3_ml brC3 brC3_mg 30u IC={vin_v}
RbrC3_mesr brC3_mg 0 0.67m

RbrA bus_fused brA_cap 6m
CbrA_sol brA_cap brA_g {c_a_tot}u IC={vin_v}
RbrA_esr brA_g 0 {r_a_esr:.6g}
CbrA_ml brA_cap brA_mg 20u IC={vin_v}
RbrA_mesr brA_mg 0 1m

* Port C1 feed: F801 + trace = 10mOhm + 30nH
Rf8 bus_fused n_f8 10m
Lf8 n_f8 c1_vin 30n IC={i_dc:.4f}

* C1_VIN local capacitors (DC-biased 2x 1210 = 10uF + 100nF + N_c x 220uF)
Cc1_sol c1_vin c1_sol_g {c1_sol}u IC={vin_v}
Rc1_sol c1_sol_g 0 {r1_sol_esr:.6g}
Cc1_ml c1_vin c1_ml_g 10u IC={vin_v}
Rc1_ml c1_ml_g 0 2m
Cc1_100 c1_vin c1_100_g 100n IC={vin_v}
Rc1_100 c1_100_g 0 5m

* Pulsed HS-FET current demand (smooth trapezoid via PULSE gate & ramp)
Vclk clk 0 PULSE(0 5 0 15n 15n {ton-30e-9:.9e} {T:.9e})
Vtri tri 0 PULSE({i_val:.4f} {i_pk:.4f} 0 {ton:.9e} 15n 1n {T:.9e})
Bpulse c1_vin 0 I = v(tri) * (v(clk) / 5.0)

.tran 5n 450u 250u UIC
.end
"""
    out = run_ngspice_text(cir, ["time", "v(c1_vin)", "v(c1_sol_g)", "v(c1_ml_g)", "v(bus_fused)"])
    t = out["vectors"]["time"]
    vc1 = out["vectors"]["v(c1_vin)"]
    vb = out["vectors"]["v(bus_fused)"]
    i_sol_tot = [v / r1_sol_esr for v in out["vectors"]["v(c1_sol_g)"]]
    i_ml_tot = [v / 0.002 for v in out["vectors"]["v(c1_ml_g)"]]
    i_f8 = [(vb[i] - vc1[i]) / 0.010 for i in range(len(t))]

    t0 = t[0] + 0.5 * (t[-1] - t[0])
    i_sol_rms_tot = rms_window(t, i_sol_tot, t0)
    return {
        "vout_V": vout_v,
        "duty": round(d, 3),
        "v_c1_vin_pp_mV": round(pp_window(t, vc1, t0) * 1e3, 2),
        "i_solid_bank_rms_A": round(i_sol_rms_tot, 3),
        "i_per_solid_cap_rms_A": round(i_sol_rms_tot / n_c, 3),
        "solid_cap_rating_A": 3.5,
        "i_mlcc_2x10u_rms_A": round(rms_window(t, i_ml_tot, t0), 3),
        "i_f801_rms_A": round(rms_window(t, i_f8, t0), 3),
    }


def run_t3_step_and_sync(cfg: dict) -> dict:
    n_main, n_c, n_a = cfg["n_main"], cfg["n_c"], cfg["n_a"]
    c_brc_sol = 4 * n_c * 220
    r_brc_esr = 0.020 / (4 * n_c)
    c_bra_sol = 2 * n_a * 220
    r_bra_esr = 0.020 / (2 * n_a)

    # 4A: 400W steady (13.9A) + 6th port 140W 100us ramp
    cir4a = f"""* T3-4A {cfg['id']}
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vsup vin_src 0 31.5
Rcab vin_src n_cab 15m
Lcab n_cab bus_fused 0.5u IC=13.9
{main_bulk_block(n_main, 31.29)}
Rmlcc bus_fused n_m1 2.5m
Cmlcc n_m1 0 4u IC=31.29
RbrC bus_fused brC_cap 2.5m
CbrC_sol brC_cap brC_g {c_brc_sol}u IC=31.29
RbrC_esr brC_g 0 {r_brc_esr:.6g}
RbrA bus_fused brA_cap 6m
CbrA_sol brA_cap brA_g {c_bra_sol}u IC=31.29
RbrA_esr brA_g 0 {r_bra_esr:.6g}

Iother bus_fused 0 13.9
Iport6 bus_fused 0 PWL(0 0 0.20m 0 0.30m 4.91)
.tran 500n 2.0m UIC
.end
"""
    out4a = run_ngspice_text(cir4a, ["time", "v(bus_fused)"])
    vb4a = out4a["vectors"]["v(bus_fused)"]

    # 4C: Worst-case IN-PHASE 4x 140W C-port switching @ 160kHz, D=0.5 (32V -> 16V/5A each)
    T = 1.0 / 160e3
    ton = 0.5 * T
    # 4x parallel (1.875..8.125A) = 7.5A..32.5A pulsed; avg DC = 10.0A
    cir4c = f"""* T3-4C {cfg['id']}
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear maxstep=15n
Vsup vin_src 0 31.5
Rcab vin_src n_cab 15m
Lcab n_cab n_xt 0.5u IC=10.0
Rxtf14 n_xt bus_fused 2.2m

{main_bulk_block(n_main, 31.33)}
Rmlcc bus_fused n_m1 2.5m
Cmlcc n_m1 0 4u IC=31.33
Raux bus_fused n_aux 2.5m
Caux n_aux 0 4u IC=31.33

RbrA bus_fused brA_cap 6m
CbrA_sol brA_cap brA_g {c_bra_sol}u IC=31.33
RbrA_esr brA_g 0 {r_bra_esr:.6g}
CbrA_ml brA_cap brA_mg 20u IC=31.33
RbrA_mesr brA_mg 0 1m

* Lumped 4 parallel C-port branches (4 x [10m + 30nH] -> 2.5m + 7.5nH)
Rf_all bus_fused n_fa 2.5m
Lf_all n_fa brC_cap 7.5n IC=10.0
CbrC_sol brC_cap brC_g {c_brc_sol}u IC=31.33
RbrC_esr brC_g 0 {r_brc_esr:.6g}
CbrC_ml brC_cap brC_mg 40u IC=31.33
RbrC_mesr brC_mg 0 0.5m

Vclk4 clk4 0 PULSE(0 5 0 15n 15n {ton-30e-9:.9e} {T:.9e})
Vtri4 tri4 0 PULSE(7.50 32.50 0 {ton:.9e} 15n 1n {T:.9e})
Bpulse4 brC_cap 0 I = v(tri4) * (v(clk4) / 5.0)

.tran 5n 450u 250u UIC
.end
"""
    vecs4c = ["time", "v(bus_fused)", "v(brC_cap)"] + (["v(n_b1)"] if n_main > 0 else [])
    out4c = run_ngspice_text(cir4c, vecs4c)
    t4c = out4c["vectors"]["time"]
    vb4c = out4c["vectors"]["v(bus_fused)"]
    vc4c = out4c["vectors"]["v(brC_cap)"]
    t0 = t4c[0] + 0.5 * (t4c[-1] - t4c[0])
    i_per_main_470_rms = 0.0
    if n_main > 0:
        r_esr_main = 0.027 / n_main
        nb1 = out4c["vectors"]["v(n_b1)"]
        i_main_tot = [(vb4c[i] - nb1[i]) / r_esr_main for i in range(len(t4c))]
        i_per_main_470_rms = rms_window(t4c, i_main_tot, t0) / n_main

    return {
        "step_4A_v_bus_min_V": round(min(vb4a), 3),
        "step_4A_dip_mV": round((31.5 - min(vb4a)) * 1e3, 1),
        "sync_4C_bus_ripple_mVpp": round(pp_window(t4c, vb4c, t0) * 1e3, 2),
        "sync_4C_c_vin_ripple_mVpp": round(pp_window(t4c, vc4c, t0) * 1e3, 2),
        "sync_4C_i_per_main470u_rms_A": round(i_per_main_470_rms, 3),
    }


def run_t4_short(cfg: dict) -> dict:
    n_main, n_c, n_a = cfg["n_main"], cfg["n_c"], cfg["n_a"]
    c_other = (3 * n_c + 2 * n_a) * 220
    r_other = 0.020 / (3 * n_c + 2 * n_a)
    c1_sol = n_c * 220
    r1_sol = 0.020 / n_c
    cir = f"""* T4-4B {cfg['id']}
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vsup vin_src 0 31.5
Bsup vin_src n_cab I = (v(vin_src)-v(n_cab) > 0.2) ? (40.0 + (v(vin_src)-v(n_cab)-0.2)*2.0) : ((v(vin_src)-v(n_cab))/5m)
Lcab n_cab bus_fused 0.5u IC=13.9
{main_bulk_block(n_main, 31.4)}
Cother bus_fused co_g {c_other}u IC=31.4
Rother co_g 0 {r_other:.6g}
Iother bus_fused 0 13.9

Rf801 bus_fused c1_vin 9m
Cc1 c1_vin cc1_g {c1_sol}u IC=31.4
Rc1_esr cc1_g 0 {r1_sol:.6g}
Vctl ctl 0 PULSE(0 5 100u 1u 1u 2m 5m)
S_fault c1_vin 0 ctl 0 SW_FLT
.model SW_FLT SW(Ron=10m Roff=1e6 Vt=2.5 Vh=0.2)

.tran 200n 1.2m UIC
.end
"""
    out = run_ngspice_text(cir, ["time", "v(bus_fused)", "v(c1_vin)"])
    t = out["vectors"]["time"]
    vb = out["vectors"]["v(bus_fused)"]
    vc1 = out["vectors"]["v(c1_vin)"]
    if801 = [(vb[i] - vc1[i]) / 0.009 for i in range(len(t))]
    acc = 0.0
    t_melt_ms = None
    for i in range(1, len(t)):
        if t[i] >= 100e-6:
            acc += 0.5 * (if801[i] ** 2 + if801[i - 1] ** 2) * (t[i] - t[i - 1])
            if t_melt_ms is None and acc >= 26.46:
                t_melt_ms = (t[i] - 100e-6) * 1e3
    return {
        "v_bus_min_before_melt_V": round(min(vb), 3),
        "f801_peak_A": round(max(if801), 1),
        "f801_est_melt_time_ms": round(t_melt_ms, 3) if t_melt_ms is not None else "gt_1.1ms",
    }


def run_worker(cfg_id: str) -> dict:
    cfg = next(c for c in CONFIGS if c["id"] == cfg_id)
    t1_0p5 = run_t1(cfg, 0.5)
    t1_1p5 = run_t1(cfg, 1.5)
    t2_16v = run_t2(cfg, 16.0, 32.0)
    t2_28v = run_t2(cfg, 28.0, 31.5)
    t3 = run_t3_step_and_sync(cfg)
    t4 = run_t4_short(cfg)
    return {
        "config": cfg,
        "t1_0p5uH": t1_0p5,
        "t1_1p5uH": t1_1p5,
        "t2_16v5a": t2_16v,
        "t2_28v5a": t2_28v,
        "t3_coupling": t3,
        "t4_short": t4,
    }


def draw_compare_chart(all_res: list[dict]) -> None:
    w, h = 1180, 740
    img = Image.new("RGB", (w, h), (250, 251, 253))
    draw = ImageDraw.Draw(img)
    draw.text((24, 14), "Cap Reduction SPICE Study (31.5V/32V 6-Port Module): A(3140uF) -> E(1320uF)", fill=(20, 25, 35))

    colors = [(22, 102, 210), (34, 139, 84), (210, 120, 20), (215, 58, 73), (125, 60, 165)]

    # Top panel: T1 worst-case 1.5uH bus peak voltage waveform (0..0.35ms zoom)
    x0, y0, x1, y1 = 80, 60, w - 35, 330
    draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255), outline=(180, 188, 198))
    draw.text((x0, y0 - 18), "T1 Hot-Plug BUS_32V_FUSED Overshoot (32V step, Lcab=1.5uH, SMCJ33A) [0..0.40ms]", fill=(30, 35, 45))
    y_lo, y_hi = 0.0, 42.0
    for g in range(5):
        gy = y0 + int((y1 - y0) * g / 4)
        draw.line([(x0, gy), (x1, gy)], fill=(235, 239, 244))
        draw.text((8, gy - 6), f"{y_hi - (y_hi - y_lo) * g / 4:.1f}V", fill=(85, 95, 110))
    for g in range(6):
        gx = x0 + int((x1 - x0) * g / 5)
        draw.line([(gx, y0), (gx, y1)], fill=(235, 239, 244))
        draw.text((gx - 14, y1 + 5), f"{0.40 * g / 5:.2f}ms", fill=(85, 95, 110))
    for idx, item in enumerate(all_res):
        t_ms = item["t1_1p5uH"]["t_ms"]
        vb = item["t1_1p5uH"]["v_bus"]
        pts = []
        for k, tv in enumerate(t_ms):
            if tv > 0.40:
                break
            px = x0 + (tv / 0.40) * (x1 - x0)
            py = y1 - ((vb[k] - y_lo) / (y_hi - y_lo)) * (y1 - y0)
            pts.append((px, py))
        if len(pts) >= 2:
            draw.line(pts, fill=colors[idx], width=2)
        lx = x0 + 14 + (idx % 3) * 365
        ly = y0 + 8 + (idx // 3) * 18
        draw.line([(lx, ly + 6), (lx + 18, ly + 6)], fill=colors[idx], width=3)
        draw.text((lx + 22, ly), f"{item['config']['id']} (Vpk={item['t1_1p5uH']['v_bus_peak_V']}V, Ipk={item['t1_1p5uH']['i_inrush_peak_A']}A)", fill=(25, 30, 40))

    # Bottom panel: Bar comparison of I2t % of F1401 (191 A2s) & T2 Per-Solid-Cap RMS vs 3.5A & C1_VIN ripple mVpp
    bx0, by0, bx1, by1 = 80, 390, w - 35, 690
    draw.rectangle([bx0, by0, bx1, by1], fill=(255, 255, 255), outline=(180, 188, 198))
    draw.text((bx0, by0 - 18), "Key Trade-Off Metrics Across A..E (F1401 I2t %, C1_VIN 16V/5A Ripple mVpp/10, Per-Cap RMS A*10)", fill=(30, 35, 45))
    y_max_bar = 100.0
    for g in range(5):
        gy = by0 + int((by1 - by0) * g / 4)
        draw.line([(bx0, gy), (bx1, gy)], fill=(235, 239, 244))
        draw.text((12, gy - 6), f"{y_max_bar * (1 - g / 4):.0f}", fill=(85, 95, 110))

    n = len(all_res)
    group_w = (bx1 - bx0) / n
    for idx, item in enumerate(all_res):
        cx = bx0 + (idx + 0.5) * group_w
        metrics = [
            (item["t1_0p5uH"]["main_fuse_I2t_pct"], (215, 58, 73), f"{item['t1_0p5uH']['main_fuse_I2t_pct']}%"),
            (item["t2_16v5a"]["v_c1_vin_pp_mV"] / 10.0, (22, 102, 210), f"{item['t2_16v5a']['v_c1_vin_pp_mV']:.0f}mV"),
            (item["t2_16v5a"]["i_per_solid_cap_rms_A"] * 10.0, (34, 139, 84), f"{item['t2_16v5a']['i_per_solid_cap_rms_A']:.2f}A"),
            (item["t3_coupling"]["step_4A_dip_mV"] / 10.0, (210, 120, 20), f"{item['t3_coupling']['step_4A_dip_mV']:.0f}mV"),
        ]
        bw = 34
        for mi, (val, col, txt) in enumerate(metrics):
            x_left = cx - 2 * bw - 6 + mi * (bw + 4)
            bar_h = min(by1 - by0, max(2, (val / y_max_bar) * (by1 - by0)))
            draw.rectangle([x_left, by1 - bar_h, x_left + bw, by1], fill=col)
            draw.text((x_left, by1 - bar_h - 14), txt, fill=col)
        draw.text((cx - 70, by1 + 8), item["config"]["id"], fill=(25, 30, 40))

    # Legend for bottom panel
    legs = [
        ("Red: F1401 Hot-Plug I2t (% of 191 A2s)", (215, 58, 73)),
        ("Blue: C1_VIN Ripple (mVpp / 10)", (22, 102, 210)),
        ("Green: Per-220uF RMS (A x 10 vs 35 limit)", (34, 139, 84)),
        ("Orange: 4A Load Step Dip (mV / 10)", (210, 120, 20)),
    ]
    for li, (ltxt, lcol) in enumerate(legs):
        lx = bx0 + 14 + (li % 2) * 430
        ly = by0 + 8 + (li // 2) * 16
        draw.rectangle([lx, ly + 2, lx + 12, ly + 12], fill=lcol)
        draw.text((lx + 18, ly), ltxt, fill=(25, 30, 40))

    img.save(SIM_DIR / "sim_cap_reduction_compare.png")


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        res = run_worker(sys.argv[2])
        print(json.dumps(res, ensure_ascii=False))
        return

    all_res = []
    for cfg in CONFIGS:
        p = subprocess.run([sys.executable, __file__, "--worker", cfg["id"]], capture_output=True, text=True, check=True)
        all_res.append(json.loads(p.stdout.strip().splitlines()[-1]))

    draw_compare_chart(all_res)

    # Strip large waveform arrays before writing summary JSON
    summary = []
    for item in all_res:
        s_item = json.loads(json.dumps(item))
        for k in ("t1_0p5uH", "t1_1p5uH"):
            s_item[k].pop("t_ms", None)
            s_item[k].pop("v_bus", None)
            s_item[k].pop("i_sup", None)
        summary.append(s_item)

    out_json = SIM_DIR / "cap_reduction_results.json"
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Print concise table
    print("=== CAP REDUCTION SPICE SUMMARY ===")
    for it in summary:
        c = it["config"]
        t1a = it["t1_0p5uH"]
        t1b = it["t1_1p5uH"]
        t2_16 = it["t2_16v5a"]
        t2_28 = it["t2_28v5a"]
        t3 = it["t3_coupling"]
        t4 = it["t4_short"]
        print(
            f"{c['id']:24s} | T1(0.5u): Ipk={t1a['i_inrush_peak_A']:6.1f}A I2t={t1a['main_fuse_I2t_A2s']:5.2f}({t1a['main_fuse_I2t_pct']:4.1f}%) Vpk={t1a['v_bus_peak_V']}V "
            f"| T1(1.5u): Vpk={t1b['v_bus_peak_V']}V Etvs={t1b['tvs_energy_mJ']:5.1f}mJ "
            f"| T2(16V5A): Vpp={t2_16['v_c1_vin_pp_mV']:5.1f}mV Icap={t2_16['i_per_solid_cap_rms_A']:.2f}A Iml={t2_16['i_mlcc_2x10u_rms_A']:.2f}A "
            f"| T2(28V5A): Icap={t2_28['i_per_solid_cap_rms_A']:.2f}A "
            f"| T3: dip={t3['step_4A_dip_mV']:5.1f}mV syncBus={t3['sync_4C_bus_ripple_mVpp']:5.1f}mV I470={t3['sync_4C_i_per_main470u_rms_A']:.2f}A "
            f"| T4: tm={t4['f801_est_melt_time_ms']}ms Vmin={t4['v_bus_min_before_melt_V']}V"
        )


if __name__ == "__main__":
    main()
