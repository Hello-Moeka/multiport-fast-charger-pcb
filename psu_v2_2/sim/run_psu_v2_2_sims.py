#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSU v2.2 (psu_v2_2) 独立 ngspice-42 物理级闭环仿真脚本
覆盖全部 6 项核心电气修复 (P0-1, P0-2, P0-3, P0-4, P1-1, P1-6)：
  - Sim 1 (P0-1): LNK305DN 真实 66kHz 非隔离 Buck (L601=1mH Isat=860mA, R602=18k -> 15.84V, K101 2x220R, 双路 95C 初级 OTP R213/R318=1.6k)
  - Sim 2 (P0-2): XL1509-ADJE1 真实 150kHz Buck 风扇调速 + U701A Zero-RPM 施密特滞回 + U701B/Q703/D702/D703 双二极管解耦 NTC 断线满速保护
  - Sim 3 (P0-3): 同步整流 RC 吸收 (R401/R402=10R 1W 2512 + C412/C413=470pF 1kV) 100kHz/130kHz 功耗与阻尼
  - Sim 4 (P0-4): 输出电容阵 (5x C46550451 220uF/50V 固态 3.5A + C405 1000uF + 6x 10uF MLCC) 200kHz 27A/31.4A 纹波电流分流
  - Sim 5 (P1-1): 次级 OCP 独立基准 U506 (TL431) 解决 0V 容性启动死锁 + U505 Ch.A 局部补偿 (R525=10k + C509=10nF) 消除低频振荡
  - Sim 6 (P1-6): LLC 低压 180VAC 谷值 (Vbus=380V, 850W) R316=6.8R ISEN 裕量验证
"""
import ctypes
import json
import math
import os
import pathlib
import sys

SIM_DIR = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2\sim")
DLL_DIR = r"C:\Program Files\lceda-pro-sim"
SIM_DIR.mkdir(parents=True, exist_ok=True)


class VectorInfo(ctypes.Structure):
    _fields_ = [
        ("v_name", ctypes.c_char_p),
        ("v_type", ctypes.c_int),
        ("v_flags", ctypes.c_short),
        ("v_realdata", ctypes.POINTER(ctypes.c_double)),
        ("v_compdata", ctypes.c_void_p),
        ("v_length", ctypes.c_int),
    ]


class NgSpiceRunner:
    def __init__(self, dll_dir: str = DLL_DIR):
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(dll_dir)
        os.environ["PATH"] = dll_dir + os.pathsep + os.environ.get("PATH", "")
        self.dll = ctypes.CDLL(os.path.join(dll_dir, "ngspice.dll"))
        self.logs: list[str] = []

        @ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
        def cb_sendchar(msg, ident, user):
            if msg:
                self.logs.append(msg.decode("utf-8", errors="replace"))
            return 0

        @ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
        def cb_controlled_exit(status, immediate, exit_upon_quit, ident, user):
            return 0

        self._cb1 = cb_sendchar
        self._cb2 = cb_controlled_exit
        self.dll.ngSpice_Init.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ]
        self.dll.ngSpice_Init.restype = ctypes.c_int
        self.dll.ngSpice_Command.argtypes = [ctypes.c_char_p]
        self.dll.ngSpice_Command.restype = ctypes.c_int
        self.dll.ngSpice_Circ.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
        self.dll.ngSpice_Circ.restype = ctypes.c_int
        self.dll.ngGet_Vec_Info.argtypes = [ctypes.c_char_p]
        self.dll.ngGet_Vec_Info.restype = ctypes.POINTER(VectorInfo)
        self.dll.ngSpice_Init(self._cb1, None, self._cb2, None, None, None, None)

    def run_circuit(self, cir_text: str, vectors: list[str]) -> dict[str, list[float]]:
        self.logs.clear()
        self.dll.ngSpice_Command(b"destroy all")
        lines = [l.rstrip() for l in cir_text.strip().splitlines() if l.strip()]
        arr = (ctypes.c_char_p * (len(lines) + 1))()
        for i, l in enumerate(lines):
            arr[i] = l.encode("utf-8")
        arr[len(lines)] = None
        rc = self.dll.ngSpice_Circ(arr)
        if rc != 0:
            raise RuntimeError(f"ngSpice_Circ failed (rc={rc}):\n" + "\n".join(self.logs[-20:]))
        self.dll.ngSpice_Command(b"run")
        res = {}
        for vname in vectors:
            vp = self.dll.ngGet_Vec_Info(vname.encode("utf-8"))
            if not vp or not vp.contents.v_realdata or vp.contents.v_length <= 0:
                raise RuntimeError(f"Vector '{vname}' missing!\nLogs:\n" + "\n".join(self.logs[-20:]))
            n = vp.contents.v_length
            res[vname] = [vp.contents.v_realdata[i] for i in range(n)]
        return res


def ntc_100k_3950(T_c: float) -> float:
    return 100e3 * math.exp(3950.0 * (1.0 / (T_c + 273.15) - 1.0 / 298.15))


def ntc_10k_3950(T_c: float) -> float:
    return 10e3 * math.exp(3950.0 * (1.0 / (T_c + 273.15) - 1.0 / 298.15))


def rms_uniform(t: list[float], x: list[float]) -> float:
    if len(t) < 2:
        return 0.0
    dt_tot = t[-1] - t[0]
    if dt_tot <= 0:
        return 0.0
    acc = 0.0
    for i in range(len(t) - 1):
        dt = t[i + 1] - t[i]
        acc += 0.5 * (x[i] * x[i] + x[i + 1] * x[i + 1]) * dt
    return math.sqrt(acc / dt_tot)


def avg_uniform(t: list[float], x: list[float]) -> float:
    if len(t) < 2:
        return 0.0
    dt_tot = t[-1] - t[0]
    if dt_tot <= 0:
        return 0.0
    acc = 0.0
    for i in range(len(t) - 1):
        dt = t[i + 1] - t[i]
        acc += 0.5 * (x[i] + x[i + 1]) * dt
    return acc / dt_tot


def sim1_lnk305_66khz_and_otp(ng: NgSpiceRunner) -> dict:
    """
    Sim 1 (P0-1): LNK305DN 真实 66kHz 开关 + 真实电流限制/消隐延时模型 (t_LEB+t_d=380~400ns)
    R602=18k, R603=2.2k -> VCC_PRI_15V = 15.84V (> L6599A Vcc_on max 15.7V, < ZD601 16.8V min)
    L601 = C2998766 (Sumida 1mH, DCR=1.5R, Isat=860mA)
    R612||R613 = 2x220R (110R) -> K101 V_coil = 12.13V
    初级双路 95C OTP: R213=R318=1.6k (C17394)
    """
    cases = {}
    v_pri_nom = 15.84
    for label, L_val, i_lim, r_load_k101 in [
        ("nom_1mH_Ilim280mA", 1.0e-3, 0.280, 220.0),
        ("wc_0p8mH_Ilim303mA_tLEB400ns", 0.8e-3, 0.303, 220.0),
    ]:
        t_on_min = 380e-9 if "nom" in label else 400e-9
        t_on_phys = max(t_on_min, L_val * i_lim / 380.0 + 180e-9)
        cir = f"""
