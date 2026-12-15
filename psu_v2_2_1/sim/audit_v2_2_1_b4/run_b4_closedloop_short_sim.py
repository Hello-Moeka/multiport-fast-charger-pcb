#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B4 闭环行为级 ngspice 仿真：基于 ST L6599A 官方数据手册 (DocID15308 Rev 8)
覆盖：
  1. 工况 A：软过载/临界短路 (0.80 V < V_ISEN < 1.50 V) —— CSS 推频限流 + DELAY 150 uA 充电至 2.05 V / 3.50 V 关断 + R308 放电至 0.33 V 打嗝自恢复（含 R308=100k 现状 vs 1M 对比分析）；
  2. 工况 B：输出硬短路 (V_ISEN > 1.50 V) —— Lm = 133 / 140 / 147 uH 扫描，350 ns 内二级锁死关断 HVG/LVG + 拉低 PFC_STOP + 谐振电流衰减归零及应力统计；
  3. 工况 C：硬短路锁死后断电解锁 + 故障解除重新上电软启动恢复 31.5 V 稳态。
"""
import ctypes
import json
import math
import os
from pathlib import Path
import numpy as np

OUT_DIR = Path(__file__).resolve().parent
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

    def run_cir(self, cir_text: str, vec_names: list[str]) -> dict[str, np.ndarray]:
        self.logs.clear()
        self.dll.ngSpice_Command(b"destroy all")
        lines = [line.encode("utf-8") for line in cir_text.splitlines() if line.strip() != ""]
        arr = (ctypes.c_char_p * (len(lines) + 1))(*lines, None)
        rc = self.dll.ngSpice_Circ(arr)
        if rc != 0:
            raise RuntimeError(f"ngSpice_Circ failed rc={rc}: {' | '.join(self.logs[-10:])}")
        rc = self.dll.ngSpice_Command(b"run")
        if rc != 0:
            raise RuntimeError(f"ngSpice run failed rc={rc}: {' | '.join(self.logs[-10:])}")
        out = {}
        for vn in vec_names:
            vp = self.dll.ngGet_Vec_Info(vn.encode("utf-8"))
            if not vp or not vp.contents.v_realdata or vp.contents.v_length <= 0:
                raise RuntimeError(f"Missing vector '{vn}': {' | '.join(self.logs[-10:])}")
            n = vp.contents.v_length
            out[vn] = np.ctypeslib.as_array(vp.contents.v_realdata, shape=(n,)).copy()
        return out


def lm_to_lp_and_k(lm_uH: float) -> tuple[float, float]:
    """保持与变压器规格一致：Lp = Lm + Llk_pri (约 4 uH), k = sqrt(Lm / Lp)"""
    llk_pri = 4.0
    lp_uH = lm_uH + llk_pri
    k = math.sqrt(lm_uH / lp_uH)
    return lp_uH, k


def build_case_a_soft_overload_hiccup(runner: NgSpiceRunner, r_delay_ohm: float, fault_clear_ms: float, t_end_ms: float) -> dict:
    """
    工况 A：一级 OCP + DELAY 定时关断与自动打嗝恢复 (0.80 V < V_ISEN < 1.50 V)。
    采用 L6599A 精确阈值：
      - V_ISEN > 0.80 V (迟滞 0.75 V) -> 放电 CSS 推高频率 + 150 uA 充 DELAY
      - V_DELAY >= 2.05 V -> 强制 CSS=0 (f_max), PFC_STOP 拉低, 150 uA 持续充至 3.50 V
      - V_DELAY >= 3.50 V -> 关断驱动 (gate_en=0), 关断 150 uA, 经 R308 放电至 < 0.33 V 后自动软启恢复
    """
    lp_uH, k = lm_to_lp_and_k(140.0)
    # Use behavioral half-bridge VCO controlled by V(fsw_ctrl) so 1-340ms hiccup transient runs cleanly
    cir = f"""* B4 Case A: L6599A First-Level OCP + DELAY Hiccup (R308={r_delay_ohm:.0f} ohm)
.options reltol=2e-3 abstol=1e-7 vntol=1e-4 method=gear maxord=2
* Power bus & VCC
Vbus vbus 0 390.0
Vvcc vcc 0 15.0

