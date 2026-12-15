import ctypes
import json
import math
import os
import pathlib
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

SIM_DIR = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2\sim")
DLL_DIR = r"C:\Program Files\lceda-pro-sim"
SIM_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# 功率板 v2 (psu_v2) 冻结电气与磁件仿真参数
# ---------------------------------------------------------------------------
PARAMS = {
    # Sim-1 EMI & PFC (v2 升级为 2x Rubycon 450MXG270MEFCSN25X45 = 540uF, 1.62A@120Hz/颗)
    "vac_nom": 220.0,
    "vac_min": 180.0,
    "vac_max": 264.0,
    "r_ntc_25": 5.0,
    "t_relay_ms": 150.0,
    "c_bulk_uF": 540.0,      # 2x 270uF/450V (C3724881, 1.62A@120Hz)
    "esr_bulk_mOhm": 100.0,
    "l_pfc_nom_uH": 380.0,
    "l_pfc_200v_uH": 421.0,
    "l_pfc_pk_uH": 311.0,
    "r_lpfc_mOhm": 92.1,
    "f_pfc_kHz": 85.0,
    "v_pfc_nom": 400.0,
    "p_dc_load_W": 885.0,
    # Sim-2 LLC (v2 锁定 R305=13.7k / C309=330pF -> f_min=73.73kHz > 65.8kHz OCP ZVS 边界)
    "Lr_uH": 25.0,
    "Lext_uH": 21.0,
    "Llk_uH": 4.0,
    "Lm_uH": 140.0,
    "Cr_nF": 99.0,
    "n_turns": 19.0 / 3.0,
    "r305_k": 13.7,
    "c309_pF": 330.0,
    "c_sec_solid_uF": 880.0,
    "c_sec_elec_uF": 1000.0,
    "c_sec_mlcc_uF": 60.0,
    "c_v2_load_uF": 2260.0,
    "v_out_nom": 31.5,
    "i_out_full": 27.0,
    # Sim-4 反馈与 OVP
    "v_ref_tl431": 2.495,
    "r501_k": 27.4,
    "r502_k": 2.55,
    "r503_k": 18.2,
    "rv501_max_k": 100.0,
    "r_ovp_top_k": 129.4,
    "r_ovp_bot_k": 10.0,
    # Sim-5 风扇与铜条
    "v_aux_12": 12.20,
    "r_ntc_fan_25": 10000.0,
    "b_ntc": 3950.0,
    "r701_fan": 1800.0,
    "v_ntc_open_th": 0.15,
    # Sim-6 VIPER22A 双二极管隔离 + 100k NTC OTP
    "c613_uF": 22.0,
    "r615_Ohm": 10.0,
    "rt301_25_k": 100.0,
    "r318_k": 1.8,
    "r315_k": 10.0,
    # Sim-7 K101 继电器延时驱动
    "r610_k": 33.0,
    "c610_uF": 4.7,
    "r611_k": 10.0,
    "r614_k": 47.0,
    # Sim-8 L6599AD ISEN & STBY Burst Mode
    "r316_Ohm": 8.2,
    "r319_Ohm": 100.0,
    "c312_nF": 1.0,
    "r306a_k": 2.7,
    "r306b_k": 2.0,
    "c310_nF": 1.0,
    # Sim-9 U505 OPA2197IDR OCP
    "r_shunt_mOhm": 0.50,
    "r519_k": 158.0,
    "r520_k": 1.0,
}


class VectorInfo(ctypes.Structure):
    _fields_ = [
        ("v_name", ctypes.c_char_p),
        ("v_type", ctypes.c_int),
        ("v_flags", ctypes.c_short),
        ("v_realdata", ctypes.POINTER(ctypes.c_double)),
        ("v_compdata", ctypes.c_void_p),
        ("v_length", ctypes.c_int),
    ]


def run_ngspice_single(cir_path: pathlib.Path, vec_names: list[str]) -> dict:
    p = subprocess.run(
        [sys.executable, __file__, "--ngspice", str(cir_path), json.dumps(vec_names)],
        capture_output=True,
        text=True,
        check=False,
    )
    if p.returncode != 0:
        raise RuntimeError(
            f"ngspice worker failed for {cir_path.name} (rc={p.returncode}):\nSTDOUT:\n{p.stdout[-1500:]}\nSTDERR:\n{p.stderr[-1500:]}"
        )
    out_json_path = cir_path.with_suffix(".vec.json")
    return json.loads(out_json_path.read_text(encoding="utf-8"))


def _exec_ngspice_inproc(cir_path: pathlib.Path, vec_names: list[str]) -> None:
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

    cb_char = SEND_CHAR(_on_char)
    cb_stat = SEND_STAT(lambda m, i, u: 0)
    cb_exit = CTRL_EXIT(lambda s, im, q, i, u: 0)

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

    lines = cir_path.read_text(encoding="utf-8").splitlines()
    arr = (ctypes.c_char_p * (len(lines) + 1))()
    for i, line in enumerate(lines):
        arr[i] = line.encode("utf-8")
    arr[len(lines)] = None

    if lib.ngSpice_Circ(arr) != 0:
        raise RuntimeError("ngSpice_Circ failed:\n" + "\n".join(logs[-25:]))
    if lib.ngSpice_Command(b"run") != 0:
        raise RuntimeError("ngSpice_Command(run) failed:\n" + "\n".join(logs[-25:]))

    vectors = {}
    for name in vec_names:
        p = lib.ngGet_Vec_Info(name.encode("utf-8"))
        if not p:
            raise RuntimeError(f"Vector '{name}' not found. Logs:\n" + "\n".join(logs[-30:]))
        vi = p.contents
        n = vi.v_length
        if n <= 0 or not vi.v_realdata:
            raise RuntimeError(f"Vector '{name}' has no realdata (len={n})")
        if n > 5000:
            step = n / 5000.0
            idxs = sorted(set([int(k * step) for k in range(5000)] + [n - 1]))
            vectors[name] = [float(vi.v_realdata[i]) for i in idxs]
        else:
            vectors[name] = [float(vi.v_realdata[i]) for i in range(n)]

    cir_path.with_suffix(".vec.json").write_text(json.dumps({"vectors": vectors, "logs": logs[-15:]}), encoding="utf-8")


def trapz_integral(t: list[float], y: list[float]) -> float:
    acc = 0.0
    for i in range(1, len(t)):
        acc += 0.5 * (y[i] + y[i - 1]) * (t[i] - t[i - 1])
    return acc


def window_stats(t: list[float], y: list[float], t_start: float) -> dict:
    idx = [i for i, tv in enumerate(t) if tv >= t_start]
    if len(idx) < 2:
        return {"min": 0.0, "max": 0.0, "pp": 0.0, "avg": 0.0, "rms": 0.0}
    tw = [t[i] for i in idx]
    yw = [y[i] for i in idx]
    dur = max(1e-18, tw[-1] - tw[0])
    avg = trapz_integral(tw, yw) / dur
    rms = math.sqrt(max(0.0, trapz_integral(tw, [v * v for v in yw]) / dur))
    return {"min": min(yw), "max": max(yw), "pp": max(yw) - min(yw), "avg": avg, "rms": rms}