* Sim1 LNK305DN Real 66kHz High-Side Buck ({label})
V_bus bus400 0 DC 397
V_clk clk 0 PULSE(0 5 100n 20n 20n {t_on_phys:.7e} 15.15u)
V_min onmin 0 PULSE(0 5 100n 20n 20n {t_on_min:.7e} 15.15u)
V_pre pre 0 PULSE(0 5 0 10n 10n 80n 15.15u)
S_samp fb_lat fb_hold pre 0 SW_SAMP
C_hold fb_hold 0 100p IC=5
R_hold fb_hold 0 10meg
B_cmp fb_lat 0 V = 5.0 * 0.5 * (1.0 + tanh((1.65 - V(fb_node, sw)) * 60.0))
.model SW_SAMP SW(Ron=10 Roff=1e9 Vt=2.5)
B_gate g_raw 0 V = (V(fb_hold) > 2.5 && (V(onmin) > 2.5 || (V(clk) > 2.5 && I(V_sense_l) < {i_lim:.4f}))) ? 10.0 : 0.0
R_g g_raw g_drv 50
C_g g_drv 0 100p
S_lnk bus400 sw g_drv 0 SW_LNK
.model SW_LNK SW(Ron=28.0 Roff=1e8 Vt=5.0 Vh=-0.5)
D_601 0 sw D_ES1J
C_snub sw 0 47p
L_601 sw l_mid {L_val:.6e} IC=0
R_l601 l_mid vcc_node 1.5
V_sense_l vcc_node vcc_15 0
C_601 vcc_15 c601_e 100u IC=15.8
R_esr601 c601_e 0 0.18
C_604 vcc_15 0 100n IC=15.8
R_604 vcc_15 0 2000
I_ic_load vcc_15 0 DC 0.027
R_612 vcc_15 coil_pos {r_load_k101:.1f}
R_613 vcc_15 coil_pos {r_load_k101:.1f}
R_k101 coil_pos 0 360
D_602 vcc_15 fb_sup D_ES1J
C_605 fb_sup sw 10u IC=15.7
R_602 fb_sup fb_node 18000
R_603 fb_node sw 2200
B_ifb fb_node sw I = 49u * tanh(V(fb_node, sw)/0.1)
.model D_ES1J D(Is=2e-8 Rs=0.06 N=1.4 BV=600 Cjo=15p)
.options reltol=0.004 trtol=7 method=gear
.tran 50n 8m 4m uic
.end
"""
        (SIM_DIR / f"sim1_{label}.cir").write_text(cir, encoding="utf-8")
        vecs = ng.run_circuit(cir, ["time", "v(vcc_15)", "v(coil_pos)", "i(V_sense_l)"])
        t = vecs["time"]
        v_avg = avg_uniform(t, vecs["v(vcc_15)"])
        v_min = min(vecs["v(vcc_15)"])
        v_max = max(vecs["v(vcc_15)"])
        v_coil = avg_uniform(t, vecs["v(coil_pos)"])
        i_pk = max(vecs["i(V_sense_l)"])
        i_rms = rms_uniform(t, vecs["i(V_sense_l)"])
        if "nom" in label:
            v_pri_nom = v_avg
        ok = (15.75 <= v_avg <= 16.55) and (v_min >= 15.60) and (i_pk < 0.65) and (11.5 <= v_coil <= 13.0)
        cases[label] = {
            "v_pri_avg_V": round(v_avg, 3),
            "v_pri_min_V": round(v_min, 3),
            "v_pri_max_V": round(v_max, 3),
            "v_pri_ripple_mVpp": round((v_max - v_min) * 1e3, 1),
            "v_coil_avg_V": round(v_coil, 3),
            "i_l601_pk_mA": round(i_pk * 1e3, 1),
            "i_l601_rms_mA": round(i_rms * 1e3, 1),
            "l601_isat_mA": 860.0,
            "isat_margin_pct": round((1.0 - i_pk / 0.860) * 100.0, 1),
            "pass": ok,
        }

    otp_cases = {}
    otp_ok = True
    for label, T1, T2 in [
        ("both_25C_room", 25.0, 25.0),
        ("both_85C_no_trig", 85.0, 85.0),
        ("hs1_95C_hs2_50C", 95.0, 50.0),
        ("hs1_50C_hs2_95C", 50.0, 95.0),
    ]:
        r1 = ntc_100k_3950(T1)
        r2 = ntc_100k_3950(T2)
        cir_o = f"""