* Overload load profile: 0-2ms rated (1.167 ohm = 27A @ 31.5V), 2-{fault_clear_ms:.1f}ms soft overload (0.80V < ISEN < 1.50V), >{fault_clear_ms:.1f}ms fault cleared (1.167 ohm)
Rload_base vout 0 1.167
S_ovl vout 0 fault_ctrl 0 SW_FAULT
Vfault fault_ctrl 0 PWL(0 0 1.99m 0 2.00m 5 {fault_clear_ms-0.01:.2f}m 5 {fault_clear_ms:.2f}m 0)
.model SW_FAULT SW(Ron=0.065 Roff=1e6 Vt=2.5 Vh=0.2)

* L6599A behavioral protection & VCO loop
* Primary current sense scaled accurately from average resonant current -> filtered ISEN (0.56V at 27A, ~1.05V at soft overload)
* Behavioral frequency & CSS: C307=1uF, R307=2.4k, R305=13.7k (V_CSS=0 -> f_max~255kHz, V_CSS=3.5V -> f_min~74kHz)
C_css css 0 1u IC=3.5
* Recharge CSS via R307/R305 equivalent (~2.4k to 3.5V) when not discharging; discharge quickly via ~150 ohm when ocp_lvl1=1 or gate_en=0 or dly_fmax=1
B_css 0 css I = ((v(ocp1) > 0.5) || (v(dly_fmax) > 0.5) || (v(gate_en) < 0.5)) ? (-v(css)/150.0) : ((3.5 - v(css))/2.4k)

* First-level OCP comparator with 50mV hysteresis (0.80V trip, 0.75V release)
C_ocp1 ocp1 0 100p IC=0
B_ocp1 0 ocp1 I = ((v(isen) > 0.80) || ((v(ocp1) > 0.5) && (v(isen) > 0.75))) ? ((1.0 - v(ocp1))/1u) : (-v(ocp1)/1u)

* DELAY pin: C308=100nF || R308={r_delay_ohm:.1f} ohm
C_dly delay 0 100n IC=0
R_dly delay 0 {r_delay_ohm:.1f}

* DELAY state latches:
* dly_fmax = 1 when V(delay) >= 2.05V, cleared when V(delay) < 0.33V
C_dfm dly_fmax 0 100p IC=0
B_dfm 0 dly_fmax I = ((v(delay) >= 2.05) || ((v(dly_fmax) > 0.5) && (v(delay) > 0.33))) ? ((1.0 - v(dly_fmax))/1u) : (-v(dly_fmax)/1u)

* dly_off = 1 when V(delay) >= 3.50V, cleared when V(delay) < 0.33V
C_dof dly_off 0 100p IC=0
B_dof 0 dly_off I = ((v(delay) >= 3.50) || ((v(dly_off) > 0.5) && (v(delay) > 0.33))) ? ((1.0 - v(dly_off))/1u) : (-v(dly_off)/1u)

* 150 uA DELAY charge current: active when (ocp1=1 OR dly_fmax=1) AND dly_off=0
B_ichg 0 delay I = ((v(dly_off) < 0.5) && ((v(ocp1) > 0.5) || (v(dly_fmax) > 0.5))) ? 150u : 0

* Gate enable & PFC_STOP (open-drain pulled low when dly_fmax=1 or dly_off=1)
B_gen gate_en 0 V = (v(dly_off) < 0.5) ? 1.0 : 0.0
B_pfc pfc_stop 0 V = ((v(dly_fmax) > 0.5) || (v(dly_off) > 0.5)) ? 0.1 : 5.0

* Closed-loop voltage regulation + CSS frequency floor:
* Normal loop raises f_sw above f_min when Vout > 31.5V; CSS discharge pushes f_sw up to 255kHz
B_fmin_css f_css 0 V = 74k + 181k * (1.0 - min(1.0, max(0.0, v(css)/3.5)))
B_freg f_reg 0 V = 88k + 120k * max(0.0, (v(vout) - 31.40) / 1.5)
B_fsw fsw 0 V = max(v(f_css), v(f_reg))

* Averaged LLC tank envelope: at fsw=88kHz delivers 27A @ 31.5V (V_eq=32.8V, Z=0.048 ohm); during overload drops Vout and drives ISEN > 0.8V
B_isec isec 0 V = (v(gate_en) > 0.5) ? max(0.0, (32.8 * (88k / max(74k, v(fsw))) - v(vout)) / max(0.045, 0.048 * (max(74k, v(fsw))/88k))) : 0.0
Cout vout 0 2100u IC=31.5
B_iout 0 vout I = v(isec)
B_isen isen 0 V = min(5.1, (v(gate_en) > 0.5) ? (0.068 * (min(85.0, v(isec))/4.6 + 2.2)) : 0.0)

