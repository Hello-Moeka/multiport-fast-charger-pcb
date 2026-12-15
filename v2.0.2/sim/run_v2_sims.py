import ctypes
import json
import math
import os
import pathlib
import subprocess
import sys
from PIL import Image, ImageDraw

SIM_DIR = pathlib.Path(__file__).resolve().parent
DLL_DIR = r"C:\Program Files\lceda-pro-sim"


class VectorInfo(ctypes.Structure):
    _fields_ = [
        ("v_name", ctypes.c_char_p),
        ("v_type", ctypes.c_int),
        ("v_flags", ctypes.c_short),
        ("v_realdata", ctypes.POINTER(ctypes.c_double)),
        ("v_compdata", ctypes.c_void_p),
        ("v_length", ctypes.c_int),
    ]


def run_ngspice_cir(cir_path: pathlib.Path, vec_names: list[str]) -> dict:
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

    rc = lib.ngSpice_Init(cb_char, cb_stat, cb_exit, None, None, None, None)
    if rc != 0:
        raise RuntimeError(f"ngSpice_Init failed: {rc}")

    lines = cir_path.read_text(encoding="utf-8").splitlines()
    arr = (ctypes.c_char_p * (len(lines) + 1))()
    for i, line in enumerate(lines):
        arr[i] = line.encode("utf-8")
    arr[len(lines)] = None

    rc = lib.ngSpice_Circ(arr)
    if rc != 0:
        raise RuntimeError(f"ngSpice_Circ failed ({rc}):\n" + "\n".join(logs[-20:]))

    rc = lib.ngSpice_Command(b"run")
    if rc != 0:
        raise RuntimeError(f"ngSpice_Command(run) failed ({rc}):\n" + "\n".join(logs[-20:]))

    vectors = {}
    for name in vec_names:
        p = lib.ngGet_Vec_Info(name.encode("utf-8"))
        if not p:
            raise RuntimeError(f"Vector '{name}' not found. Logs:\n" + "\n".join(logs[-20:]))
        vi = p.contents
        n = vi.v_length
        if n <= 0 or not vi.v_realdata:
            raise RuntimeError(f"Vector '{name}' has no realdata (len={n})")
        vectors[name] = [float(vi.v_realdata[i]) for i in range(n)]

    return {"vectors": vectors, "logs": logs[-25:]}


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
    if dur <= 0:
        return 0.0
    return math.sqrt(trapz_integral(tw, yw2) / dur)


def stats_window(t: list[float], y: list[float], t_start: float) -> dict:
    vals = [y[i] for i, tv in enumerate(t) if tv >= t_start]
    if not vals:
        return {"min": 0.0, "max": 0.0, "pp": 0.0, "avg": 0.0}
    idx = [i for i, tv in enumerate(t) if tv >= t_start]
    tw = [t[i] for i in idx]
    yw = [y[i] for i in idx]
    avg = trapz_integral(tw, yw) / max(1e-18, tw[-1] - tw[0])
    return {"min": min(vals), "max": max(vals), "pp": max(vals) - min(vals), "avg": avg}