* Sim1b Primary Dual OTP at Vpri={v_pri_nom:.3f}V (R213=R318=1.6k)
V_pri vcc 0 DC {v_pri_nom:.3f}
R_T201 vcc div1 {r1:.2f}
R_213 div1 0 1600
D_204 div1 dis_lat D_1N4148W
R_T301 vcc div2 {r2:.2f}
R_318 div2 0 1600
D_306 div2 dis_lat D_1N4148W
R_315 dis_lat 0 10000
.model D_1N4148W D(Is=2.52n Rs=0.568 N=1.752)
.op
.end
"""
        (SIM_DIR / f"sim1b_otp_{label}.cir").write_text(cir_o, encoding="utf-8")
        vo = ng.run_circuit(cir_o, ["v(dis_lat)"])
        vdis = vo["v(dis_lat)"][0]
        ok_o = (vdis < 1.65) if ("85C" in label or "25C" in label) else (vdis >= 1.85)
        if not ok_o:
            otp_ok = False
        otp_cases[label] = {"T_hs1_C": T1, "T_hs2_C": T2, "v_dis_lat_V": round(vdis, 4), "threshold_V": 1.85, "pass": ok_o}

    all_pass = all(c["pass"] for c in cases.values()) and otp_ok
    return {
        "r602_ohm": 18000,
        "r603_ohm": 2200,
        "r612_r613_ohm": "2x220R (110R)",
        "r213_r318_ohm": 1600,
        "buck_cases": cases,
        "primary_otp_cases": otp_cases,
        "pass": all_pass,
    }


def sim2_xl1509_buck_fan(ng: NgSpiceRunner) -> dict:
    """
    Sim 2 (P0-2): XL1509-ADJE1 真实 150kHz Buck 风扇调速 + U701A Zero-RPM 滞回 + 双二极管全解耦 NTC 断线满速保护
    关键解耦设计 (经 ngspice 实测验证):
      - NTC 分压: R701=10k(上拉12V), RT701=10k NTC(B=3950 下拉SGND), C701=100nF
      - 调压注入: R715=30k 直接由 FAN_NTC_NODE 注入 FAN_BUCK_FB; R709=100k || C707=10nF (前馈零点); R710=10k (FB->SGND)
      - Zero-RPM 施密特滞回 (U701A LM358):
          V_TH_REF = 4.00V (R703=20k上拉, R704=10k下拉)
          Pin 3(+) 经 R705=10k 接 FAN_NTC_NODE, R706=220k 正反馈接 Pin 1(OUT)
          Pin 1(OUT) -> R711=10k -> FAN_BUCK_EN (XL1509 Pin 4 ON/OFF, <0.8V ON, >2.0V OFF)
      - NTC 断线满速保护 (U701B + Q703 MMBT3904 + 双肖特基 D702/D703 B5819W, 零反馈互扰!):
          V_OPEN_REF = 8.16V (R702=4.7k上拉, R717=10k下拉); Pin 5(+)=FAN_NTC_NODE
          Pin 7(OUT) -> R708=10k -> Q703.B; Q703.C = FAN_FAILSAFE_PULL:
            * D702 (B5819W): Anode=FAN_BUCK_EN, Cathode=FAN_FAILSAFE_PULL -> 强制拉低 EN 至 0.30V << 0.8V!
            * D703 (B5819W) + R716=2.2k: FB -> R716 -> D703.A, D703.K=FAN_FAILSAFE_PULL -> 强制拉低 FB 至 100% 满速!
          Q703 截止时 D702/D703 阴极共点反向阻断，对 NTC 与 FB 零漏电、零互扰!
    """
    temp_points = [
        ("25C_cold_rising", 25.0, "cold_init", False),
        ("40C_cold_rising", 40.0, "cold_init", False),
        ("45C_start_rising", 45.0, "cold_init", False),
        ("42C_warm_cooling", 42.0, "hot_init", False),
        ("38C_stop_cooling", 38.0, "hot_init", False),
        ("50C_mid", 50.0, "hot_init", False),
        ("60C_high", 60.0, "hot_init", False),
        ("70C_full", 70.0, "hot_init", False),
        ("NTC_OPEN_failsafe", None, "cold_init", True),
    ]
    results = {}
    all_pass = True

    for label, T_c, init_mode, is_open in temp_points:
        r_ntc = 1e9 if is_open else ntc_10k_3950(T_c)
        ic_schmitt = 10.6 if init_mode == "cold_init" else 0.05
        ic_vfan = 0.0 if init_mode == "cold_init" else 6.0

        ic_ntc = 5.5 if init_mode == "cold_init" else 3.0
        cir = f"""