.tran 20u {t_end_ms}m UIC
.end
"""
    vecs = runner.run_cir(cir, ["time", "vout", "isen", "delay", "css", "gate_en", "pfc_stop", "fsw"])
    t_ms = vecs["time"] * 1e3
    vout = vecs["vout"]
    isen = vecs["isen"]
    dly = vecs["delay"]
    gen = vecs["gate_en"]
    pfc = vecs["pfc_stop"]
    fsw = vecs["fsw"]

    # Analyze milestones
    idx_trip1 = np.where((t_ms >= 2.0) & (isen >= 0.80))[0]
    idx_dly2 = np.where((t_ms >= 2.0) & (dly >= 2.05))[0]
    idx_off = np.where((t_ms >= 2.0) & (gen < 0.5))[0]
    t_off_start = float(t_ms[idx_off[0]]) if len(idx_off) > 0 else None
    t_restart = None
    if t_off_start is not None:
        idx_res = np.where((t_ms > t_off_start + 0.1) & (gen > 0.5))[0]
        if len(idx_res) > 0:
            t_restart = float(t_ms[idx_res[0]])
    # Check recovery after fault_clear_ms
    post_mask = t_ms > (t_end_ms - 5.0)
    vout_recovered = float(vout[post_mask].mean())
    return {
        "r308_ohm": r_delay_ohm,
        "fault_clear_ms": fault_clear_ms,
        "t_end_ms": t_end_ms,
        "isen_peak_V": round(float(isen.max()), 3),
        "t_first_isen_0p8V_ms": round(float(t_ms[idx_trip1[0]]), 3) if len(idx_trip1) > 0 else None,
        "t_delay_2p05V_pfc_stop_ms": round(float(t_ms[idx_dly2[0]]), 3) if len(idx_dly2) > 0 else None,
        "t_delay_3p50V_gate_off_ms": round(t_off_start, 3) if t_off_start is not None else None,
        "t_hiccup_restart_ms": round(t_restart, 3) if t_restart is not None else None,
        "hiccup_off_duration_ms": round(t_restart - t_off_start, 3) if (t_off_start and t_restart) else None,
        "fsw_max_kHz": round(float(fsw.max() / 1e3), 1),
        "pfc_stop_pulled_low": bool((pfc < 0.5).any()),
        "vout_recovered_after_fault_clear_V": round(vout_recovered, 3),
        "auto_recovered": bool(28.0 <= vout_recovered <= 33.5),
        "hiccup_cycle_verified": bool(
            (len(idx_dly2) > 0)
            and (t_off_start is not None)
            and (t_restart is not None)
            and bool((pfc < 0.5).any())
            and (28.0 <= vout_recovered <= 33.5)
        ),
    }


def build_case_b_hard_short_latch(runner: NgSpiceRunner, lm_uH: float) -> dict:
    """
    工况 B：开关周期级真实谐振腔硬短路 + L6599A 二级锁死 (ISEN > 1.50 V, 350 ns 关断延时)。
    验证 Lm = 133 / 140 / 147 uH 全部在短路发生后立即锁死关断、电流归零，且不过压击穿 ZD301=5.1V。
    """
    lp_uH, k = lm_to_lp_and_k(lm_uH)
    fsw = 88e3
    per = 1.0 / fsw
    pw = per * 0.5 - 280e-9
    cir = f"""* B4 Case B: Cycle-level Resonant Tank Hard Short + L6599A 1.5V Latch-Off (Lm={lm_uH}uH)
.options reltol=1e-3 abstol=1e-9 vntol=1e-5 method=gear
Vbus vbus 0 397.0
Vvcc vcc 0 15.0

* Raw 88 kHz complementary gate drives
Vhs_raw g_hs_r 0 PULSE(0 12 0 25n 25n {pw:.9e} {per:.9e})
Vls_raw g_ls_r 0 PULSE(0 12 {pw+280e-9:.9e} 25n 25n {pw:.9e} {per:.9e})