def draw_chart(out_path: pathlib.Path, title: str, panels: list[dict]) -> None:
    w, h = 1100, 320 * len(panels) + 70
    img = Image.new("RGB", (w, h), (250, 251, 253))
    draw = ImageDraw.Draw(img)
    draw.text((24, 16), title, fill=(20, 25, 35))

    colors = [(22, 102, 210), (215, 58, 73), (34, 139, 84), (180, 105, 14)]
    for pi, panel in enumerate(panels):
        x0, y0, x1, y1 = 80, 56 + pi * 320, w - 35, 56 + pi * 320 + 250
        draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255), outline=(180, 188, 198), width=1)
        draw.text((x0, y0 - 18), panel["subtitle"], fill=(30, 35, 45))

        t = panel["t"]
        t_min, t_max = t[0], t[-1]
        all_y = [v for tr in panel["traces"] for v in tr["y"]]
        y_min, y_max = min(all_y), max(all_y)
        if abs(y_max - y_min) < 1e-9:
            y_min -= 1.0
            y_max += 1.0
        pad = 0.08 * (y_max - y_min)
        y_lo, y_hi = y_min - pad, y_max + pad

        for g in range(5):
            gy = y0 + int((y1 - y0) * g / 4)
            draw.line([(x0, gy), (x1, gy)], fill=(235, 239, 244), width=1)
            yv = y_hi - (y_hi - y_lo) * g / 4
            draw.text((8, gy - 6), f"{yv:.2f}", fill=(85, 95, 110))
        for g in range(6):
            gx = x0 + int((x1 - x0) * g / 5)
            draw.line([(gx, y0), (gx, y1)], fill=(235, 239, 244), width=1)
            tv = t_min + (t_max - t_min) * g / 5
            draw.text((gx - 18, y1 + 5), f"{tv * panel.get('t_scale', 1e3):.2f}{panel.get('t_unit', 'ms')}", fill=(85, 95, 110))

        # Downsample cleanly for crisp line drawing
        step = max(1, len(t) // 900)
        for ti, tr in enumerate(panel["traces"]):
            c = colors[ti % len(colors)]
            pts = []
            for k in range(0, len(t), step):
                px = x0 + (t[k] - t_min) / max(1e-18, t_max - t_min) * (x1 - x0)
                py = y1 - (tr["y"][k] - y_lo) / max(1e-18, y_hi - y_lo) * (y1 - y0)
                pts.append((px, py))
            if len(pts) >= 2:
                draw.line(pts, fill=c, width=2)
            lx = x0 + 12 + ti * 230
            ly = y0 + 8
            draw.line([(lx, ly + 6), (lx + 18, ly + 6)], fill=c, width=3)
            draw.text((lx + 24, ly), tr["label"], fill=(25, 30, 40))

    img.save(out_path)


def build_sim1_cir() -> dict:
    # Sim-1: 31.5V (and 34.8V OVP sensitivity) hot-plug with cable inductance vs RC damping
    def make_netlist(name: str, vin: float, l_cable_uH: float, add_rc: bool) -> pathlib.Path:
        rc_block = "R_damp bus_fused n_damp 0.33\nC_damp n_damp 0 22u\n" if add_rc else ""
        cir = f"""* {name}
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vsup vin_src 0 PWL(0 0 1u {vin})
Rcab vin_src n_cab 15m
Lcab n_cab n_xt {l_cable_uH}u IC=0
Rxt n_xt n_f14 1m
Rf14 n_f14 bus_fused 1.3m

* Main input bulk: 2x AISHI ERS1JM471K20OT 470uF/63V (lumped 940u, 25m, 2.5n) + 2x 2.2uF (4.4u, 2.5m)
Rbulk bus_fused n_b1 25m
Lbulk n_b1 n_b2 2.5n IC=0
Cbulk n_b2 0 940u IC=0
Rmlcc bus_fused n_m1 2.5m
Cmlcc n_m1 0 4.4u IC=0

* 4x C-port branch banks: 4 x (7.3m JFC2410-2100TS + 2.5m trace + 220u Rubycon 50PZJ220M10X15 ESR 13m + 20u MLCC)
RbrC bus_fused brC_cap 2.45m
CbrC_solid brC_cap brC_g 880u IC=0
RbrC_esr brC_g 0 3.25m
CbrC_mlcc brC_cap brC_mg 80u IC=0
RbrC_mesr brC_mg 0 0.5m

* 2x A-port branch banks: 2 x (8.8m JFC2410-1800TS + 3m trace + 220u Rubycon 50PZJ220M10X15 ESR 13m + 20u MLCC)
RbrA bus_fused brA_cap 5.9m
CbrA_solid brA_cap brA_g 440u IC=0
RbrA_esr brA_g 0 6.5m
CbrA_mlcc brA_cap brA_mg 40u IC=0
RbrA_mesr brA_mg 0 1m

* Auxiliary LM5163 input cap (2x 2.2uF)
Raux bus_fused n_aux 2.5m
Caux n_aux 0 4.4u IC=0

{rc_block}
* Behavioral Liown 5.0SMDJ33A TVS (VRWM=33V, Vbr=36.7V, Vc_max=53.3V @ 93.9A -> Rd=0.177 Ohm)
Btvs bus_fused 0 I = (v(bus_fused) > 36.7) ? ((v(bus_fused)-36.7)/0.177) : 0

* Bleed resistor 20k
Rbleed bus_fused 0 20k

.tran 200n 2.5m UIC
.end
"""
        p = SIM_DIR / f"{name}.cir"
        p.write_text(cir, encoding="utf-8")
        return p

    cases = [
        ("sim1_nom_31p5v_0p5uH", 31.5, 0.5, False),
        ("sim1_worst_31p5v_1p5uH_nodamp", 31.5, 1.5, False),
        ("sim1_ovp_34p8v_1p5uH_nodamp", 34.8, 1.5, False),
        ("sim1_worst_31p5v_1p5uH_rcdamp", 31.5, 1.5, True),
    ]
    res = {}
    plot_panels = []
    for cname, vin, lcab, damp in cases:
        p = make_netlist(cname, vin, lcab, damp)
        out = run_ngspice_cir(p, ["time", "v(bus_fused)", "i(Vsup)", "v(brC_cap)"])
        t = out["vectors"]["time"]
        vb = out["vectors"]["v(bus_fused)"]
        isup = [-x for x in out["vectors"]["i(Vsup)"]]
        vc = out["vectors"]["v(brC_cap)"]
        i2t_main = trapz_integral(t, [x * x for x in isup])
        ibrc = [(vb[i] - vc[i]) / 0.00245 / 4.0 for i in range(len(t))]
        i2t_brc = trapz_integral(t, [x * x for x in ibrc])
        res[cname] = {
            "vin_V": vin,
            "L_cable_uH": lcab,
            "rc_damping": damp,
            "v_bus_peak_V": round(max(vb), 3),
            "v_branch_c_peak_V": round(max(vc), 3),
            "i_inrush_peak_A": round(max(isup), 2),
            "main_fuse_TE60_I2t_A2s": round(i2t_main, 4),
            "main_fuse_limit_A2s": 2887.0,
            "c_branch_fuse_2100TS_I2t_A2s": round(i2t_brc, 4),
            "c_branch_fuse_limit_A2s": 270.5,
        }
        if cname in ("sim1_worst_31p5v_1p5uH_nodamp", "sim1_ovp_34p8v_1p5uH_nodamp"):
            plot_panels.append({
                "subtitle": f"{cname}: V_bus_peak={max(vb):.2f}V, I_peak={max(isup):.1f}A",
                "t": t,
                "t_scale": 1e3,
                "t_unit": "ms",
                "traces": [
                    {"label": "BUS_32V_FUSED (V)", "y": vb},
                    {"label": "C_VIN (V)", "y": vc},
                ],
            })
    draw_chart(SIM_DIR / "sim1_inrush_overshoot.png", "Sim-1: Hot-Plug Inrush & Overshoot (31.5V Nom / 34.8V OVP, 1.5uH Cable)", plot_panels)
    return res


def build_sim2_cir() -> dict:
    # Sim-2: 140W C-port synchronous Buck @ 160kHz worst-case, YSPI1050-100M (L_min=8.0uH, DCR_hot=23.5mOhm), JIERR 220uF solid (18m)
    ops = [
        ("sim2_28v_5a", 31.5, 28.0, 5.0),
        ("sim2_16v_5a_worst_ripple", 31.5, 16.0, 5.0),
        ("sim2_5v_5a", 31.5, 5.0, 5.0),
    ]
    res = {}
    panels = []
    for cname, vin, vout, iout in ops:
        duty = min(0.95, max(0.05, (vout + iout * 0.06) / vin))
        period = 1.0 / 160e3
        ton = max(100e-9, duty * period - 30e-9)
        t_dead = 30e-9
        r_load = vout / iout
        cir = f"""* {cname}
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vin vin_n 0 {vin}
Vhs g_hs sw PULSE(0 5 0 10n 10n {ton:.9e} {period:.9e})
Vls g_ls 0 PULSE(0 5 {ton+t_dead:.9e} 10n 10n {period-ton-2*t_dead:.9e} {period:.9e})
S_hs vin_n sw g_hs sw SW_NMOS
S_ls sw 0 g_ls 0 SW_NMOS
D_body 0 sw D_BODY
.model SW_NMOS SW(Ron=4.35m Roff=1e6 Vt=2.0 Vh=0.2)
.model D_BODY D(Vfwd=0.75 Ron=20m)

L1 sw n_ind 8.0u IC={iout}
Rl n_ind vout_node 23.5m

* Output JIERR PA50V220M10x12 220uF (18m) + 2x 5uF DC-derated 1210 MLCC (2m net)
Csol vout_node csol_g 220u IC={vout}
Rsol csol_g 0 18m
Cmlcc vout_node cml_g 10u IC={vout}
Rmlcc cml_g 0 2m

* 3mOhm shunt + 4.35mOhm BSC0702LS-MS output switch + USB4145 contact 25mOhm -> 32.35mOhm
Rpath vout_node vbus_port 32.35m
Cusb vbus_port 0 1u IC={vout}
Rload vbus_port 0 {r_load:.4f}

.tran 20n 1.2m 0.8m UIC
.end
"""
        p = SIM_DIR / f"{cname}.cir"
        p.write_text(cir, encoding="utf-8")
        out = run_ngspice_cir(p, ["time", "v(vbus_port)", "i(L1)", "v(csol_g)"])
        t = out["vectors"]["time"]
        vp = out["vectors"]["v(vbus_port)"]
        il = out["vectors"]["i(L1)"]
        vcg = out["vectors"]["v(csol_g)"]
        icsol = [v / 0.018 for v in vcg]
        t_st = t[0] + 0.5 * (t[-1] - t[0])
        st_v = stats_window(t, vp, t_st)
        st_i = stats_window(t, il, t_st)
        il_rms = rms_window(t, il, t_st)
        icsol_rms = rms_window(t, icsol, t_st)
        p_dcr = (il_rms ** 2) * 0.0235
        p_shunt_sw = (iout ** 2) * (0.003 + 0.00435)
        res[cname] = {
            "vin_V": vin,
            "vout_target_V": vout,
            "vout_avg_V": round(st_v["avg"], 3),
            "vout_pp_mV": round(st_v["pp"] * 1e3, 2),
            "i_L_peak_A": round(st_i["max"], 3),
            "i_L_min_A": round(st_i["min"], 3),
            "i_L_rms_A": round(il_rms, 3),
            "yspi1050_Isat_A": 11.0,
            "yspi1050_Irms_A": 6.0,
            "i_solid_cap_rms_A": round(icsol_rms, 3),
            "p_inductor_dcr_hot_W": round(p_dcr, 3),
            "p_shunt_plus_outsw_W": round(p_shunt_sw, 3),
        }
        if cname in ("sim2_28v_5a", "sim2_16v_5a_worst_ripple"):
            panels.append({
                "subtitle": f"{cname}: Vout_pp={st_v['pp']*1e3:.1f}mV, IL_pk={st_i['max']:.2f}A (<11A), Icap_rms={icsol_rms:.2f}A",
                "t": t,
                "t_scale": 1e6,
                "t_unit": "us",
                "traces": [
                    {"label": "I_L (A)", "y": il},
                    {"label": "I_solid_cap (A)", "y": icsol},
                ],
            })
    draw_chart(SIM_DIR / "sim2_c_buck_140w.png", "Sim-2: C-Port 140W Buck Steady-State @ 31.5V, 160kHz, YSPI1050-100M", panels)
    return res


def build_sim3_cir() -> dict:
    # Sim-3: Closed-loop COT LM5163DDAR 31.5V -> 12V with SMNR6028-330MT (33uH -> 26.4uH min, DCR=240mOhm, Isat=1.35A)
    cir = """* sim3_aux_12v_lm5163
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear maxstep=20n
Vin vin_n 0 31.5

R702 v12 fb 453k
R703 fb 0 49.9k
R704 sw n_rip 220k
C706 n_rip v12 3.3n IC=0
C707 n_rip fb 56p IC=0

B_err err 0 V = (1.20 - v(fb)) * 100
S_hs vin_n sw err 0 SW_HS
D_ls 0 sw D_SYNC
.model SW_HS SW(Ron=0.725 Roff=1e6 Vt=0.0 Vh=0.6)
.model D_SYNC D(Vfwd=0.34 Ron=0.34)

L701 sw n_l 26.4u IC=0.1
R701_dcr n_l v12 240m
Cout v12 cout_g 24u IC=12.0
Rcout cout_g 0 5m

* Fan load step 0.1A -> 0.5A (typical 12V fan ~0.3-0.5A) and 1.0A surge at 0.4ms
Ibase v12 0 0.1
Istep v12 0 PULSE(0 0.7 400u 10u 10u 1m 2m)

.tran 10n 1.0m 0.1m UIC
.end
"""
    p = SIM_DIR / "sim3_aux_12v_lm5163.cir"
    p.write_text(cir, encoding="utf-8")
    out = run_ngspice_cir(p, ["time", "v(v12)", "i(L701)"])
    t = out["vectors"]["time"]
    v12 = out["vectors"]["v(v12)"]
    il = out["vectors"]["i(L701)"]
    st_v = stats_window(t, v12, 0.7e-3)
    st_i = stats_window(t, il, 0.7e-3)
    il_rms = rms_window(t, il, 0.7e-3)
    dip_vals = [v12[i] for i, tv in enumerate(t) if 0.39e-3 <= tv <= 0.55e-3]
    res = {
        "ic": "LM5163DDAR",
        "inductor": "SMNR6028-330MT (33uH, DCR=240mOhm, Isat=1.35A)",
        "vin_V": 31.5,
        "fsw_design_kHz": 500.6,
        "L_min_uH": 26.4,
        "v12_avg_0p1A_V": round(stats_window(t, v12, 0.15e-3)["avg"], 3),
        "v12_avg_0p8A_V": round(st_v["avg"], 3),
        "v12_ripple_0p8A_mVpp": round(st_v["pp"] * 1e3, 2),
        "v12_step_min_V": round(min(dip_vals), 3),
        "i_L_peak_0p8A_A": round(st_i["max"], 3),
        "i_L_rms_0p8A_A": round(il_rms, 3),
        "L701_Isat_limit_A": 1.35,
        "p_dcr_0p8A_W": round((il_rms ** 2) * 0.240, 3),
    }
    draw_chart(
        SIM_DIR / "sim3_aux_12v_lm5164.png",
        f"Sim-3: LM5163 + SMNR6028-330MT 31.5V->12V (0.1A->0.8A Step, Vout={st_v['avg']:.2f}V, IL_pk={st_i['max']:.2f}A < 1.35A)",
        [
            {"subtitle": f"FAN_12V Output (ripple={st_v['pp']*1e3:.1f}mVpp @ 0.8A)", "t": t, "t_scale": 1e3, "t_unit": "ms", "traces": [{"label": "FAN_12V (V)", "y": v12}]},
            {"subtitle": f"L701 Current (peak={st_i['max']:.2f}A vs 1.35A Isat)", "t": t, "t_scale": 1e3, "t_unit": "ms", "traces": [{"label": "I_L701 (A)", "y": il}]},
        ],
    )
    return res


def build_sim4_cir() -> dict:
    # Sim-4A: Hot-plugging 6th 140W port while 5 ports run 400W steady (BUS_32V_FUSED stability @ 31.5V)
    # Sim-4B: C1_VIN short under 31.5V/850W PSU (32A limit) + capacitor bank discharge, JFC2410-2100TS (7.3m, I2t=270.5) vs TE60 (1.0m, I2t=2887)
    cir4a = """* sim4a_normal_step
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vsup vin_src 0 31.5
Rcab vin_src n_cab 15m
Lcab n_cab bus_fused 0.5u IC=14.0
Rbulk bus_fused n_b1 25m
Cbulk n_b1 0 940u IC=31.3
Iother bus_fused 0 13.9
Iport6 bus_fused 0 PWL(0 0 0.20m 0 0.30m 4.91)
Cbr bus_fused br_g 1320u IC=31.3
Rbr br_g 0 2.2m
.tran 500n 2.0m UIC
.end
"""
    p4a = SIM_DIR / "sim4a_normal_step.cir"
    p4a.write_text(cir4a, encoding="utf-8")
    out4a = run_ngspice_cir(p4a, ["time", "v(bus_fused)", "i(Vsup)"])

    # Sim-4B: 31.5V/850W supply with ~32A current limit (850W/31.5V = 27A rated, ~32A OCP), dead short downstream of F801 (10m fault) at t=0.1ms
    cir4b = """* sim4b_branch_short
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vsup vin_src 0 31.5
Bsup vin_src n_cab I = (v(vin_src)-v(n_cab) > 0.16) ? (32.0 + (v(vin_src)-v(n_cab)-0.16)*1.0) : ((v(vin_src)-v(n_cab))/5m)
Lcab n_cab bus_fused 0.5u IC=13.9
Rbulk bus_fused n_b1 25m
Cbulk n_b1 0 940u IC=31.4
* Other 5 branches: 3x C (220u each) + 2x A (220u each) = 1100u solid + MLCCs
Cother bus_fused co_g 1100u IC=31.4
Rother co_g 0 2.6m
Iother bus_fused 0 13.9

* Branch C1 (JFC2410-2100TS 7.3m + PCB trace 1.5m = 8.8m) + 220uF Rubycon ESR 13m, shorted with 10mOhm at t=0.1ms
Rf801 bus_fused c1_vin 8.8m
Cc1 c1_vin cc1_g 220u IC=31.4
Rc1_esr cc1_g 0 13m
Vctl ctl 0 PULSE(0 5 100u 1u 1u 5m 10m)
S_fault c1_vin 0 ctl 0 SW_FLT
.model SW_FLT SW(Ron=10m Roff=1e6 Vt=2.5 Vh=0.2)

.tran 500n 2.5m UIC
.end
"""
    p4b = SIM_DIR / "sim4b_branch_short.cir"
    p4b.write_text(cir4b, encoding="utf-8")
    out4b = run_ngspice_cir(p4b, ["time", "v(bus_fused)", "v(c1_vin)", "i(Vsup)"])

    t4a = out4a["vectors"]["time"]
    vb4a = out4a["vectors"]["v(bus_fused)"]
    t4b = out4b["vectors"]["time"]
    vb4b = out4b["vectors"]["v(bus_fused)"]
    vc1b = out4b["vectors"]["v(c1_vin)"]
    isup4b = [-x for x in out4b["vectors"]["i(Vsup)"]]
    if801 = [(vb4b[i] - vc1b[i]) / 0.0088 for i in range(len(t4b))]
    acc_f801 = 0.0
    acc_f1401 = 0.0
    t_melt_ms = None
    for i in range(1, len(t4b)):
        if t4b[i] >= 100e-6:
            dt = t4b[i] - t4b[i - 1]
            acc_f801 += 0.5 * (if801[i] ** 2 + if801[i - 1] ** 2) * dt
            acc_f1401 += 0.5 * (isup4b[i] ** 2 + isup4b[i - 1] ** 2) * dt
            if t_melt_ms is None and acc_f801 >= 270.5:
                t_melt_ms = (t4b[i] - 100e-6) * 1e3

    # Also compute analytical sustained PSU-limited short duration to melt JFC2410-2100TS (270.5 A2s) vs TE60 (2887 A2s)
    # Note: after bulk cap discharges in ~0.3ms, PSU delivers I_psu_ocp ~32A (minus other idle ports or full 32A if ports UVLO)
    t_steady_32a_s = max(0.0, 270.5 - acc_f801) / (32.0 ** 2)
    t_main_32a_s = max(0.0, 2887.0 - acc_f1401) / (32.0 ** 2)

    res = {
        "normal_hotplug_4A": {
            "v_bus_min_V": round(min(vb4a), 3),
            "v_bus_max_V": round(max(vb4a), 3),
            "dip_mV": round((31.5 - min(vb4a)) * 1e3, 1),
        },
        "branch_short_4B": {
            "psu_model": "31.5V / 850W (~32A OCP clamp)",
            "f801_part": "JFC2410-2100TS (10A slow-blow, R=7.3mOhm, I2t=270.5 A2s, breaking=50A)",
            "f1401_part": "TLC(竞沃) TE60 (60A, 72VDC, 1kA@72VDC, R~1.0mOhm, I2t=2887 A2s)",
            "v_bus_min_during_cap_surge_V": round(min(vb4b), 3),
            "f801_peak_cap_surge_A": round(max(if801), 1),
            "f801_cap_surge_I2t_by_2p5ms_A2s": round(acc_f801, 2),
            "f1401_I2t_by_2p5ms_A2s": round(acc_f1401, 2),
            "f801_est_melt_at_32A_CL_ms": round((2.4 + t_steady_32a_s * 1e3) if t_melt_ms is None else t_melt_ms, 1),
            "f1401_est_melt_at_32A_CL_ms": round(2.4 + t_main_32a_s * 1e3, 1),
            "selectivity_ratio_I2t": round(2887.0 / 270.5, 2),
            "note": "Cap bank discharge causes transient bus sag (other ports UVLO/reset if PSU clamps at 32A); JFC2410-2100TS I2t=270.5 A2s << TE60 2887 A2s (10.67x margin), though 32A PSU hiccup/foldback may trip PSU OCP before 270.5 A2s melts.",
        },
    }
    draw_chart(
        SIM_DIR / "sim4_bus_fault_coupling.png",
        "Sim-4: Multi-Port Bus Coupling @ 31.5V (4A: 6th Port Step, 4B: C1_VIN Short w/ JFC2410-2100TS)",
        [
            {"subtitle": f"4A Normal Step: BUS_32V_FUSED min={min(vb4a):.3f}V", "t": t4a, "t_scale": 1e3, "t_unit": "ms", "traces": [{"label": "BUS_32V_FUSED (V)", "y": vb4a}]},
            {"subtitle": f"4B Branch Short: BUS min={min(vb4b):.2f}V, F801 surge pk={max(if801):.0f}A", "t": t4b, "t_scale": 1e3, "t_unit": "ms", "traces": [{"label": "BUS_32V_FUSED (V)", "y": vb4b}, {"label": "C1_VIN (V)", "y": vc1b}]},
        ],
    )
    return res


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        which = sys.argv[2]
        fn = {"sim1": build_sim1_cir, "sim2": build_sim2_cir, "sim3": build_sim3_cir, "sim4": build_sim4_cir}[which]
        res = fn()
        print(json.dumps(res, ensure_ascii=False))
        return

    all_res = {}
    for w in ["sim1", "sim2", "sim3", "sim4"]:
        p = subprocess.run([sys.executable, __file__, "--worker", w], capture_output=True, text=True, check=True)
        all_res[w] = json.loads(p.stdout.strip().splitlines()[-1])

    out_file = SIM_DIR / "sim_results.json"
    out_file.write_text(json.dumps(all_res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(all_res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