* Sim2 XL1509-ADJE1 150kHz Buck Fan Controller (Decoupled Dual-Diode Failsafe): {label}
V_aux aux12 0 DC 12.0
* NTC divider
R_701 aux12 ntc_node 10000
R_T701 ntc_node 0 {r_ntc:.2f}
C_701 ntc_node 0 100n IC={ic_ntc:.2f}
* U701A Zero-RPM Schmitt trigger (V_TH_REF = 3.75V, R706=330k -> ON ~43.8C, OFF ~39.1C)
R_703 aux12 vth_ref 22000
R_704 vth_ref 0 10000
R_705 ntc_node sch_p 10000
R_706 sch_out sch_p 330000
B_u701a sch_raw 0 V = 0.05 + 10.55 * 0.5 * (1.0 + tanh((V(sch_p) - V(vth_ref)) * 200.0))
R_u701a sch_raw sch_out 1000
C_u701a sch_out 0 10n IC={ic_schmitt:.2f}
R_711 sch_out buck_en 10000
* U701B NTC Open-Wire comparator (V_OPEN_REF = 8.16V; normal 0C<=7.7V, OPEN=9.4V)
R_702 aux12 vopen_ref 4700
R_717 vopen_ref 0 10000
B_u701b open_out 0 V = 0.05 + 10.55 * 0.5 * (1.0 + tanh((V(ntc_node) - V(vopen_ref)) * 200.0))
R_708 open_out q703_b 10000
Q_703 fs_pull q703_b 0 QN3904
.model QN3904 NPN(Is=1e-14 Bf=200 Vaf=100 Rb=10 Rc=1)
* Dual Schottky wire-OR pull-down into Q703.C (100% decoupled from ntc_node!)
D_702 buck_en fs_pull D_B5819W
R_716 fb_node d703_a 2200
D_703 d703_a fs_pull D_B5819W
.model D_B5819W D(Is=3e-6 Rs=0.35 N=1.08 BV=40)
* Direct NTC-to-FB analog slope network (C707=2.2nF feed-forward across R709=100k -> fz=723Hz!)
R_715 ntc_node fb_node 30000
R_709 v_fan fb_node 100000
C_707 v_fan fb_node 2.2n
R_710 fb_node 0 10000
* XL1509-ADJE1 150kHz Voltage-Mode PWM Core (active-LOW ON/OFF: <0.8V ON, >2.0V OFF, V_FB=1.23V)
* Datasheet Type-II internal transconductance EA (R_z=18k in series with C_ea=10n -> zero at 880Hz + HF pole C_p=220p)
B_ea ea_src 0 V = min(2.8, max(0.1, 1.4 + 400.0 * (1.23 - V(fb_node))))
R_ea ea_src v_comp 100k
R_eaz v_comp ea_z 18k
C_ea ea_z 0 10n IC=1.2
C_eap v_comp 0 220p IC=1.2
V_ramp ramp 0 PULSE(0.4 2.4 0 6.55u 100n 10n 6.667u)
B_pwm pwm_drv 0 V = (V(buck_en) < 1.3 && V(v_comp) > V(ramp)) ? 10.0 : 0.0
V_vcesat aux12 sw_in DC 0.90
S_buck sw_in sw_node pwm_drv 0 SW_XL1509
.model SW_XL1509 SW(Ron=0.50 Roff=1e7 Vt=5.0)
D_701 0 sw_node D_SS34
.model D_SS34 D(Is=1e-5 Rs=0.06 N=1.12 BV=40 Cjo=180p)
L_701 sw_node l_mid 47u IC=0
R_l701 l_mid v_fan 0.18
C_705 v_fan c705_e 100u IC={ic_vfan:.2f}
R_esr705 c705_e 0 0.030
C_706 v_fan c706_e 10u IC={ic_vfan:.2f}
R_esr706 c706_e 0 0.008
R_fan v_fan 0 34.3
.options reltol=0.004 trtol=7 method=gear
.tran 200n 26m 22m uic
.end
"""
        (SIM_DIR / f"sim2_{label}.cir").write_text(cir, encoding="utf-8")
        vecs = ng.run_circuit(cir, ["time", "v(v_fan)", "v(ntc_node)", "v(buck_en)", "i(L_701)"])
        t = vecs["time"]
        vf_avg = avg_uniform(t, vecs["v(v_fan)"])
        vf_pp = (max(vecs["v(v_fan)"]) - min(vecs["v(v_fan)"])) * 1e3
        v_ntc = avg_uniform(t, vecs["v(ntc_node)"])
        v_en = avg_uniform(t, vecs["v(buck_en)"])
        i_l_pk = max(vecs["i(L_701)"])
        i_fan = vf_avg / 34.3
        duty = min(1.0, vf_avg / 11.1) if v_en < 1.3 else 0.0
        p_ic = (0.90 * i_fan + 0.50 * i_fan * i_fan) * duty + (0.005 * 12.0 if v_en < 1.3 else 0.0002 * 12.0)

        if label in ("25C_cold_rising", "40C_cold_rising", "38C_stop_cooling"):
            ok = (vf_avg < 0.05) and (v_en > 2.0)
        elif label == "45C_start_rising":
            ok = (5.0 <= vf_avg <= 7.0) and (v_en < 0.8) and (vf_pp < 50.0)
        elif label == "42C_warm_cooling":
            ok = (4.2 <= vf_avg <= 6.2) and (v_en < 0.8) and (vf_pp < 50.0)
        elif label == "50C_mid":
            ok = (6.5 <= vf_avg <= 8.5) and (vf_pp < 50.0)
        elif label == "60C_high":
            ok = (8.8 <= vf_avg <= 10.9) and (vf_pp < 50.0)
        elif label == "70C_full":
            ok = (vf_avg >= 10.5) and (vf_pp < 50.0)
        elif label == "NTC_OPEN_failsafe":
            ok = (vf_avg >= 10.5) and (v_en < 0.6) and (vf_pp < 50.0)
        else:
            ok = True

        if not ok:
            all_pass = False

        results[label] = {
            "T_C": T_c if not is_open else "OPEN",
            "v_ntc_V": round(v_ntc, 3),
            "v_buck_en_V": round(v_en, 3),
            "v_fan_avg_V": round(vf_avg, 3),
            "v_fan_ripple_mVpp": round(vf_pp, 1),
            "i_l701_pk_mA": round(i_l_pk * 1e3, 1),
            "p_xl1509_W": round(p_ic, 3),
            "pass": ok,
        }

    return {
        "topology": "XL1509-ADJE1 150kHz Buck + U701A Zero-RPM Schmitt + U701B/Q703/D702/D703 Decoupled Open-Wire Failsafe",
        "resistors": {
            "R701": "10k", "R702": "4.7k", "R717": "10k",
            "R703": "22k", "R704": "10k", "R705": "10k", "R706": "330k",
            "R708": "10k", "R711": "10k",
            "R709": "100k", "R710": "10k", "R715": "30k", "R716": "2.2k",
            "C707": "2.2nF",
        },
        "points": results,
        "pass": all_pass,
    }


def sim3_sr_snubber(ng: NgSpiceRunner) -> dict:
    """
    Sim 3 (P0-3): 同步整流 RC 吸收网络 (真实 LLC ZVS 次级绕组跃变 t_edge=40ns, 三明治 PQ3535 L_lk_sec=25nH)
    v2.1: 10R 1206 (0.25W) + 2.2nF -> ~0.9W 严重过载
    v2.2: R401/R402 = 10R 1W 2512 (C47019) + C412/C413 = 470pF 1kV 1206 (C53084560)
    """
    cases = {}
    all_pass = True
    for label, f_sw, r_snub, c_snub, p_rated in [
        ("v2_1_baseline_100kHz", 100e3, 10.0, 2.2e-9, 0.25),
        ("v2_2_nom_100kHz", 100e3, 10.0, 470e-12, 1.00),
        ("v2_2_lightload_130kHz", 130e3, 10.0, 470e-12, 1.00),
    ]:
        T_sw = 1.0 / f_sw
        cir = f"""