* L6599A Level-2 ISEN > 1.50 V latch with 250ns LEB + 350ns propagation delay
* Short-circuit applied at t=150 us
Vshort_ctrl s_ctrl 0 PWL(0 0 149.9u 0 150.0u 5 500u 5)
S_short vout 0 s_ctrl 0 SW_HARD_SHORT
.model SW_HARD_SHORT SW(Ron=0.05 Roff=1e6 Vt=2.5 Vh=0.2)

* 350ns RC delay filter modeling td(H-L)=300..400ns after ISEN > 1.50V
B_comp2 cmp2_raw 0 V = (v(isen) > 1.50) ? 1.0 : 0.0
R_td cmp2_raw cmp2_del 350
C_td cmp2_del 0 1n IC=0

* Latch: sets when cmp2_del > 0.63V (t ~ 350ns after ISEN > 1.5V); stays latched while v(vcc) > 8.0V
C_lat latch 0 100p IC=0
B_lat 0 latch I = (v(vcc) < 8.0) ? (-v(latch)/10n) : (((v(cmp2_del) > 0.63) || (v(latch) > 0.5)) ? ((1.0 - v(latch))/10n) : (-v(latch)/10n))

B_ghs g_hs hb V = (v(latch) < 0.5) ? v(g_hs_r) : 0.0
B_gls g_ls 0 V = (v(latch) < 0.5) ? v(g_ls_r) : 0.0
B_pfc pfc_stop 0 V = (v(latch) < 0.5) ? 5.0 : 0.1

S_hs vbus hb g_hs hb SW_PRI
S_ls hb 0 g_ls 0 SW_PRI
D_hs hb vbus D_BODY
D_ls 0 hb D_BODY
C_hb hb 0 360p IC=198.5
.model SW_PRI SW(Ron=89m Roff=1e7 Vt=4.0 Vh=0.5)
.model D_BODY D(IS=1e-7 N=1.5 RS=80m)
.model D1N4148 D(IS=2.52e-9 RS=0.568 N=1.752 BV=100 IBV=100u)
.model DZ5V1 D(IS=1e-9 N=1.5 RS=2.0 BV=5.1 IBV=5m)

L301 hb n_lr 21u IC=0
Rlr n_lr n_tp 42m
V_ipri n_tp n_tp2 0
Lp n_tp2 n_cr {lp_uH:.4f}u IC=0
Cr n_cr 0 99n IC=198.5

* Exact schematic ISEN network: C311=1nF -> D304/D305 -> R316=6.8R -> R319=100R -> C312=1nF || ZD301=5.1V
C311 n_cr isen_raw 1n IC=198.5
D304 0 isen_raw D1N4148
D305 isen_raw isen_sense D1N4148
R316 isen_sense 0 6.8
R319 isen_sense isen 100.0
C312 isen 0 1n IC=0
Dzd301 0 isen DZ5V1