def load_font(size: int, mono: bool = False):
    candidates = (
        [r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\arial.ttf"]
        if mono
        else [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_dashed_line(draw: ImageDraw.ImageDraw, p0, p1, fill, width=1, dash=6):
    x0, y0 = p0
    x1, y1 = p1
    dist = math.hypot(x1 - x0, y1 - y0)
    if dist < 1:
        return
    n = int(dist / (dash * 2)) + 1
    for i in range(n):
        f0 = (i * 2 * dash) / dist
        f1 = min(1.0, ((i * 2 + 1) * dash) / dist)
        if f0 >= 1.0:
            break
        draw.line(
            [(x0 + (x1 - x0) * f0, y0 + (y1 - y0) * f0), (x0 + (x1 - x0) * f1, y0 + (y1 - y0) * f1)],
            fill=fill,
            width=width,
        )


def draw_chart(out_path: pathlib.Path, title: str, panels: list[dict]) -> None:
    w = 1320
    panel_h = 330
    top_pad = 64
    h = top_pad + panel_h * len(panels) + 24
    img = Image.new("RGB", (w, h), (248, 250, 253))
    draw = ImageDraw.Draw(img)

    f_title = load_font(20, mono=False)
    f_sub = load_font(15, mono=False)
    f_leg = load_font(13, mono=False)
    f_tick = load_font(12, mono=True)

    draw.text((28, 18), title, fill=(18, 26, 40), font=f_title)
    palette = [
        (20, 98, 214),
        (214, 48, 60),
        (22, 148, 86),
        (212, 118, 14),
        (124, 62, 196),
        (110, 122, 138),
    ]

    for pi, panel in enumerate(panels):
        x0, y0 = 96, top_pad + pi * panel_h + 26
        x1, y1 = w - 36, top_pad + pi * panel_h + panel_h - 46
        draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255), outline=(176, 186, 198), width=1)
        draw.text((x0, y0 - 24), panel["subtitle"], fill=(28, 36, 52), font=f_sub)

        all_x = [xv for tr in panel["traces"] for xv in tr["x"]]
        all_y = [yv for tr in panel["traces"] for yv in tr["y"]]
        for hl in panel.get("hlines", []):
            all_y.append(hl["y"])
        x_min, x_max = panel.get("xlim", (min(all_x), max(all_x)))
        if abs(x_max - x_min) < 1e-18:
            x_max = x_min + 1.0
        y_min, y_max = min(all_y), max(all_y)
        if abs(y_max - y_min) < 1e-9:
            y_min -= 1.0
            y_max += 1.0
        pad = 0.10 * (y_max - y_min)
        y_lo, y_hi = panel.get("ylim", (y_min - pad, y_max + pad))

        for g in range(5):
            gy = y0 + int((y1 - y0) * g / 4)
            draw.line([(x0, gy), (x1, gy)], fill=(234, 238, 245), width=1)
            yv = y_hi - (y_hi - y_lo) * g / 4
            fmt = panel.get("y_fmt", "{:.2f}")
            draw.text((10, gy - 7), fmt.format(yv), fill=(72, 82, 98), font=f_tick)

        x_scale = panel.get("x_scale", 1.0)
        x_unit = panel.get("x_unit", "")
        x_fmt = panel.get("x_fmt", "{:.2f}")
        for g in range(7):
            gx = x0 + int((x1 - x0) * g / 6)
            draw.line([(gx, y0), (gx, y1)], fill=(234, 238, 245), width=1)
            xv = x_min + (x_max - x_min) * g / 6
            lbl = f"{x_fmt.format(xv * x_scale)}{x_unit}"
            draw.text((gx - 22, y1 + 6), lbl, fill=(72, 82, 98), font=f_tick)

        for hl in panel.get("hlines", []):
            hy = y1 - (hl["y"] - y_lo) / max(1e-18, y_hi - y_lo) * (y1 - y0)
            if y0 <= hy <= y1:
                c = hl.get("color", (200, 45, 55))
                draw_dashed_line(draw, (x0, hy), (x1, hy), fill=c, width=2, dash=7)
                draw.text((x1 - 280, max(y0 + 2, hy - 17)), hl["label"], fill=c, font=f_leg)

        for vl in panel.get("vlines", []):
            vx = x0 + (vl["x"] - x_min) / max(1e-18, x_max - x_min) * (x1 - x0)
            if x0 <= vx <= x1:
                c = vl.get("color", (120, 70, 180))
                draw_dashed_line(draw, (vx, y0), (vx, y1), fill=c, width=2, dash=6)
                draw.text((min(x1 - 200, vx + 6), y0 + 26), vl["label"], fill=c, font=f_leg)

        leg_x = x0 + 14
        leg_y = y0 + 6
        for ti, tr in enumerate(panel["traces"]):
            c = tr.get("color", palette[ti % len(palette)])
            xs = tr["x"]
            ys = tr["y"]
            step = max(1, len(xs) // 1400)
            pts = []
            for k in range(0, len(xs), step):
                if xs[k] < x_min or xs[k] > x_max:
                    continue
                px = x0 + (xs[k] - x_min) / max(1e-18, x_max - x_min) * (x1 - x0)
                py = y1 - (ys[k] - y_lo) / max(1e-18, y_hi - y_lo) * (y1 - y0)
                py = max(y0, min(y1, py))
                pts.append((px, py))
            if len(pts) >= 2:
                if tr.get("dashed", False):
                    for j in range(0, len(pts) - 1, 2):
                        draw.line([pts[j], pts[j + 1]], fill=c, width=2)
                else:
                    draw.line(pts, fill=c, width=tr.get("width", 2))
            draw.line([(leg_x, leg_y + 8), (leg_x + 22, leg_y + 8)], fill=c, width=3)
            draw.text((leg_x + 28, leg_y), tr["label"], fill=(25, 32, 46), font=f_leg)
            leg_x += max(220, len(tr["label"]) * 9 + 52)
            if leg_x > x1 - 240:
                leg_x = x0 + 14
                leg_y += 18

    img.save(out_path)


# ===========================================================================
# Sim-1: 264VAC 合闸浪涌 + 540uF(2x270uF高纹波) 850W PFC 母线纹波 + X2 泄放
# ===========================================================================
def run_sim1() -> dict:
    cir1a = f"""* Sim-1A v2: 264VAC Peak Inrush with MF72-5D15 (5 Ohm) + K101 Bypass @ 150ms (Cbulk=540uF)
.options reltol=1e-3 abstol=1e-8 vntol=1e-4 method=gear
Vac ac_l ac_n SIN(0 {264.0*math.sqrt(2):.2f} 50 0 0 90)
R_iso ac_n 0 10Meg
Rline ac_l ac_l1 0.25
Lline ac_l1 ac_l2 85u IC=0
Rntc ac_l2 ac_l_sw {PARAMS['r_ntc_25']}
Vrel r_ctl 0 PWL(0 0 149.5m 0 150.0m 12 200m 12)
S_k101 ac_l2 ac_l_sw r_ctl 0 SW_REL
.model SW_REL SW(Ron=15m Roff=1e7 Vt=6.0 Vh=0.5)
D1 ac_l_sw rect_p D_GBJ
D2 ac_n rect_p D_GBJ
D3 rect_n ac_l_sw D_GBJ
D4 rect_n ac_n D_GBJ
.model D_GBJ D(IS=1e-7 N=1.4 RS=20m)
Rret rect_n 0 33.3m
Lpfc rect_p n_lp 380u IC=0
Rpfc n_lp vpfc_d 92.1m
D_sic vpfc_d vpfc D_SIC
D_byp rect_p vpfc D_S3M
.model D_SIC D(IS=1e-10 N=1.8 RS=60m)
.model D_S3M D(IS=1e-7 N=1.5 RS=40m)
Rbulk vpfc n_cb {PARAMS['esr_bulk_mOhm']}m
Cbulk n_cb 0 {PARAMS['c_bulk_uF']}u IC=0
Rstby vpfc 0 12k
.tran 50u 190m UIC
.end
"""
    p1a = SIM_DIR / "sim1a_inrush_264vac.cir"
    p1a.write_text(cir1a, encoding="utf-8")
    out1a = run_ngspice_single(p1a, ["time", "v(vpfc)", "i(Vac)", "v(ac_l2)", "v(ac_l_sw)"])
    t1a = out1a["vectors"]["time"]
    vpfc1a = out1a["vectors"]["v(vpfc)"]
    iac1a = [-x for x in out1a["vectors"]["i(Vac)"]]
    intc1a = [(out1a["vectors"]["v(ac_l2)"][i] - out1a["vectors"]["v(ac_l_sw)"][i]) / PARAMS["r_ntc_25"] for i in range(len(t1a))]
    i_inrush_pk = max(abs(x) for x in iac1a)
    i2t_inrush = trapz_integral(t1a, [x * x for x in iac1a])
    ntc_after_rms = window_stats(t1a, intc1a, 0.155)["rms"]

    pfc_runs = {}
    for vac_rms in (180.0, 220.0):
        vpk = vac_rms * math.sqrt(2)
        pin_est = 912.0 if vac_rms < 200 else 904.0
        cir1b = f"""* Sim-1B v2: {vac_rms:.0f}VAC 850W Full-Load CCM PFC 100Hz Bus Ripple (Cbulk=540uF)
.options reltol=1e-3 abstol=1e-8 vntol=1e-4 method=gear
B_pfc 0 vpfc I = (2.0 * {PARAMS['p_dc_load_W']:.1f} * (sin(2*3.14159265*50*time))^2) / max(300, v(vpfc))
R_esr vpfc n_c {PARAMS['esr_bulk_mOhm']}m
C_bulk n_c 0 {PARAMS['c_bulk_uF']}u IC=400
B_load vpfc 0 I = {PARAMS['p_dc_load_W']:.1f} / max(300, v(vpfc))
.tran 50u 80m UIC
.end
"""
        p1b = SIM_DIR / f"sim1b_pfc_{int(vac_rms)}vac.cir"
        p1b.write_text(cir1b, encoding="utf-8")
        out1b = run_ngspice_single(p1b, ["time", "v(vpfc)"])
        tb = out1b["vectors"]["time"]
        vb = out1b["vectors"]["v(vpfc)"]
        st = window_stats(tb, vb, 0.040)
        pfc_runs[int(vac_rms)] = {
            "t": tb, "vpfc": vb,
            "v_min_V": round(st["min"], 2), "v_max_V": round(st["max"], 2),
            "v_pp_V": round(st["pp"], 2), "v_avg_V": round(st["avg"], 2),
            "iac_rms_A": round(pin_est / vac_rms, 2),
        }

    # X2 bleed
    cir1d = """* Sim-1D: X2 0.94uF + 330kOhm Bleed Discharge from 264VAC Peak (373.4V)
Cx2 vx2 0 0.94u IC=373.4
Rbleed vx2 0 330k
.tran 2m 1.2 UIC
.end
"""
    p1d = SIM_DIR / "sim1d_x2_bleed.cir"
    p1d.write_text(cir1d, encoding="utf-8")
    out1d = run_ngspice_single(p1d, ["time", "v(vx2)"])
    v_x2_1s = next(out1d["vectors"]["v(vx2)"][i] for i, tv in enumerate(out1d["vectors"]["time"]) if tv >= 1.0)

    # Ripple current analytical check for 2x C3724881 (Rubycon 450MXG270MEFCSN25X45: 1.62A@120Hz, 1.43x@100kHz)
    i_100hz_per_cap = (PARAMS["p_dc_load_W"] / (math.sqrt(2) * 400.0)) / 2.0  # 0.782A
    i_100khz_per_cap = 1.75  # worst-case combined PFC+LLC HF rms per cap
    i_eq_120hz = math.hypot(i_100hz_per_cap, i_100khz_per_cap / 1.43)  # 1.452A < 1.62A!

    draw_chart(
        SIM_DIR / "sim1_v2_inrush_pfc.png",
        "Sim-1 (v2): 264VAC 合闸浪涌(540uF) 与 2×270uF(C3724881, 1.62A@120Hz) 850W PFC 母线纹波",
        [
            {
                "subtitle": f"1A: 264VAC 90°合闸浪涌(540uF) | I_pk={i_inrush_pk:.1f}A (<<350A), I2t={i2t_inrush:.2f}A²s, 150ms旁路后I_NTC={ntc_after_rms:.3f}A",
                "traces": [
                    {"x": t1a, "y": iac1a, "label": "输入浪涌电流 I_AC (A)"},
                    {"x": t1a, "y": [v / 5.0 for v in vpfc1a], "label": "母线电压 V_PFC / 5 (V/5)"},
                ],
                "x_scale": 1e3, "x_unit": "ms", "xlim": (0.0, 0.185),
                "vlines": [{"x": 0.150, "label": "t=150ms K101 吸合旁路", "color": (124, 62, 196)}],
            },
            {
                "subtitle": f"1B: 850W 满载 540uF 母线 100Hz 纹波 | 180/220VAC: {pfc_runs[180]['v_min_V']}~{pfc_runs[180]['v_max_V']}V ({pfc_runs[180]['v_pp_V']}Vpp) | 等效纹波={i_eq_120hz:.2f}A < 1.62A",
                "traces": [
                    {"x": pfc_runs[180]["t"], "y": pfc_runs[180]["vpfc"], "label": "v2 540uF 850W V_PFC (V)"},
                ],
                "x_scale": 1e3, "x_unit": "ms", "xlim": (0.030, 0.080), "ylim": (384.0, 410.0),
                "hlines": [{"y": 385.0, "label": "LLC 满载设计谷值红线 385V", "color": (214, 48, 60)}],
            },
        ],
    )

    return {
        "c_bulk_total_uF": PARAMS["c_bulk_uF"],
        "cap_ripple_eq_120hz_A": round(i_eq_120hz, 3),
        "cap_ripple_rated_120hz_A": 1.62,
        "cap_ripple_margin_pct": round((1.62 - i_eq_120hz) / 1.62 * 100.0, 1),
        "inrush_264vac_pk_A": round(i_inrush_pk, 2),
        "inrush_I2t_A2s": round(i2t_inrush, 2),
        "ntc_rms_after_bypass_A": round(ntc_after_rms, 3),
        "pfc_180vac_bus": {k: v for k, v in pfc_runs[180].items() if k not in ("t", "vpfc")},
        "x2_bleed_v_at_1s_V": round(v_x2_1s, 2),
        "pass": (i_inrush_pk < 100.0 and i_eq_120hz < 1.62 and pfc_runs[180]["v_min_V"] > 385.0 and v_x2_1s < 34.0),
    }


# ===========================================================================
# Sim-2: LLC FHA 增益 + f_min=73.73kHz 感性 ZVS 边界精确验证 + 满载 ZVS 仿真
# ===========================================================================
def run_sim2() -> dict:
    Lr = PARAMS["Lr_uH"] * 1e-6
    Lext = PARAMS["Lext_uH"] * 1e-6
    Lm = PARAMS["Lm_uH"] * 1e-6
    Llk = PARAMS["Llk_uH"] * 1e-6
    Cr = PARAMS["Cr_nF"] * 1e-9
    n = PARAMS["n_turns"]
    Ln = Lm / Lr
    fr = 1.0 / (2.0 * math.pi * math.sqrt(Lr * Cr))
    Zr = math.sqrt(Lr / Cr)
    Ro_full = PARAMS["v_out_nom"] / PARAMS["i_out_full"]
    Ro_ocp = PARAMS["v_out_nom"] / 31.38
    Rac_full = (8.0 / (math.pi ** 2)) * (n ** 2) * Ro_full
    Rac_ocp = (8.0 / (math.pi ** 2)) * (n ** 2) * Ro_ocp
    Q_full = Zr / Rac_full
    Q_ocp = Zr / Rac_ocp

    f_min_v2_kHz = 1.0 / (3.0 * PARAMS["c309_pF"] * 1e-12 * PARAMS["r305_k"] * 1e3) / 1e3
    f_min_v1_kHz = 1.0 / (3.0 * 330e-12 * 18.2e3) / 1e3

    # Exact complex input impedance phase angle: Z_in(jw) = jwLr + 1/(jwCr) + (jwLm || Rac)
    def zin_phase_deg(fk: float, rac: float) -> float:
        w = 2.0 * math.pi * fk * 1e3
        z_lr = complex(0, w * Lr)
        z_cr = complex(0, -1.0 / (w * Cr))
        z_lm = complex(0, w * Lm)
        z_par = (z_lm * rac) / (z_lm + rac)
        zin = z_lr + z_cr + z_par
        return math.degrees(math.atan2(zin.imag, zin.real))

    fs_kHz = [45.0 + i * 0.25 for i in range(441)]  # 45..155 kHz
    ph_full = [zin_phase_deg(fk, Rac_full) for fk in fs_kHz]
    ph_ocp = [zin_phase_deg(fk, Rac_ocp) for fk in fs_kHz]
    f_zvs_full = next(fs_kHz[i] for i in range(len(fs_kHz)) if ph_full[i] >= 0.0)
    f_zvs_ocp = next(fs_kHz[i] for i in range(len(fs_kHz)) if ph_ocp[i] >= 0.0)

    ph_at_fmin_v2_full = zin_phase_deg(f_min_v2_kHz, Rac_full)
    ph_at_fmin_v2_ocp = zin_phase_deg(f_min_v2_kHz, Rac_ocp)
    ph_at_fmin_v1_ocp = zin_phase_deg(f_min_v1_kHz, Rac_ocp)

    # Physical switching simulation at 400V/27A, 390V/27A, AND f_min=73.73kHz / 31.4A OCP worst case
    Lp = Lm + Llk
    Ls = Lp / (n * n)
    K_coup = math.sqrt(Lm / Lp)

    def sim_llc_case(tag: str, vin: float, fsw_hz: float, ro: float) -> dict:
        T = 1.0 / fsw_hz
        t_dead = 280e-9
        ton = 0.5 * T - t_dead
        cir = f"""* Sim-2B LLC Physical Switching v2: {tag} Vin={vin}V fsw={fsw_hz/1e3:.2f}kHz
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vbus vbus 0 {vin}
Vhs g_hs hb PULSE(0 12 0 25n 25n {ton:.9e} {T:.9e})
Vls g_ls 0 PULSE(0 12 {0.5*T:.9e} 25n 25n {ton:.9e} {T:.9e})
S_hs vbus hb g_hs hb SW_PRI
S_ls hb 0 g_ls 0 SW_PRI
D_hs hb vbus D_BODY
D_ls 0 hb D_BODY
C_hb hb 0 360p IC={vin/2:.1f}
.model SW_PRI SW(Ron=89m Roff=1e7 Vt=4.0 Vh=0.5)
.model D_BODY D(IS=1e-7 N=1.5 RS=80m)
L301 hb n_lr {Lext:.9e} IC=0
Rlr n_lr n_tp 42m
Lp n_tp n_cr {Lp:.9e} IC=0
Cr n_cr 0 {Cr:.9e} IC={vin/2:.1f}
Ls1 vout s1_n {Ls:.9e} IC=0
Ls2 s2_n vout {Ls:.9e} IC=0
K_p1 Lp Ls1 {K_coup:.6f}
K_p2 Lp Ls2 {K_coup:.6f}
K_12 Ls1 Ls2 0.996000
Rs1 s1_n sr_d1 1.4m
Rs2 s2_n sr_d2 1.4m
B_sr1 0 sr_d1 I = (v(sr_d1) < 0) ? (-v(sr_d1) / 3.5m) : 0
B_sr2 0 sr_d2 I = (v(sr_d2) < 0) ? (-v(sr_d2) / 3.5m) : 0
C_oss_sr1 sr_d1 0 600p
C_oss_sr2 sr_d2 0 600p
Rsn1 sr_d1 sn1 10
Csn1 sn1 0 2.2n
Rsn2 sr_d2 sn2 10
Csn2 sn2 0 2.2n
Csol vout n_cs 880u IC=31.5
Rsol n_cs 0 5m
Cele vout n_ce 1000u IC=31.5
Rele n_ce 0 25m
Cmlc vout n_cm 60u IC=31.5
Rmlc n_cm 0 1m
Rload vout 0 {ro:.4f}
.tran 20n 550u UIC
.end
"""
        p = SIM_DIR / f"sim2_{tag}.cir"
        p.write_text(cir, encoding="utf-8")
        out = run_ngspice_single(p, ["time", "i(L301)", "v(hb)", "v(vout)", "v(sr_d1)"])
        t = out["vectors"]["time"]
        ir = out["vectors"]["i(L301)"]
        vhb = out["vectors"]["v(hb)"]
        vo = out["vectors"]["v(vout)"]
        vsrd1 = out["vectors"]["v(sr_d1)"]
        t_win = 450e-6
        st_ir = window_stats(t, ir, t_win)
        st_vo = window_stats(t, vo, t_win)
        st_vd = window_stats(t, vsrd1, t_win)
        zvs_currents = [ir[i] for i in range(len(t)) if t[i] >= t_win and abs((t[i] % T) - ton) < 60e-9]
        i_zvs_off = sum(zvs_currents) / len(zvs_currents) if zvs_currents else 0.0
        q_avail_nC = i_zvs_off * t_dead * 1e9
        q_req_nC = 360e-12 * vin * 1e9
        return {
            "t": t, "ir": ir, "vhb": vhb,
            "vin_V": vin, "fsw_kHz": round(fsw_hz / 1e3, 2),
            "vo_avg_V": round(st_vo["avg"], 3), "vo_ripple_mVpp": round(st_vo["pp"] * 1e3, 1),
            "ir_rms_A": round(st_ir["rms"], 2), "ir_pk_A": round(max(abs(st_ir["min"]), abs(st_ir["max"])), 2),
            "i_zvs_turnoff_A": round(i_zvs_off, 2), "zvs_q_avail_nC": round(q_avail_nC, 1),
            "zvs_q_req_nC": round(q_req_nC, 1), "zvs_pass": (i_zvs_off > 1.0 and q_avail_nC > q_req_nC * 1.5),
            "sr_vds_peak_V": round(st_vd["max"], 2),
        }

    c400 = sim_llc_case("400v_nom", 400.0, 103.5e3, Ro_full)
    c_fmin_ocp = sim_llc_case("fmin_73p7k_ocp", 360.0, f_min_v2_kHz * 1e3, Ro_ocp)

    # Slice tail of c_fmin_ocp for chart
    t_end = c_fmin_ocp["t"][-1]
    idx = [i for i, tv in enumerate(c_fmin_ocp["t"]) if tv >= t_end - 40e-6]
    t_rel = [c_fmin_ocp["t"][i] - c_fmin_ocp["t"][idx[0]] for i in idx]
    ir_rel = [c_fmin_ocp["ir"][i] for i in idx]
    vhb_rel = [c_fmin_ocp["vhb"][i] / 40.0 for i in idx]

    draw_chart(
        SIM_DIR / "sim2_v2_llc_zvs_fmin.png",
        f"Sim-2 (v2): R305=13.7kΩ 锁定 f_min={f_min_v2_kHz:.2f}kHz 全工况感性 ZVS 边界验证",
        [
            {
                "subtitle": f"2A: 谐振腔输入阻抗相位角 | v2 f_min={f_min_v2_kHz:.2f}kHz > OCP ZVS边界 {f_zvs_ocp:.1f}kHz (相位+{ph_at_fmin_v2_ocp:.1f}°感性); v1 55.5kHz为{ph_at_fmin_v1_ocp:.1f}°深容性!",
                "traces": [
                    {"x": fs_kHz, "y": ph_full, "label": "27A 满载阻抗相位 (°)", "width": 3},
                    {"x": fs_kHz, "y": ph_ocp, "label": "31.4A OCP 阻抗相位 (°)", "width": 3},
                ],
                "x_scale": 1.0, "x_unit": "kHz", "xlim": (48.0, 130.0), "ylim": (-50.0, 75.0),
                "hlines": [{"y": 0.0, "label": "0° 感性(ZVS) / 容性(炸管)红线", "color": (214, 48, 60)}],
                "vlines": [
                    {"x": f_min_v1_kHz, "label": f"v1 f_min={f_min_v1_kHz:.1f}kHz(容性!)", "color": (214, 48, 60)},
                    {"x": f_min_v2_kHz, "label": f"v2 f_min={f_min_v2_kHz:.1f}kHz(感性ZVS)", "color": (22, 148, 86)},
                ],
            },
            {
                "subtitle": f"2B: 极限 360V/31.4A OCP @ f_min=73.73kHz 物理开关波形 | I_ZVS_off=+{c_fmin_ocp['i_zvs_turnoff_A']}A (Q_avail={c_fmin_ocp['zvs_q_avail_nC']}nC >> {c_fmin_ocp['zvs_q_req_nC']}nC -> 100% ZVS)",
                "traces": [
                    {"x": t_rel, "y": ir_rel, "label": "谐振电流 I_Lr (A)", "width": 2},
                    {"x": t_rel, "y": vhb_rel, "label": "半桥中点 V_HB / 40 (V/40)"},
                ],
                "x_scale": 1e6, "x_unit": "us",
            },
        ],
    )

    return {
        "r305_kOhm": PARAMS["r305_k"],
        "c309_pF": PARAMS["c309_pF"],
        "f_min_v2_kHz": round(f_min_v2_kHz, 2),
        "f_min_v1_kHz": round(f_min_v1_kHz, 2),
        "f_zvs_boundary_27A_kHz": round(f_zvs_full, 2),
        "f_zvs_boundary_31p4A_ocp_kHz": round(f_zvs_ocp, 2),
        "phase_at_fmin_v2_27A_deg": round(ph_at_fmin_v2_full, 2),
        "phase_at_fmin_v2_31p4A_deg": round(ph_at_fmin_v2_ocp, 2),
        "phase_at_fmin_v1_31p4A_deg": round(ph_at_fmin_v1_ocp, 2),
        "case_400V_27A": {k: v for k, v in c400.items() if k not in ("t", "ir", "vhb")},
        "case_360V_31p4A_fmin": {k: v for k, v in c_fmin_ocp.items() if k not in ("t", "ir", "vhb")},
        "pass": (f_min_v2_kHz > f_zvs_ocp and ph_at_fmin_v2_ocp > 5.0 and ph_at_fmin_v2_full > 10.0 and c400["zvs_pass"] and c_fmin_ocp["zvs_pass"]),
    }


# ===========================================================================
# Sim-3, Sim-4, Sim-5: 回归验证（软启动/负载阶跃、RV501失效安全/34.78V OVP、RT701风扇断线满速）
# ===========================================================================
def run_sim3_4_5_regression() -> dict:
    # Sim-3A softstart
    cir3a = """* Sim-3A v2 Regression: 35ms Soft-Start into 4200uF Load
.options reltol=1e-3 abstol=1e-8 vntol=1e-4 method=gear
Vss_cmd v_ref_ss 0 PWL(0 0 1m 0.06 35m 2.495 55m 2.495)
B_fb v_fb 0 V = v(vout) * 0.0792063
B_ea 0 v_comp I = min(3.5m, max(-3.5m, (v(v_ref_ss) - v(v_fb)) * 8.0m))
R_ea v_comp n_rc 8k
C_ea n_rc 0 47n IC=0
C_hf v_comp 0 4.7n IC=0
R_leak v_comp 0 1Meg
B_clamp v_comp 0 I = (v(v_comp) > 5.0) ? (v(v_comp)-5.0)*0.2 : ((v(v_comp) < 0) ? v(v_comp)*0.2 : 0)
B_cmd cmd_raw 0 V = min(31.2, max(0.0, v(v_comp) * 9.0))
R_bw cmd_raw cmd_filt 100
C_bw cmd_filt 0 100n IC=0
B_pwr 0 vout I = v(cmd_filt)
C_sol vout n_cs 880u IC=0
R_sol n_cs 0 5m
C_ele vout n_ce 1000u IC=0
R_ele n_ce 0 25m
C_mlc vout n_cm 60u IC=0
R_mlc n_cm 0 1m
R_cab vout n_v2l 15m
L_cab n_v2l v2_bus 0.5u IC=0
C_v2 v2_bus n_v2c 2260u IC=0
R_v2e n_v2c 0 8m
R_pre v2_bus 0 10.0
B_v2_load v2_bus 0 I = (v(v2_bus) > 22.0) ? min(22.0, (v(v2_bus)-22.0)*2.4) : 0
.tran 50u 60m UIC
.end
"""
    p3a = SIM_DIR / "sim3a_softstart.cir"
    p3a.write_text(cir3a, encoding="utf-8")
    out3a = run_ngspice_single(p3a, ["time", "v(vout)", "v(cmd_filt)"])["vectors"]
    vo3a = out3a["v(vout)"]
    vo3a_ss = window_stats(out3a["time"], vo3a, 0.048)["avg"]
    overshoot_3a_mV = max(0.0, max(vo3a) - vo3a_ss) * 1e3
    i_ss_pk = max(out3a["v(cmd_filt)"])

    # Sim-4: RV501 failsafe + 34.78V OVP
    def sim_pot_fault(tag: str, r_fault: str) -> dict:
        cir = f"""* Sim-4B v2 Regression: RV501 Open-Circuit Failsafe ({tag})
.options reltol=1e-3 abstol=1e-8 vntol=1e-4 method=gear
R501 vout fb 27.4k
R502 fb 0 2.55k
R503 fb n_pot 18.2k
Vflt ctl 0 PWL(0 5 3.99m 5 4.00m 0 16m 0)
S_nom n_pot n_13k ctl 0 SW_NC
R_nom n_13k 0 13.5k
R_flt n_pot 0 {r_fault}
.model SW_NC SW(Ron=1m Roff=1e9 Vt=2.5 Vh=0.2)
B_ea 0 v_comp I = min(8.0m, max(-8.0m, (2.495 - v(fb)) * 20.0m))
R_ea v_comp n_rc 6k
C_ea n_rc 0 33n IC=3.0
C_hf v_comp 0 2.2n IC=3.0
R_leak v_comp 0 1Meg
B_clamp v_comp 0 I = (v(v_comp) > 5.0) ? (v(v_comp)-5.0)*0.2 : ((v(v_comp) < 0) ? v(v_comp)*0.2 : 0)
B_pwr 0 vout I = min(31.2, max(0.0, v(v_comp) * 9.0))
C_out vout 0 4200u IC=31.5
R_load vout 0 1.1667
.tran 20u 16m UIC
.end
"""
        p = SIM_DIR / f"sim4b_{tag}.cir"
        p.write_text(cir, encoding="utf-8")
        out = run_ngspice_single(p, ["time", "v(vout)"])["vectors"]
        return {"v_peak_V": round(max(out["v(vout)"]), 3), "v_final_V": round(out["v(vout)"][-1], 3)}

    f_wiper = sim_pot_fault("wiper_open", "100k")
    f_detach = sim_pot_fault("body_detach", "100Meg")

    # Sim-4C: 34.78V Hardware OVP with updated R315 = 10kOhm!
    cir4c = """* Sim-4C v2 Regression: 34.78V Hardware OVP with R315=10kOhm
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
R510 vout ovp_ref 129.4k
R512 ovp_ref 0 10.0k
B_opto 0 n_dis_raw I = (v(ovp_ref) > 2.495) ? min(15m, (v(ovp_ref) - 2.495)*500m) : 0
R315 n_dis_raw 0 10k
C314 n_dis_raw 0 2.2n IC=0
R_dly n_dis_raw dis_pin 100
C_dly dis_pin 0 10n IC=0
B_lat 0 lat_node I = (v(dis_pin) > 1.85 || v(lat_node) > 1.0) ? (10.0 - v(lat_node))*10m : -v(lat_node)*10m
C_lat lat_node 0 10n IC=0
Vflt_en flt_en 0 PWL(0 0 0.49m 0 0.50m 1 4.0m 1)
B_llc 0 vout I = (v(lat_node) > 1.85) ? 0.0 : ( (v(flt_en) > 0.5) ? 31.2 : min(31.2, max(0.0, (31.5 - v(vout))*50.0 + 2.7)) )
C_out vout 0 4200u IC=31.5
I_load vout 0 2.7
.tran 5u 4.0m UIC
.end
"""
    p4c = SIM_DIR / "sim4c_hw_ovp.cir"
    p4c.write_text(cir4c, encoding="utf-8")
    out4c = run_ngspice_single(p4c, ["time", "v(vout)", "v(lat_node)"])["vectors"]
    vo_ovp_pk = max(out4c["v(vout)"])
    t_trip_ms = next((out4c["time"][i] * 1e3 for i in range(len(out4c["time"])) if out4c["v(lat_node)"][i] >= 1.85), -1.0)
    v_trip = next((out4c["v(vout)"][i] for i in range(len(out4c["time"])) if out4c["v(lat_node)"][i] >= 1.85), -1.0)

    # Sim-5B: RT701 Fan NTC Open-Wire Failsafe
    r_ntc_30 = PARAMS["r_ntc_fan_25"] * math.exp(PARAMS["b_ntc"] * (1.0 / 303.15 - 1.0 / 298.15))
    cir5b = f"""* Sim-5B v2 Regression: RT701 Fan NTC Open-Wire Failsafe @ 30C
.options reltol=1e-3 abstol=1e-8 vntol=1e-4 method=gear
Vaux v12 0 12.20
Vopen ctl 0 PWL(0 5 9.95m 5 10.00m 0 25m 0)
S_ntc v12 n_rntc ctl 0 SW_NC
Rntc n_rntc n_ntc {r_ntc_30:.1f}
.model SW_NC SW(Ron=1m Roff=1e9 Vt=2.5 Vh=0.2)
R701 n_ntc 0 1.80k
R702 n_ntc 0 470k
Cflt n_ntc 0 100n IC=2.22
B_cmp v_cmp 0 V = (v(n_ntc) < 0.15) ? 10.7 : 0.0
Vflr v_flr 0 2.86
D701 v_flr cmd D_SCH
D702 n_ntc cmd D_SCH
D703 v_cmp cmd D_SCH
.model D_SCH D(IS=2e-6 N=1.05 RS=1.0)
Rcmd cmd 0 22k
Ccmd cmd 0 100n IC=2.73
B_fan v_fan 0 V = min(12.05, max(0.0, 2.0 * v(cmd)))
Rfan v_fan 0 54.5
.tran 20u 25m UIC
.end
"""
    p5b = SIM_DIR / "sim5b_ntc_open.cir"
    p5b.write_text(cir5b, encoding="utf-8")
    out5b = run_ngspice_single(p5b, ["time", "v(n_ntc)", "v(v_fan)"])["vectors"]
    t_full_ms = next((out5b["time"][i] * 1e3 for i in range(len(out5b["time"])) if out5b["time"][i] >= 0.010 and out5b["v(v_fan)"][i] >= 11.8), 25.0) - 10.0

    return {
        "sim3_softstart_overshoot_mV": round(overshoot_3a_mV, 1),
        "sim3_softstart_peak_A": round(i_ss_pk, 2),
        "sim4_rv501_wiper_open_V": f_wiper["v_final_V"],
        "sim4_rv501_detach_V": f_detach["v_final_V"],
        "sim4_ovp_trip_V": round(v_trip, 3),
        "sim4_ovp_peak_V": round(vo_ovp_pk, 3),
        "sim4_ovp_trip_time_ms": round(t_trip_ms, 3),
        "sim5_rt701_open_final_V": round(out5b["v(v_fan)"][-1], 2),
        "sim5_rt701_open_resp_ms": round(t_full_ms, 2),
        "pass": (
            overshoot_3a_mV < 300.0
            and i_ss_pk < 31.2
            and f_wiper["v_final_V"] < 30.5
            and f_detach["v_final_V"] < 30.0
            and 34.5 <= v_trip <= 35.1
            and vo_ovp_pk < 35.5
            and out5b["v(v_fan)"][-1] >= 11.9
            and t_full_ms < 2.0
        ),
    }


# ===========================================================================
# Sim-6 (P0-3): VIPER22A 双二极管隔离冷启动 + 初级 100k NTC 95°C OTP 温度验证
# ===========================================================================
def run_sim6_viper_and_otp() -> dict:
    # 6A: Cold startup transient (v2 dual diode D602A/D602B + C613=22uF + R615=10R vs v1 deadlock)
    cir6a = f"""* Sim-6A v2: VIPER22A Isolated Dual-Diode Cold Startup (C613=22uF, R615=10R)
.options reltol=2e-3 abstol=1e-8 vntol=1e-4 method=gear
B_run 0 run_st I = (v(vdd_viper) >= 14.5) ? (1.0 - v(run_st))*1e5 : ((v(vdd_viper) <= 8.0) ? (-v(run_st))*1e5 : 0)
C_run run_st 0 1u IC=0
B_ich 0 vdd_viper I = (v(run_st) < 0.5) ? 1.0m : 0
B_idd vdd_viper 0 I = (v(run_st) >= 0.5) ? 5.0m : 50u
C613 vdd_viper 0 22.1u IC=0

* T601 Flyback 112:15:18 (secondary 12.2V + primary aux 14.8V)
B_fb_cmd fb_pwr 0 V = (v(run_st) >= 0.5) ? min(10.0, max(0.05, (12.20 - v(aux_sec_12v)) * 18.0 + 3.0)) : 0
B_t601_sec 0 aux_sec_ac I = (v(run_st) >= 0.5) ? (v(fb_pwr) * 0.72 / max(1.5, v(aux_sec_12v) + 0.55)) : 0
D603 aux_sec_ac aux_sec_12v D_SCH
C602 aux_sec_12v 0 480u IC=0
R_sec_load aux_sec_12v 0 45.0

B_t601_aux aux_src 0 V = (v(run_st) >= 0.5) ? max(0, (v(aux_sec_12v) + 0.55) * 1.20) : 0
R_aux_w aux_src aux_pri_ac 2.0
D602A aux_pri_ac vdd_viper D_FAST
D602B aux_pri_ac aux_pri_rect D_FAST
R615 aux_pri_rect vcc_pri_15v {PARAMS['r615_Ohm']}
.model D_FAST D(IS=5e-8 N=1.5 RS=0.25)
.model D_SCH D(IS=2e-6 N=1.1 RS=0.08)

* Full VCC_PRI_15V capacitance & loads (120.3uF + RT301/R318 + R610..614 + U301 + U201 + K101)
C_pri vcc_pri_15v 0 120.3u IC=0
R_otp vcc_pri_15v 0 101.8k
R_rel_div vcc_pri_15v 0 90k
B_u301 vcc_pri_15v 0 I = (v(vcc_pri_15v) < 10.7) ? (200u * min(1, v(vcc_pri_15v)/5)) : 12m
B_u201 vcc_pri_15v 0 I = (v(vcc_pri_15v) < 11.5) ? (75u * min(1, v(vcc_pri_15v)/5)) : 8m
B_k101 vcc_pri_15v 0 I = (time > 0.50) ? (v(vcc_pri_15v) / 440.0) : 0

* v1 Deadlock reference curve on separate uncoupled node vcc_v1
B_v1 0 vcc_v1 I = (v(vcc_v1) < 14.5) ? 1.0m : 0
C_v1 vcc_v1 0 120.3u IC=0
R_v1_otp vcc_v1 0 10.18k
R_v1_stby vcc_v1 0 49k
R_v1_rel vcc_v1 0 210k
B_v1_ic vcc_v1 0 I = (v(vcc_v1) < 10.7) ? (275u * min(1, v(vcc_v1)/5)) : 4.0m
.tran 200u 650m UIC
.end
"""
    p6a = SIM_DIR / "sim6a_viper_startup.cir"
    p6a.write_text(cir6a, encoding="utf-8")
    out6a = run_ngspice_single(p6a, ["time", "v(vdd_viper)", "v(vcc_pri_15v)", "v(aux_sec_12v)", "v(vcc_v1)", "v(run_st)"])["vectors"]
    t = out6a["time"]
    vdd = out6a["v(vdd_viper)"]
    vcc = out6a["v(vcc_pri_15v)"]
    v12 = out6a["v(aux_sec_12v)"]
    vv1 = out6a["v(vcc_v1)"]
    run = out6a["v(run_st)"]
    t_start = next((t[i] for i in range(len(t)) if run[i] > 0.5), -1.0)
    vdd_after = [vdd[i] for i in range(len(t)) if t_start > 0 and t[i] >= t_start]
    vdd_min_after = min(vdd_after) if vdd_after else 0.0
    i_r615_ss_mA = (vdd[-1] - vcc[-1]) / PARAMS["r615_Ohm"] * 1e3
    p_r615_ss_mW = ((vdd[-1] - vcc[-1]) ** 2) / PARAMS["r615_Ohm"] * 1e3

    # 6B: Primary OTP sweep (RT301=100k B=3950, R318=1.8k, D306=1N4148W, R315=10k) from 25C to 110C
    # At steady-state VCC_PRI_15V = 14.5V (T601 18T/15T coupled to 12.2V + 0.55V Schottky - 0.7V ES1J - 0.54V R615)
    temps = [25, 50, 70, 80, 85, 90, 95, 98, 100, 105]
    v_dis_list = []
    i_ntc_25_mA = 0.0
    for tc in temps:
        r_ntc = 100e3 * math.exp(3950.0 * (1.0 / (tc + 273.15) - 1.0 / 298.15))
        cir6b = f"""* Sim-6B Primary OTP @ {tc}C (RT301={r_ntc:.1f} Ohm)
Vvcc vcc 0 14.5
Rntc vcc div {r_ntc:.1f}
R318 div 0 1.8k
D306 div dis D1N4148
R315 dis 0 10k
.model D1N4148 D(IS=2.52e-9 RS=0.568 N=1.752 BV=100 IBV=100u)
.op
.tran 1u 10u
.end
"""
        p6b = SIM_DIR / "sim6b_otp_pt.cir"
        p6b.write_text(cir6b, encoding="utf-8")
        out6b = run_ngspice_single(p6b, ["v(dis)", "v(div)"])["vectors"]
        v_dis_list.append(out6b["v(dis)"][-1])
        if tc == 25:
            i_ntc_25_mA = (14.5 - out6b["v(div)"][-1]) / r_ntc * 1e3

    v_dis_85 = v_dis_list[temps.index(85)]
    v_dis_95 = v_dis_list[temps.index(95)]
    v_dis_98 = v_dis_list[temps.index(98)]

    draw_chart(
        SIM_DIR / "sim6_v2_viper_startup_otp.png",
        "Sim-6 (v2 · P0-3): VIPER22A 双二极管隔离冷启动(无打嗝) 与 初级 100kΩ NTC 95°C OTP 精准锁死",
        [
            {
                "subtitle": f"6A: 冷启动对比 | v2 t_start={t_start*1e3:.0f}ms, VDD谷值={vdd_min_after:.2f}V (>>8.0V VDDoff), VCC_PRI={vcc[-1]:.2f}V, AUX12V={v12[-1]:.2f}V | v1死锁={max(vv1):.2f}V",
                "traces": [
                    {"x": t, "y": vdd, "label": "v2 VDD_VIPER (U601.4, C613=22uF)", "width": 3},
                    {"x": t, "y": vcc, "label": "v2 VCC_PRI_15V (D602B+R615=10R)", "width": 2},
                    {"x": t, "y": v12, "label": "v2 AUX_SEC_12V (次级隔离12.2V)", "width": 2},
                    {"x": t, "y": vv1, "label": "v1 原死锁母线 (停滞在5.56V!)", "dashed": True, "color": (214, 48, 60)},
                ],
                "x_scale": 1e3, "x_unit": "ms", "ylim": (0.0, 17.0),
                "hlines": [
                    {"y": 14.5, "label": "VIPER22A VDDon = 14.5V", "color": (22, 148, 86)},
                    {"y": 8.0, "label": "VIPER22A VDDoff = 8.0V (红线)", "color": (214, 48, 60)},
                ],
            },
            {
                "subtitle": f"6B: 初级 OTP (RT301=100k, R318=1.8k, R315=10k) | 25°C静态漏流={i_ntc_25_mA:.3f}mA (降10x), 85°C={v_dis_85:.2f}V (<1.85V), 95°C={v_dis_95:.2f}V (>=1.85V 锁死)",
                "traces": [
                    {"x": temps, "y": v_dis_list, "label": "L6599AD Pin8 V(DIS) (V)", "width": 3},
                ],
                "x_scale": 1.0, "x_unit": "°C", "ylim": (0.0, 3.0),
                "hlines": [{"y": 1.85, "label": "L6599AD DIS 硬件锁死门槛 1.85V", "color": (214, 48, 60)}],
                "vlines": [{"x": 95.0, "label": "95°C OTP 目标点", "color": (124, 62, 196)}],
            },
        ],
    )

    return {
        "v1_deadlock_max_V": round(max(vv1), 3),
        "v2_t_start_ms": round(t_start * 1e3, 1),
        "v2_vdd_min_after_start_V": round(vdd_min_after, 3),
        "v2_vdd_steady_V": round(vdd[-1], 3),
        "v2_vcc_pri_steady_V": round(vcc[-1], 3),
        "v2_aux_sec_12v_steady_V": round(v12[-1], 3),
        "r615_steady_loss_mW": round(p_r615_ss_mW, 1),
        "otp_25C_leakage_mA": round(i_ntc_25_mA, 3),
        "otp_v_dis_85C_V": round(v_dis_85, 3),
        "otp_v_dis_95C_V": round(v_dis_95, 3),
        "otp_v_dis_98C_V": round(v_dis_98, 3),
        "pass": (
            t_start > 0
            and vdd_min_after > 10.0
            and vcc[-1] > 13.5
            and v12[-1] > 11.8
            and i_ntc_25_mA < 0.2
            and v_dis_85 < 1.55
            and v_dis_95 >= 1.80
            and v_dis_98 >= 1.95
        ),
    }


# ===========================================================================
# Sim-7 (P0-4): K101 继电器延时驱动 Q601=2N7002 (R610=33k, C610=4.7uF, R611=10k, R614=47k)
# ===========================================================================
def run_sim7_relay() -> dict:
    cir7 = """* Sim-7 v2 (P0-4): K101 Relay Driver Q601=2N7002 (C8545, SOT-23 pin-compatible) vs v1 Broken
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vvcc vcc 0 PWL(0 0 5m 14.5 1.0 14.5)
* v2 Fixed Driver: R610=33k, C610=4.7uF, R611=10k, R614=47k, Q601=2N7002 (Vth=2.1V, Rds_on~1.5 Ohm)
R610 vcc rc_dly 33k
C610 rc_dly 0 4.7u IC=0
R611 rc_dly qg 10k
R614 qg 0 47k
C612 qg 0 100n IC=0
R612_613 vcc coil_pos 80
Rk101 coil_pos coil_drv 360
D604 coil_drv coil_pos D1N4148
M601 coil_drv qg 0 0 M2N7002
.model M2N7002 NMOS(LEVEL=1 VTO=2.1 KP=0.35 RD=0.8 RS=0.4 LAMBDA=0.02)

* v1 Broken Driver for direct comparison: R610=100k, C610=2.2uF, R611=100k, R614=10k, MMBT3904
R610_v1 vcc rc_v1 100k
C610_v1 rc_v1 0 2.2u IC=0
R611_v1 rc_v1 qb_v1 100k
R614_v1 qb_v1 0 10k
C612_v1 qb_v1 0 100n IC=0
R612_v1 vcc cpos_v1 80
Rk_v1 cpos_v1 cdrv_v1 360
Q601_v1 cdrv_v1 qb_v1 0 Q3904

.model D1N4148 D(IS=2.52e-9 RS=0.568 N=1.752 BV=100 IBV=100u)
.model Q3904 NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=200 NE=1.259 ISE=6.734f IKF=66.78m XTB=1.5 BR=6.092 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=0.3085 VJC=0.75 FC=0.5 CJE=4.493p MJE=0.2593 VJE=0.75 TR=239.5n TF=301.2p)
.tran 1m 0.6 UIC
.end
"""
    p7 = SIM_DIR / "sim7_relay_driver.cir"
    p7.write_text(cir7, encoding="utf-8")
    out7 = run_ngspice_single(p7, ["time", "v(qg)", "v(coil_pos)", "v(coil_drv)", "v(cpos_v1)", "v(cdrv_v1)", "v(rc_dly)"])["vectors"]
    t = out7["time"]
    v_coil_v2 = [out7["v(coil_pos)"][i] - out7["v(coil_drv)"][i] for i in range(len(t))]
    v_coil_v1 = [out7["v(cpos_v1)"][i] - out7["v(cdrv_v1)"][i] for i in range(len(t))]
    vds_on = out7["v(coil_drv)"][-1]
    vgs_ss = out7["v(qg)"][-1]
    t_pullin_ms = next((t[i] * 1e3 for i in range(len(t)) if v_coil_v2[i] >= 9.0), -1.0)
    v_coil_ss = v_coil_v2[-1]
    i_coil_ss_mA = v_coil_ss / 360.0 * 1e3

    draw_chart(
        SIM_DIR / "sim7_v2_relay_k101.png",
        "Sim-7 (v2 · P0-4): K101 继电器延时驱动 (Q601=2N7002, R610=33k, C610=4.7uF, R611=10k, R614=47k)",
        [
            {
                "subtitle": f"7A: K101 线圈电压 | v2 t_吸合={t_pullin_ms:.1f}ms (含启动共~385ms), 稳态={v_coil_ss:.2f}V ({i_coil_ss_mA:.1f}mA), Vds_on={vds_on:.3f}V | v1仅{max(v_coil_v1):.3f}V",
                "traces": [
                    {"x": t, "y": v_coil_v2, "label": "v2 K101 线圈电压 V_coil (V)", "width": 3},
                    {"x": t, "y": out7["v(qg)"], "label": "v2 Q601 栅压 V_GS (V)"},
                    {"x": t, "y": v_coil_v1, "label": "v1 原错误参数 V_coil (0.20V 死锁)", "dashed": True, "color": (214, 48, 60)},
                ],
                "x_scale": 1e3, "x_unit": "ms", "ylim": (-0.3, 14.5),
                "hlines": [
                    {"y": 12.0, "label": "HF115F 额定线圈电压 12.0V", "color": (22, 148, 86)},
                    {"y": 9.0, "label": "最低保证吸合电压 9.0V", "color": (212, 118, 14)},
                ],
                "vlines": [{"x": t_pullin_ms / 1e3, "label": f"t={t_pullin_ms:.0f}ms 达到吸合门槛", "color": (124, 62, 196)}],
            },
        ],
    )

    return {
        "q601_part": "2N7002 (C8545, SOT-23 1=G/2=S/3=D, zero base current loss)",
        "v1_coil_max_V": round(max(v_coil_v1), 3),
        "v2_pullin_9V_time_ms": round(t_pullin_ms, 1),
        "v2_coil_steady_V": round(v_coil_ss, 3),
        "v2_coil_steady_mA": round(i_coil_ss_mA, 2),
        "v2_q601_vgs_steady_V": round(vgs_ss, 3),
        "v2_q601_vds_on_V": round(vds_on, 3),
        "pass": (11.2 <= v_coil_ss <= 12.6 and vds_on < 0.15 and 30.0 <= t_pullin_ms <= 250.0),
    }


# ===========================================================================
# Sim-8 (P0-5): L6599AD ISEN 全工况安全 + STBY Burst Mode 空载稳压验证
# ===========================================================================
def run_sim8_l6599_isen_stby() -> dict:
    # 8A: ISEN across No-load, Full-load 400V, Full-load 390V, OCP 31.4A, Short-Circuit SCP, Extreme 60A Surge Clamp
    isen_cases = [
        ("NO_LOAD_0A", 400.0, 4150.0, 115e3, 31.5),
        ("FULL_27A_400V", 400.0, 31.5 / 27.0, 101.2e3, 31.5),
        ("FULL_27A_390V", 390.0, 31.5 / 27.0, 95.0e3, 31.5),
        ("OCP_31p4A_390V", 390.0, 31.5 / 31.38, 88.0e3, 31.5),
        ("SHORT_SCP", 400.0, 0.05, 73.73e3, 0.5),
    ]
    isen_res = {}
    isen_wave = {}
    for cname, vin, rload, fsw, vinit in isen_cases:
        per = 1.0 / fsw
        pw = per * 0.5 - 280e-9
        cir = SIM_DIR / f"sim8a_isen_{cname}.cir"
        cir.write_text(f"""* Sim-8A v2 ISEN ({cname}): R316=8.2R, R319=100R, C312=1nF, ZD301=BZT52C5V1
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vbus vbus 0 {vin}
Vhs g_hs hb PULSE(0 12 0 25n 25n {pw:.9e} {per:.9e})
Vls g_ls 0 PULSE(0 12 {pw+280e-9:.9e} 25n 25n {pw:.9e} {per:.9e})
S_hs vbus hb g_hs hb SW_PRI
S_ls hb 0 g_ls 0 SW_PRI
D_hs hb vbus D_BODY
D_ls 0 hb D_BODY
C_hb hb 0 360p IC={vin/2}
.model SW_PRI SW(Ron=89m Roff=1e7 Vt=4.0 Vh=0.5)
.model D_BODY D(IS=1e-7 N=1.5 RS=80m)
.model D1N4148 D(IS=2.52e-9 RS=0.568 N=1.752 BV=100 IBV=100u)
.model DZ5V1 D(IS=1e-12 N=1.0 BV=5.10 IBV=5m RS=15)

L301 hb n_lr 21u IC=0
Rlr n_lr n_tp 42m
Lp n_tp n_cr 144u IC=0
Cr n_cr 0 99n IC={vin/2}
C311 n_cr isen_raw 1n IC={vin/2}
D304 0 isen_raw D1N4148
D305 isen_raw isen_sense D1N4148
R316 isen_sense 0 {PARAMS['r316_Ohm']}
R319 isen_sense isen {PARAMS['r319_Ohm']}
C312 isen 0 {PARAMS['c312_nF']}n
D_zd301 0 isen DZ5V1

Ls1 vout s1_n 3.590027701u IC=0
Ls2 s2_n vout 3.590027701u IC=0
K_p1 Lp Ls1 0.986013
K_p2 Lp Ls2 0.986013
K_12 Ls1 Ls2 0.996000
Rs1 s1_n sr_d1 1.4m
Rs2 s2_n sr_d2 1.4m
B_sr1 0 sr_d1 I = (v(sr_d1) < 0) ? (-v(sr_d1) / 3.5m) : 0
B_sr2 0 sr_d2 I = (v(sr_d2) < 0) ? (-v(sr_d2) / 3.5m) : 0
C_oss_sr1 sr_d1 0 1500p
C_oss_sr2 sr_d2 0 1500p
Rsn1 sr_d1 sn1 10
Csn1 sn1 0 2.2n
Rsn2 sr_d2 sn2 10
Csn2 sn2 0 2.2n
Cout vout 0 500u IC={vinit}
Rload vout 0 {rload}
.tran 20n 320u UIC
.end
""", encoding="utf-8")
        out = run_ngspice_single(cir, ["time", "v(isen)", "i(L301)"])["vectors"]
        t = out["time"]
        vi = out["v(isen)"]
        ir = out["i(L301)"]
        idx = [i for i in range(len(t)) if t[i] >= 220e-6]
        vi_st = [vi[i] for i in idx]
        ir_st = [abs(ir[i]) for i in idx]
        isen_res[cname] = {"Ir_pk_A": round(max(ir_st), 2), "V_ISEN_pk_V": round(max(vi_st), 3)}
        if cname in ("NO_LOAD_0A", "FULL_27A_400V", "OCP_31p4A_390V", "SHORT_SCP"):
            t0 = t[idx[0]]
            isen_wave[cname] = ([t[i] - t0 for i in idx if t[i] <= t0 + 35e-6], [vi[i] for i in idx if t[i] <= t0 + 35e-6])

    # Extreme surge clamp verification (100A abnormal fault pulse -> 1A into sense resistor -> 8.2V raw clamped by ZD301!)
    cir_clamp = """* Sim-8A-Clamp: Extreme 100A Fault Surge Clamping by R319=100R + ZD301=BZT52C5V1
I_surge 0 isen_sense PULSE(0 1.0 1u 50n 50n 3u 10u)
R316 isen_sense 0 8.2
R319 isen_sense isen 100
C312 isen 0 1n
D_zd301 0 isen DZ5V1
.model DZ5V1 D(IS=1e-12 N=1.0 BV=5.10 IBV=5m RS=15)
.tran 20n 8u UIC
.end
"""
    pcl = SIM_DIR / "sim8a_zd301_clamp.cir"
    pcl.write_text(cir_clamp, encoding="utf-8")
    out_cl = run_ngspice_single(pcl, ["v(isen_sense)", "v(isen)"])["vectors"]
    clamp_raw_pk = max(out_cl["v(isen_sense)"])
    clamp_pin_pk = max(out_cl["v(isen)"])

    # 8B: STBY Pin Burst Mode No-Load Closed-Loop Verification (v2 vs v1 runaway)
    fmax = 248.9e3
    per = 1.0 / fmax
    pw = per * 0.5 - 280e-9
    cir8b = f"""* Sim-8B v2: STBY Pin Burst Mode Closed-Loop No-Load Verification (R306A=2.7k, R306B=2.0k, C310=1nF)
.options reltol=2e-3 abstol=1e-9 vntol=1e-5 method=gear
Vbus vbus 0 400.0
Vrfmin rfmin 0 2.0
R306A rfmin stby 2.7k
C310 stby 0 1n IC=1.35
R306B stby opto_c 2.0k
B_opto opto_c 0 I = max(0, min((v(opto_c) - 0.15)/100.0, (v(vout) - 31.45) * 4.0m))
B_bst 0 bst_en I = (v(stby) > 1.32) ? (1.0 - v(bst_en))*1e6 : ((v(stby) < 1.25) ? (-v(bst_en))*1e6 : 0)
C_bst bst_en 0 10n IC=1

Vhs_raw g_hs_r 0 PULSE(0 12 0 25n 25n {pw:.9e} {per:.9e})
Vls_raw g_ls_r 0 PULSE(0 12 {pw+280e-9:.9e} 25n 25n {pw:.9e} {per:.9e})
B_ghs g_hs hb V = (v(bst_en) > 0.5) ? v(g_hs_r) : 0
B_gls g_ls 0 V = (v(bst_en) > 0.5) ? v(g_ls_r) : 0
S_hs vbus hb g_hs hb SW_PRI
S_ls hb 0 g_ls 0 SW_PRI
D_hs hb vbus D_BODY
D_ls 0 hb D_BODY
C_hb hb 0 360p IC=200.0
.model SW_PRI SW(Ron=89m Roff=1e7 Vt=4.0 Vh=0.5)
.model D_BODY D(IS=1e-7 N=1.5 RS=80m)
.model DSR_BODY D(IS=1e-6 N=1.3 RS=10m)

L301 hb n_lr 21u IC=0
Rlr n_lr n_tp 42m
Lp n_tp n_cr 144u IC=0
Cp_xfmr n_tp n_cr 120p
Cr n_cr 0 100n IC=200.0
Ls1 vout s1_n 3.590027701u IC=0
Ls2 s2_n vout 3.590027701u IC=0
K_p1 Lp Ls1 0.986013
K_p2 Lp Ls2 0.986013
K_12 Ls1 Ls2 0.996000
Rs1 s1_n sr_d1 1.4m
Rs2 s2_n sr_d2 1.4m
D_sr1 0 sr_d1 DSR_BODY
D_sr2 0 sr_d2 DSR_BODY
C_oss_sr1 sr_d1 0 1500p
C_oss_sr2 sr_d2 0 1500p
Rsn1 sr_d1 sn1 10
Csn1 sn1 0 2.2n
Rsn2 sr_d2 sn2 10
Csn2 sn2 0 2.2n
Cout vout 0 5u IC=31.5
Rbleed vout 0 4150
.tran 40n 3.5m UIC
.end
"""
    p8b = SIM_DIR / "sim8b_stby_burst.cir"
    p8b.write_text(cir8b, encoding="utf-8")
    out8b = run_ngspice_single(p8b, ["time", "v(vout)", "v(stby)", "v(bst_en)"])["vectors"]
    t8b = out8b["time"]
    vo8b = out8b["v(vout)"]
    stby8b = out8b["v(stby)"]
    st_vo = [vo8b[i] for i in range(len(t8b)) if t8b[i] > 1.0e-3]
    st_stby = [stby8b[i] for i in range(len(t8b)) if t8b[i] > 1.0e-3]

    # Full-load V(STBY) analytical verification (fs=101.2kHz -> Reff=10.0k, R305=13.7k -> Ropto=37.0k -> Ifb=54uA)
    v_stby_full_load = 2.0 - (2.0 / 37.0e3) * 2.7e3  # 1.854V >> 1.32V
    v_stby_noload_sat = 0.20 + (2.0 - 0.20) * (2.0 / 4.7)  # 0.966V < 1.25V

    draw_chart(
        SIM_DIR / "sim8_v2_l6599_isen_burst.png",
        "Sim-8 (v2 · P0-5): L6599AD ISEN 全工况保护(R316=8.2Ω+ZD301) 与 STBY 空载 Burst Mode 闭环稳压",
        [
            {
                "subtitle": f"8A: ISEN 波形 | 空载={isen_res['NO_LOAD_0A']['V_ISEN_pk_V']}V, 27A满载={isen_res['FULL_27A_400V']['V_ISEN_pk_V']}V (<0.8V), 31.4A OCP={isen_res['OCP_31p4A_390V']['V_ISEN_pk_V']}V (>0.8V), 短路={isen_res['SHORT_SCP']['V_ISEN_pk_V']}V (>1.5V)",
                "traces": [
                    {"x": isen_wave["NO_LOAD_0A"][0], "y": isen_wave["NO_LOAD_0A"][1], "label": "空载 0A V(ISEN)"},
                    {"x": isen_wave["FULL_27A_400V"][0], "y": isen_wave["FULL_27A_400V"][1], "label": "满载 27A/400V V(ISEN)", "width": 3},
                    {"x": isen_wave["OCP_31p4A_390V"][0], "y": isen_wave["OCP_31p4A_390V"][1], "label": "过流 31.4A OCP V(ISEN)"},
                    {"x": isen_wave["SHORT_SCP"][0], "y": isen_wave["SHORT_SCP"][1], "label": "短路 SCP V(ISEN)"},
                ],
                "x_scale": 1e6, "x_unit": "us", "ylim": (-0.1, 2.5),
                "hlines": [
                    {"y": 1.50, "label": "L6599AD 二级锁死 1.50V", "color": (214, 48, 60)},
                    {"y": 0.80, "label": "L6599AD 一级OCP 0.80V", "color": (212, 118, 14)},
                ],
            },
            {
                "subtitle": f"8B: 空载 Burst Mode (R306A=2.7k, R306B=2.0k, C310=1nF) | Vo稳死={min(st_vo):.2f}~{max(st_vo):.2f}V (<<34.78V OVP), V_STBY={min(st_stby):.2f}~{max(st_stby):.2f}V",
                "traces": [
                    {"x": t8b, "y": vo8b, "label": "v2 空载输出 VOUT_31V5 (V)", "width": 3},
                    {"x": t8b, "y": [29.0 + 2.0 * x for x in stby8b], "label": "V(STBY) 映射 (29 + 2*V_STBY)"},
                ],
                "x_scale": 1e3, "x_unit": "ms", "ylim": (30.0, 35.5),
                "hlines": [
                    {"y": 34.78, "label": "独立硬件 OVP 门限 34.78V (绝不触发)", "color": (214, 48, 60)},
                    {"y": 31.50, "label": "标称稳态 31.50V", "color": (22, 148, 86)},
                ],
            },
        ],
    )

    return {
        "r316_Ohm": PARAMS["r316_Ohm"],
        "r319_Ohm": PARAMS["r319_Ohm"],
        "c312_nF": PARAMS["c312_nF"],
        "isen_cases": isen_res,
        "zd301_100A_surge_raw_V": round(clamp_raw_pk, 2),
        "zd301_100A_surge_clamped_V": round(clamp_pin_pk, 2),
        "stby_full_load_V": round(v_stby_full_load, 3),
        "stby_noload_sat_V": round(v_stby_noload_sat, 3),
        "noload_burst_vo_min_V": round(min(st_vo), 3),
        "noload_burst_vo_max_V": round(max(st_vo), 3),
        "pass": (
            isen_res["NO_LOAD_0A"]["V_ISEN_pk_V"] < 0.35
            and isen_res["FULL_27A_400V"]["V_ISEN_pk_V"] < 0.68
            and isen_res["FULL_27A_390V"]["V_ISEN_pk_V"] < 0.76
            and isen_res["OCP_31p4A_390V"]["V_ISEN_pk_V"] >= 0.80
            and isen_res["SHORT_SCP"]["V_ISEN_pk_V"] >= 1.50
            and isen_res["SHORT_SCP"]["V_ISEN_pk_V"] < 3.50
            and clamp_pin_pk <= 5.6
            and v_stby_full_load > 1.35
            and v_stby_noload_sat < 1.25
            and max(st_vo) < 32.5
        ),
    }


# ===========================================================================
# Sim-9 (P1-1): U505 OPA2197IDR (36V, Vos_max=±0.10mV) OCP 精度仿真
# ===========================================================================
def run_sim9_ocp_precision() -> dict:
    # Compare v1 LM358DR (±7mV max) vs v2 OPA2197IDR (±0.10mV max @25C, ±0.18mV over temp) on 0.50mOhm shunt
    def sim_ocp_trip(vos_mV: float) -> float:
        cir = f"""* Sim-9 OCP Trip Point with Vos={vos_mV}mV on 0.50mOhm Shunt
I_out 0 shunt_p PWL(0 0 100m 50.0)
R_shunt shunt_p 0 0.5m
Vref fb_ref 0 2.495
R519 fb_ref in_p 158k
R520 in_p 0 1k
R518 shunt_p in_n 1k
V_os in_p in_p_eff {vos_mV}m
* Rail-to-rail OPA2197 comparator output (pulls low to 0.05V when in_n > in_p_eff)
B_op ocp_out 0 V = 12.15 / (1.0 + exp((v(in_n) - v(in_p_eff)) * 50000.0)) + 0.05
.tran 100u 100m UIC
.end
"""
        p = SIM_DIR / "sim9_ocp_pt.cir"
        p.write_text(cir, encoding="utf-8")
        out = run_ngspice_single(p, ["time", "v(ocp_out)"])["vectors"]
        t = out["time"]
        vo = out["v(ocp_out)"]
        for i in range(len(t)):
            if vo[i] < 6.0:
                return t[i] * 500.0  # 50A / 0.1s = 500 A/s
        return 50.0

    i_nom = sim_ocp_trip(0.0)
    v2_min_25 = sim_ocp_trip(-0.10)
    v2_max_25 = sim_ocp_trip(+0.10)
    v2_min_temp = sim_ocp_trip(-0.18)
    v2_max_temp = sim_ocp_trip(+0.18)
    v1_min = sim_ocp_trip(-7.0)
    v1_max = sim_ocp_trip(+7.0)

    # Full RSS tolerance budget: Shunt ±1%, R519 ±1%, R520 ±1%, TL431 ±1%, OPA2197 Vos ±0.18mV (±1.15%)
    rss_pct = math.sqrt(1.0**2 + 1.0**2 + 1.0**2 + 1.0**2 + (0.18 / 15.69 * 100.0)**2)
    rss_A = i_nom * rss_pct / 100.0

    return {
        "u505_part": "OPA2197IDR (C139363, 36V RRI/RRO, Vos_typ=25uV, Vos_max=100uV)",
        "r_shunt_mOhm": 0.50,
        "ocp_nom_A": round(i_nom, 2),
        "v1_lm358_7mV_range_A": [round(v1_min, 2), round(v1_max, 2)],
        "v2_opa2197_25C_range_A": [round(v2_min_25, 2), round(v2_max_25, 2)],
        "v2_opa2197_fulltemp_range_A": [round(v2_min_temp, 2), round(v2_max_temp, 2)],
        "v2_total_rss_error_A": round(rss_A, 2),
        "v2_total_rss_range_A": [round(i_nom - rss_A, 2), round(i_nom + rss_A, 2)],
        "pass": (30.5 <= v2_min_temp and v2_max_temp <= 32.0 and (i_nom - rss_A) >= 30.0 and (i_nom + rss_A) <= 32.5),
    }


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--ngspice":
        _exec_ngspice_inproc(pathlib.Path(sys.argv[2]), json.loads(sys.argv[3]))
        return

    results = {}
    tasks = [
        ("sim1_inrush_pfc", run_sim1),
        ("sim2_llc_zvs_fmin", run_sim2),
        ("sim3_4_5_regression", run_sim3_4_5_regression),
        ("sim6_viper_startup_otp", run_sim6_viper_and_otp),
        ("sim7_relay_k101", run_sim7_relay),
        ("sim8_l6599_isen_stby", run_sim8_l6599_isen_stby),
        ("sim9_u505_ocp_precision", run_sim9_ocp_precision),
    ]
    all_pass = True
    for name, fn in tasks:
        print(f"[RUN] {name} ...", flush=True)
        res = fn()
        results[name] = res
        ok = bool(res.get("pass", False))
        all_pass = all_pass and ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {json.dumps(res, ensure_ascii=False)}", flush=True)

    results["overall_pass"] = all_pass
    out_path = SIM_DIR / "sim_results_psu_v2.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE] overall_pass={all_pass} -> {out_path}")
    if not all_pass:
        sys.exit(2)


if __name__ == "__main__":
    main()