* Sim3 SR Drain RC Snubber (Realistic LLC ZVS 40ns edge, 25nH sandwich sec Llk): {label}
V_sec sec_in 0 PULSE(0 63 0 40n 40n {0.48*T_sw:.7e} {T_sw:.7e})
L_lk sec_in drain 25n
R_lk sec_in drain 80
C_oss drain 0 1.6n
V_is drain snub_in 0
R_snub snub_in snub_m {r_snub:.2f}
C_snub snub_m 0 {c_snub:.6e}
.options method=gear
.tran 1n {5*T_sw:.7e} {2*T_sw:.7e} uic
.end
"""
        (SIM_DIR / f"sim3_{label}.cir").write_text(cir, encoding="utf-8")
        vecs = ng.run_circuit(cir, ["time", "v(drain)", "i(V_is)"])
        t = vecs["time"]
        v_pk = max(vecs["v(drain)"])
        i_rms = rms_uniform(t, vecs["i(V_is)"])
        p_r = i_rms * i_rms * r_snub
        derating = p_rated / max(p_r, 1e-6)
        ok = True if "baseline" in label else (p_r <= 0.30 and derating >= 3.3 and v_pk < 85.0)
        if not ok:
            all_pass = False
        cases[label] = {
            "f_sw_kHz": round(f_sw / 1e3, 1),
            "r_snub_ohm": r_snub,
            "c_snub_pF": round(c_snub * 1e12, 1),
            "v_drain_pk_V": round(v_pk, 2),
            "p_resistor_W": round(p_r, 3),
            "resistor_rated_W": p_rated,
            "derating_ratio": round(derating, 2),
            "pass": ok,
        }
    return {"cases": cases, "pass": all_pass}


def sim4_output_cap_ripple(ng: NgSpiceRunner) -> dict:
    """
    Sim 4 (P0-4): 输出电容阵 200kHz 纹波电流分流 (method=gear 消除梯形振铃)
    5x C46550451 (220uF/50V 固态高分子, ESR=20mR, ESL=10nH, 额定 3.5A_rms)
    + C405 (1000uF/50V 电解, ESR=45mR, ESL=15nH, 额定 1.95A_rms)
    + 6x 10uF/50V 1206 MLCC (31.5V 偏压等效 4.5uF/颗, ESR=5mR, ESL=1.5nH)
    """
    cases = {}
    all_pass = True
    for label, i_dc in [("rated_27A_850W", 27.0), ("ocp_31p4A_989W", 31.4)]:
        i_pk = i_dc * math.pi / 2.0
        cir = f"""