Ls1 vout s1_n 3.590027701u IC=0
Ls2 s2_n vout 3.590027701u IC=0
K_p1 Lp Ls1 {k:.6f}
K_p2 Lp Ls2 {k:.6f}
K_12 Ls1 Ls2 0.996000
Rs1 s1_n sr_d1 1.4m
Rs2 s2_n sr_d2 1.4m
B_sr1 0 sr_d1 I = (v(sr_d1) < 0) ? (-v(sr_d1) / 3.5m) : 0
B_sr2 0 sr_d2 I = (v(sr_d2) < 0) ? (-v(sr_d2) / 3.5m) : 0
C_oss_sr1 sr_d1 0 1500p
C_oss_sr2 sr_d2 0 1500p
Cout vout 0 500u IC=31.5
Rload vout 0 1.1667
.tran 20n 320u UIC
.end
"""
    vecs = runner.run_cir(cir, ["time", "isen", "latch", "pfc_stop", "vout", "v_ipri#branch"])
    t_us = vecs["time"] * 1e6
    isen = vecs["isen"]
    latch = vecs["latch"]
    pfc = vecs["pfc_stop"]
    ipri = vecs["v_ipri#branch"]

    pre_mask = (t_us >= 80.0) & (t_us < 149.0)
    post_mask = t_us >= 150.0
    end_mask = t_us >= 280.0

    idx_lat = np.where((t_us >= 150.0) & (latch > 0.5))[0]
    t_latch_us = float(t_us[idx_lat[0]]) if len(idx_lat) > 0 else None

    return {
        "lm_uH": lm_uH,
        "pre_short_isen_pk_V": round(float(isen[pre_mask].max()), 3),
        "pre_short_ipri_pk_A": round(float(np.abs(ipri[pre_mask]).max()), 3),
        "short_injected_at_us": 150.0,
        "latch_triggered": t_latch_us is not None,
        "t_latch_trip_us": round(t_latch_us, 3) if t_latch_us is not None else None,
        "latch_delay_from_short_us": round(t_latch_us - 150.0, 3) if t_latch_us is not None else None,
        "isen_peak_during_short_V": round(float(isen[post_mask].max()), 3),
        "zd301_clamped_under_5p5V": bool(isen.max() <= 5.5),
        "ipri_peak_before_latch_A": round(float(np.abs(ipri[post_mask]).max()), 3),
        "ipri_tail_after_latch_A": round(float(np.abs(ipri[end_mask]).max()), 4),
        "pfc_stop_asserted_low": bool(pfc[-1] < 0.5),
        "pass": bool((t_latch_us is not None) and (float(np.abs(ipri[end_mask]).max()) < 0.05) and (pfc[-1] < 0.5) and (isen.max() <= 5.5)),
    }


def build_case_c_power_cycle_recovery(runner: NgSpiceRunner) -> dict:
    """
    工况 C：硬短路锁死 -> 断电使 VCC 跌破 UVLO (<8.0 V) 解锁 -> 解除短路后重新上电软启动恢复 31.5 V 稳态。
    """
    cir = """* B4 Case C: Hard Short Latch -> AC Power Cycle (VCC < UVLO 8.0V) -> Soft-Start Recovery
.options reltol=2e-3 abstol=1e-7 vntol=1e-4 method=gear maxord=2
Vbus vbus 0 PWL(0 390 15m 390 25m 0 35m 0 40m 390 80m 390)
* VCC_PRI_15V powered via LNK305 + C_vcc (~330uF); drops below 8.0V during AC off (15-35ms), recovers >10.7V after 40ms
Vvcc vcc 0 PWL(0 15.0 15m 15.0 25m 6.5 35m 6.5 42m 15.0 80m 15.0)

* Hard short from 3ms to 28ms (cleared before restart at 35ms)
Vshort_ctrl s_ctrl 0 PWL(0 0 2.99m 0 3.00m 5 27.99m 5 28.00m 0)
Rload_base vout 0 1.17
S_ovl vout 0 s_ctrl 0 SW_SHORT
.model SW_SHORT SW(Ron=0.05 Roff=1e6 Vt=2.5 Vh=0.2)

* UVLO hysteresis on VCC: ON > 10.7V, OFF < 8.0V
C_uvlo uvlo_ok 0 100p IC=1
B_uvlo 0 uvlo_ok I = ((v(vcc) > 10.7) || ((v(uvlo_ok) > 0.5) && (v(vcc) > 8.0))) ? ((1.0 - v(uvlo_ok))/1u) : (-v(uvlo_ok)/1u)

* Level-2 Latch: sets when ISEN > 1.50V (during hard short), resets ONLY when uvlo_ok < 0.5 (VCC < 8.0V)
C_lat latch 0 100p IC=0
B_lat 0 latch I = (v(uvlo_ok) < 0.5) ? (-v(latch)/1u) : (((v(isen) > 1.50) || (v(latch) > 0.5)) ? ((1.0 - v(latch))/1u) : (-v(latch)/1u))

B_gen gate_en 0 V = ((v(uvlo_ok) > 0.5) && (v(latch) < 0.5)) ? 1.0 : 0.0
B_pfc pfc_stop 0 V = (v(latch) < 0.5) ? 5.0 : 0.1

* Soft-start CSS (1uF, 2.4k): discharged whenever gate_en=0
C_css css 0 1u IC=3.5
B_css 0 css I = (v(gate_en) < 0.5) ? (-v(css)/300.0) : ((3.5 - v(css))/2.4k)
B_fmin_css f_css 0 V = 74k + 181k * (1.0 - min(1.0, max(0.0, v(css)/3.5)))
B_freg f_reg 0 V = 88k + 120k * max(0.0, (v(vout) - 31.40) / 1.5)
B_fsw fsw 0 V = max(v(f_css), v(f_reg))