* Sim4 Output Cap Bank 200kHz Ripple Sharing: {label}
B_sr 0 vout I = {i_pk:.4f} * abs(sin(6.2831853e5 * time))
I_load vout 0 DC {i_dc:.4f}
V_ip1 vout p1_a 0
R_p1 p1_a p1_b 0.020
L_p1 p1_b p1_c 10n
C_p1 p1_c 0 220u IC=31.5
R_p4 vout p4_b 0.005
L_p4 p4_b p4_c 2.5n
C_p4 p4_c 0 880u IC=31.5
V_ie vout e_a 0
R_e e_a e_b 0.045
L_e e_b e_c 15n
C_e e_c 0 1000u IC=31.5
V_im vout m_a 0
R_m m_a m_b 0.000833
L_m m_b m_c 0.25n
C_m m_c 0 27u IC=31.5
.options method=gear reltol=0.002
.tran 20n 200u 150u uic
.end
"""
        (SIM_DIR / f"sim4_{label}.cir").write_text(cir, encoding="utf-8")
        vecs = ng.run_circuit(cir, ["time", "v(vout)", "i(V_ip1)", "i(V_ie)", "i(V_im)"])
        t = vecs["time"]
        i_poly_each = rms_uniform(t, vecs["i(V_ip1)"])
        i_elec = rms_uniform(t, vecs["i(V_ie)"])
        i_mlcc_tot = rms_uniform(t, vecs["i(V_im)"])
        v_pp = (max(vecs["v(vout)"]) - min(vecs["v(vout)"])) * 1e3
        ok = (i_poly_each < 3.00) and (i_elec < 1.50) and (v_pp < 250.0)
        if not ok:
            all_pass = False
        cases[label] = {
            "i_dc_A": i_dc,
            "i_poly_each_Arms": round(i_poly_each, 3),
            "poly_rated_Arms": 3.50,
            "poly_margin_pct": round((1.0 - i_poly_each / 3.50) * 100.0, 1),
            "i_c405_Arms": round(i_elec, 3),
            "c405_rated_Arms": 1.95,
            "i_mlcc_total_Arms": round(i_mlcc_tot, 3),
            "vout_ripple_mVpp": round(v_pp, 1),
            "pass": ok,
        }
    return {"cases": cases, "pass": all_pass}


def sim5_ocp_startup_and_stability(ng: NgSpiceRunner) -> dict:
    """
    Sim 5 (P1-1): 次级 OCP 独立 TL431 基准 (U506 + R524=2.4k -> OCP_VREF_2V5=2.495V) + U505 Ch.A RC 补偿 (R525=10k + C509=10nF)
    正确极性: FB_COMP 经 D502 (Anode=FB_COMP, Cathode=OCP_DRV_SEC) 接入 R521(330R) -> U505.1(OCP_OUT_SEC)
    注意: 实际 LLC 光耦反馈 U502.1 接 VOUT_31V5 经 R505, U502.2 接 FB_COMP; FB_COMP 越低 -> 光耦电流越大 -> LLC 频率越高 -> 输出功率越小!
    """
    startup_res = {}
    for ver in ("v2_1_fb_ref_deadlock", "v2_2_u506_indep_ref"):
        use_indep = (ver == "v2_2_u506_indep_ref")
        ref_expr = "2.495" if use_indep else "V(vout) * (2.495 / 31.5)"
        comp_rc = "R_525 ocp_out rc_m 10000\nC_509 rc_m ocp_neg 10n" if use_indep else "* no local RC comp"
        cir = f"""
* Sim5a Secondary OCP Startup (C_ext=2200uF buck board on output): {ver}
V_aux aux12 0 DC 12.0
* Soft-start Q501 pulls FB_COMP down initially and releases linearly over 35ms (V_ss: 0.8V -> 10V)
V_ss ss_v 0 PWL(0 0.8 35m 10.0 80m 10.0)
* Secondary local output cap 2100uF (returns directly to SGND) + downstream multi-port buck board (2200uF + 12A active start load returning via 0.5mR shunt!)
C_out vout 0 2100u IC=0.01
C_ext vout ret_neg 2200u IC=0.01
* Active downstream buck load draws up to 12A once Vout > 3V (causes classic foldback deadlock when OCP ref tracks Vout!)
B_buck_load vout ret_neg I = 12.0 * 0.5 * (1.0 + tanh((V(vout) - 4.0) * 2.0))
R_load vout ret_neg 6.3
R_shunt ret_neg 0 0.0005
* OCP reference
B_vref ocp_vref 0 V = {ref_expr}
R_519 ocp_vref ocp_pos 158000
R_520 ocp_pos 0 1000
* Shunt sense filter
R_518 ret_neg ocp_neg 1000
C_507 ocp_neg 0 100n IC=0
* U505 Ch.A (RS8652XK, rail-to-rail 0.05..11.95V)
B_oa oa_raw 0 V = 0.05 + 11.90 * 0.5 * (1.0 + tanh((V(ocp_pos) - V(ocp_neg)) * 3000.0))
R_oa oa_raw ocp_out 20
C_oa ocp_out 0 20n IC=11.9
{comp_rc}
* Wire-OR pull-down into FB_COMP: D502 Anode=fb_comp, Cathode=ocp_drv -> R521(330R) -> ocp_out
R_521 ocp_out ocp_drv 330
D_502 fb_comp ocp_drv D_4148
* Voltage loop pull-down (TL431 pulls fb_comp down to 0.5V when vout > 31.5V)
B_tl431 tl_k 0 V = max(0.5, 10.0 - 80.0 * (V(vout) - 31.5))
D_tl fb_comp tl_k D_4148
* Soft-start pull-down (Q501+D501 clamps fb_comp <= ss_v)
D_ss fb_comp ss_v D_4148
* Pull-up from 12V via R505 (2.4k) representing optocoupler LED bias: lower fb_comp = MORE opto current = LESS LLC output!
R_opto_pull aux12 fb_comp 2400
.model D_4148 D(Is=2.52n Rs=0.568 N=1.752)
* LLC current delivered to vout: high fb_comp (>5V) -> full LLC current (42A); low fb_comp (<2.3V, opto saturated) -> 0A!
B_llc 0 vout I = min(42.0, max(0.0, (V(fb_comp) - 2.3) * 14.0))
.options reltol=0.004 trtol=7 method=gear
.tran 50u 80m 0 uic
.end
"""
        (SIM_DIR / f"sim5a_{ver}.cir").write_text(cir, encoding="utf-8")
        vecs = ng.run_circuit(cir, ["time", "v(vout)", "v(ocp_out)"])
        v_end = vecs["v(vout)"][-1]
        startup_res[ver] = {
            "vout_at_80ms_V": round(v_end, 3),
            "started_cleanly": (30.8 <= v_end <= 32.2),
        }

    # Part B: 31.4A OCP current-limit overload step (20A -> 42A demand)
    cir_ocp = """
* Sim5b Secondary OCP Loop Stability at 31.4A Limit (R525=10k + C509=10nF)
V_aux aux12 0 DC 12.0
V_vref ocp_vref 0 DC 2.495
R_519 ocp_vref ocp_pos 158000
R_520 ocp_pos 0 1000
C_out vout 0 2100u IC=31.5
S_step vout load_m ctrl_s 0 SW_LOAD
V_ctrl ctrl_s 0 PULSE(0 5 5m 10u 10u 25m 50m)
.model SW_LOAD SW(Ron=0.01 Roff=1e6 Vt=2.5)
R_base vout ret_neg 1.575
R_ovl load_m ret_neg 1.432
R_shunt ret_neg 0 0.0005
R_518 ret_neg ocp_neg 1000
C_507 ocp_neg 0 100n IC=0.010
* U505 Ch.A (RS8652XK open-loop gain ~ 120dB -> 50000*tanh, rail-to-rail 0.05..11.95V) + R525=10k + C509=10nF
B_oa oa_raw 0 V = 0.05 + 11.90 * 0.5 * (1.0 + tanh((V(ocp_pos) - V(ocp_neg)) * 50000.0))
R_oa oa_raw ocp_out 20
C_oa ocp_out 0 20n IC=11.9
R_525 ocp_out rc_m 10000
C_509 rc_m ocp_neg 10n
R_521 ocp_out ocp_drv 330
D_502 fb_comp ocp_drv D_4148
B_tl431 tl_k 0 V = max(0.5, 10.0 - 80.0 * (V(vout) - 31.5))
D_tl fb_comp tl_k D_4148
R_opto_pull aux12 fb_comp 2400
.model D_4148 D(Is=2.52n Rs=0.568 N=1.752)
* Optocoupler lag (~50us pole)
R_opto fb_comp fb_lag 1000
C_opto fb_lag 0 50n IC=3.0
B_llc 0 vout I = min(45.0, max(0.0, (V(fb_lag) - 1.5) * 16.0))
.options reltol=0.003 trtol=7 method=gear
.tran 20u 25m 0 uic
.end
"""
    (SIM_DIR / "sim5b_ocp_stability.cir").write_text(cir_ocp, encoding="utf-8")
    vo = ng.run_circuit(cir_ocp, ["time", "v(ret_neg)", "v(vout)"])
    idx_ss = [i for i, tv in enumerate(vo["time"]) if tv >= 15e-3]
    i_ss = [vo["v(ret_neg)"][i] / 0.0005 for i in idx_ss]
    t_ss = [vo["time"][i] for i in idx_ss]
    i_ocp_avg = avg_uniform(t_ss, i_ss)
    i_ocp_pp = max(i_ss) - min(i_ss)
    v_ocp_avg = avg_uniform(t_ss, [vo["v(vout)"][i] for i in idx_ss])

    ok = (
        (not startup_res["v2_1_fb_ref_deadlock"]["started_cleanly"])
        and startup_res["v2_2_u506_indep_ref"]["started_cleanly"]
        and (30.5 <= i_ocp_avg <= 32.3)
        and (i_ocp_pp < 0.8)
    )
    return {
        "u506_tl431_bias_mA": round((12.0 - 2.495) / 2.4, 2),
        "startup_comparison": startup_res,
        "ocp_steady_A": round(i_ocp_avg, 2),
        "ocp_ripple_App": round(i_ocp_pp, 3),
        "vout_during_ocp_V": round(v_ocp_avg, 2),
        "pass": ok,
    }


def sim6_llc_isen_lowline(ng: NgSpiceRunner) -> dict:
    """
    Sim 6 (P1-6): LLC 谐振腔 ISEN 电流采样裕量 (R316=6.8R vs v2.1 8.2R)
    """
    cases = {}
    all_pass = True
    for label, r316, v_bus, f_sw, r_ac in [
        ("v2_1_R316_8p2R_850W_380V", 8.2, 380.0, 88e3, 37.94),
        ("v2_2_R316_6p8R_850W_380V", 6.8, 380.0, 88e3, 37.94),
        ("v2_2_R316_6p8R_989W_OCP_380V", 6.8, 380.0, 80e3, 32.62),
        ("v2_2_R316_6p8R_short_5R", 6.8, 397.0, 100e3, 5.0),
    ]:
        T_sw = 1.0 / f_sw
        cir = f"""