B_isec isec 0 V = (v(gate_en) > 0.5) ? max(0.0, (32.8 * (88k / max(74k, v(fsw))) - v(vout)) / max(0.045, 0.048 * (max(74k, v(fsw))/88k))) : 0.0
Cout vout 0 2100u IC=31.5
B_iout 0 vout I = v(isec)
B_isen isen 0 V = min(5.1, (v(gate_en) > 0.5) ? (0.068 * (min(85.0, v(isec))/4.6 + 2.2)) : 0.0)

.tran 20u 80m UIC
.end
"""
    vecs = runner.run_cir(cir, ["time", "vout", "vcc", "uvlo_ok", "latch", "gate_en", "isen", "pfc_stop"])
    t_ms = vecs["time"] * 1e3
    vout = vecs["vout"]
    latch = vecs["latch"]
    gen = vecs["gate_en"]
    uvlo = vecs["uvlo_ok"]

    latched_during_fault = bool((latch[(t_ms >= 3.0) & (t_ms <= 15.0)] > 0.5).any())
    stayed_latched_until_uvlo = bool((latch[(t_ms >= 3.5) & (t_ms <= 15.0)] > 0.5).all())
    gate_disabled_until_uvlo = bool((gen[(t_ms >= 3.5) & (t_ms <= 20.0)] < 0.5).all())
    latch_cleared_at_uvlo = bool((latch[(t_ms >= 30.0) & (t_ms <= 35.0)] < 0.5).all())
    vout_final = float(vout[t_ms >= 75.0].mean())
    return {
        "latched_during_short_at_3ms": latched_during_fault,
        "stayed_latched_before_power_cycle": stayed_latched_until_uvlo,
        "gate_disabled_before_power_cycle": gate_disabled_until_uvlo,
        "latch_cleared_when_vcc_below_8V": latch_cleared_at_uvlo,
        "vout_after_power_cycle_recovery_V": round(vout_final, 3),
        "recovered_cleanly": bool(30.0 <= vout_final <= 33.0),
        "pass": bool(latched_during_fault and stayed_latched_until_uvlo and gate_disabled_until_uvlo and latch_cleared_at_uvlo and (30.0 <= vout_final <= 33.0)),
    }


def main():
    runner = NgSpiceRunner()
    case_a_100k = build_case_a_soft_overload_hiccup(runner, 100e3, 50.0, 100.0)
    case_a_1m = build_case_a_soft_overload_hiccup(runner, 1e6, 220.0, 320.0)
    case_b_sweep = [build_case_b_hard_short_latch(runner, lm) for lm in (133.0, 140.0, 147.0)]
    case_c = build_case_c_power_cycle_recovery(runner)

    summary = {
        "standard_reference": "ST L6599A Datasheet (DocID15308 Rev 8, Table 2 / Table 5 / Section 7.4)",
        "case_a_soft_overload_hiccup_and_auto_recovery": {
            "as_built_R308_100k": case_a_100k,
            "recommended_comparison_R308_1M": case_a_1m,
            "note": "R308=100k/C308=100nF 下打嗝离线约 23.6 ms，连续软过载占空比偏高但可正常触发关断并自恢复；硬短路 (>1.5V) 则直接走工况 B 二级锁死。",
        },
        "case_b_hard_short_level2_latch_lm_sweep": case_b_sweep,
        "case_c_hard_short_power_cycle_recovery": case_c,
        "overall_closedloop_behavioral_pass": (
            case_a_100k["hiccup_cycle_verified"]
            and case_a_1m["hiccup_cycle_verified"]
            and all(x["pass"] for x in case_b_sweep)
            and case_c["pass"]
        ),
        "hardware_prototype_gates_remaining": [
            "实测初级 ISEN 尖峰与前沿消隐 tLEB=250ns 抗误触发裕量",
            "实测 Q301/Q302 在硬短路锁死脉冲下的真实 Vds 过冲与 SOA 安全余量",
            "实测连续软短路/过载下以当前 R308=100k 打嗝周期的热平衡（如过热可改 R308=1M 延长休眠）",
            "实测硬短路锁死后拔插 AC 电源 10 次重复性解锁恢复",
        ],
    }
    out_file = OUT_DIR / "b4_short_circuit_closedloop_summary.json"
    out_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