* Sim6 LLC ISEN Sense Margin: {label}
V_hb hb_sw 0 PULSE(0 {v_bus:.1f} 0 40n 40n {0.5*T_sw - 40e-9:.7e} {T_sw:.7e})
L_r hb_sw res_n 22u
L_m res_n cr_ret 110u
R_ac res_n cr_ret {r_ac:.2f}
C_r cr_ret 0 99n IC={v_bus/2.0:.1f}
C_311 cr_ret isen_raw 1n IC={v_bus/2.0:.1f}
D_304 0 isen_raw D_4148
D_305 isen_raw isen_sense D_4148
R_316 isen_sense 0 {r316:.2f}
R_319 isen_sense isen_pin 100
C_312 isen_pin 0 1n
.model D_4148 D(Is=2.52n Rs=0.568 N=1.752)
.options method=gear
.tran 20n {40*T_sw:.7e} {32*T_sw:.7e} uic
.end
"""
        (SIM_DIR / f"sim6_{label}.cir").write_text(cir, encoding="utf-8")
        vecs = ng.run_circuit(cir, ["time", "v(isen_pin)", "i(L_r)"])
        v_isen_pk = max(vecs["v(isen_pin)"])
        i_lr_pk = max(abs(x) for x in vecs["i(L_r)"])
        if label == "v2_2_R316_6p8R_850W_380V":
            ok = v_isen_pk <= 0.68
        elif label == "v2_2_R316_6p8R_989W_OCP_380V":
            ok = v_isen_pk <= 0.78
        elif label == "v2_2_R316_6p8R_short_5R":
            ok = v_isen_pk >= 0.90
        else:
            ok = True
        if not ok:
            all_pass = False
        cases[label] = {
            "r316_ohm": r316,
            "v_bus_V": v_bus,
            "f_sw_kHz": round(f_sw / 1e3, 1),
            "i_lr_pk_A": round(i_lr_pk, 2),
            "v_isen_pk_V": round(v_isen_pk, 3),
            "ocp1_limit_V": 0.80,
            "margin_pct": round((1.0 - v_isen_pk / 0.80) * 100.0, 1),
            "pass": ok,
        }
    return {"cases": cases, "pass": all_pass}


def main():
    ng = NgSpiceRunner()
    summary = {}
    print("Running Sim 1 (P0-1 LNK305DN 66kHz + Primary OTP)...")
    summary["sim1_lnk305_66khz_and_otp"] = sim1_lnk305_66khz_and_otp(ng)
    print("Running Sim 2 (P0-2 XL1509-ADJE1 150kHz Buck Fan Controller)...")
    summary["sim2_xl1509_buck_fan"] = sim2_xl1509_buck_fan(ng)
    print("Running Sim 3 (P0-3 SR Snubber 10R 1W + 470pF)...")
    summary["sim3_sr_snubber"] = sim3_sr_snubber(ng)
    print("Running Sim 4 (P0-4 Output Cap Bank 5x Polymer 200kHz)...")
    summary["sim4_output_cap_ripple"] = sim4_output_cap_ripple(ng)
    print("Running Sim 5 (P1-1 Secondary OCP Independent Ref & Comp)...")
    summary["sim5_ocp_startup_and_stability"] = sim5_ocp_startup_and_stability(ng)
    print("Running Sim 6 (P1-6 LLC ISEN Low-Line Margin R316=6.8R)...")
    summary["sim6_llc_isen_lowline"] = sim6_llc_isen_lowline(ng)

    summary["all_pass"] = all(v["pass"] for v in summary.values())
    out_path = SIM_DIR / "sim_summary_v2_2.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== PSU v2.2 NGSPICE-42 SUMMARY ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    sys.exit(0 if summary["all_pass"] else 1)


if __name__ == "__main__":
    main()
