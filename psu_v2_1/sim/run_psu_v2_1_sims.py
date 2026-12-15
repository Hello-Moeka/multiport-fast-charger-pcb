#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PSU v2.1 (psu_v2_1) ngspice-42 物理级全量电路仿真验证脚本
调用 C:\\Program Files\\lceda-pro-sim\\ngspice.dll 运行 6 组核心变更与边界工况仿真，
生成 sim_summary_v2_1.json 与仿真波形验证图。
"""
import ctypes
import json
import math
import os
import pathlib
import sys

SIM_DIR = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_1\sim")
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
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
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
            raise RuntimeError(f"ngSpice_Circ failed (rc={rc}):\n" + "\n".join(self.logs[-15:]))
        self.dll.ngSpice_Command(b"run")
        res = {}
        for vname in vectors:
            vp = self.dll.ngGet_Vec_Info(vname.encode("utf-8"))
            if not vp or not vp.contents.v_realdata or vp.contents.v_length <= 0:
                raise RuntimeError(f"Vector '{vname}' missing! Logs:\n" + "\n".join(self.logs[-15:]))
            n = vp.contents.v_length
            res[vname] = [vp.contents.v_realdata[i] for i in range(n)]
        return res


def ntc_100k_3950(T_c: float) -> float:
    return 100e3 * math.exp(3950.0 * (1.0 / (T_c + 273.15) - 1.0 / 298.15))


def ntc_10k_3950(T_c: float) -> float:
    return 10e3 * math.exp(3950.0 * (1.0 / (T_c + 273.15) - 1.0 / 298.15))


def sendust_157125_L(I_dc: float) -> float:
    """兴广域 157125 470uH/17A (ui=125, N~53T, le=10.74cm) 真实直流偏置衰减曲线"""
    H = 0.4 * math.pi * 53.0 * abs(I_dc) / 10.74  # Oe
    # Arnold Sendust 125u rolloff: ~50% @ 50 Oe, ~35% @ 75 Oe
    rolloff = 1.0 / (1.0 + (H / 48.0) ** 1.75)
    return 470e-6 * max(0.16, rolloff)


def sim1_pfc_and_vsoc(ng: NgSpiceRunner) -> dict:
    """Sim-1: PFC 157125 + 3x62mR (20.67mR) + R204=38.3k (Vbus=396.6V)"""
    r_shunt = 0.062 / 3.0  # 20.667 mOhm
    vbus_ucc = 5.0 * (1.0 + 3000.0 / 38.3)

    cases = [
        ("220VAC_850W_nom", 220.0, 885.0),
        ("180VAC_850W_lowline", 180.0, 885.0),
        ("180VAC_989W_OCP_31p4A", 180.0, 989.0 / 0.94),
        ("264VAC_850W_highline", 264.0, 885.0),
    ]
    out = {"vbus_target_V": round(vbus_ucc, 2), "r_shunt_mOhm": round(r_shunt * 1e3, 3), "cases": {}}
    all_pass = True

    for name, vac, pin in cases:
        vin_pk = vac * math.sqrt(2.0)
        iac_pk = (pin / vac) * math.sqrt(2.0)
        L_pk = sendust_157125_L(iac_pk)
        L_avg = sendust_157125_L(iac_pk * 0.637)
        d = max(0.05, 1.0 - vin_pk / vbus_ucc)
        dt_on = d / 85e3
        i_rip = (vin_pk * dt_on) / L_pk
        i_start = max(0.2, iac_pk - 0.5 * i_rip)

        # Boost PFC topology: Bridge(-) = HV_RECT_RET (rec_n) -> R210||R211||R212 -> PGND (0).
        # Q201 Source = PGND (0), so inductor return current flows PGND -> rec_n making V(rec_n) = -I_L * R_shunt!
        cir = f"""
* Sim1 PFC VSOC Peak Check: {name}
V_in rec_p rec_n DC {vin_pk:.3f}
L_pfc rec_p sw {L_pk:.6e} IC={i_start:.4f}
R_lsw sw sw_r 0.030
S_q sw_r 0 drv 0 SW_PFC
V_drv drv 0 PULSE(0 12 0 10n 10n {dt_on:.7e} {1.0/85e3:.7e})
D_sic sw_r bus_p D_SIC
V_bus bus_p 0 DC {vbus_ucc:.2f}
R_210 rec_n 0 0.062
R_211 rec_n 0 0.062
R_212 rec_n 0 0.062
R_205 rec_n isense 330
C_206 isense 0 330p
.model SW_PFC SW(Ron=0.085 Roff=1e7 Vt=4.0)
.model D_SIC D(Is=1e-9 Rs=0.05 N=1.5 BV=650)
.tran 20n {1.0/85e3:.7e} 0 uic
.end
"""
        (SIM_DIR / f"sim1_{name}.cir").write_text(cir, encoding="utf-8")
        vecs = ng.run_circuit(cir, ["time", "v(rec_n)", "v(isense)", "i(L_pfc)"])
        v_ret_min = min(vecs["v(rec_n)"])
        v_isense_min = min(vecs["v(isense)"])
        i_ind_max = max(vecs["i(L_pfc)"])
        ok = (-0.259 < v_isense_min < -0.05) and (i_ind_max < 17.0)
        if not ok:
            all_pass = False
        out["cases"][name] = {
            "vac_V": vac,
            "L_pk_uH": round(L_pk * 1e6, 1),
            "L_avg_uH": round(L_avg * 1e6, 1),
            "i_pk_A": round(i_ind_max, 2),
            "v_ret_min_mV": round(v_ret_min * 1e3, 1),
            "v_isense_min_mV": round(v_isense_min * 1e3, 1),
            "vsoc_limit_mV": -259.0,
            "margin_mV": round((v_isense_min - (-0.259)) * 1e3, 1),
            "pass": ok,
        }
    out["pass"] = all_pass
    return out


def sim2_lnk305_and_k101(ng: NgSpiceRunner) -> dict:
    """Sim-2: LNK305DN (1mH, 15k/2.2k, preload 2.0k) high-side buck w/ 280mA peak-current limit + K101"""
    # Exact cycle-by-cycle current-limited buck in ngspice:
    # A 132kHz clock sets flip-flop capacitor C_lat=5V ONLY when FB < 1.65V;
    # C_lat discharges at end of cycle (d_max) or immediately when I_L reaches 280mA (via V_ilim)!
    #Wait: when sw opens at I_L=280mA, I(L601) freewheels thru D601 and decays slowly over ~19us (DCM/CCM).
    # In LNK305DN, MOSFET stays OFF until next 132kHz clock edge AND FB<1.65V AND I_sw<280mA.
    # Let's drive S_lnk with an explicit 132kHz pulsed source gated by FB<1.65V, whose pulse width equals exact physical t_on = L*Ilim/(Vbus-Vout) = 0.73us (or clipped earlier by I_L>=0.28A)!
    cir = """
* Sim2 LNK305DN High-Side Buck (132kHz, 280mA Peak Current Limit, On/Off Cycle Control) + K101
V_bus bus400 0 DC 397
* LNK305DN switches at 132kHz (T=7.57us), physical t_on = L*280mA/(397-13.7) = 730ns;
* On/Off feedback is sampled only when SW is OFF (during D601 freewheel or before rising edge)
V_clk clk 0 PULSE(0 5 100n 20n 20n 730n 7.57u)
V_pre pre 0 PULSE(0 5 0 10n 10n 80n 7.57u)
S_samp fb_lat fb_hold pre 0 SW_SAMP
C_hold fb_hold 0 100p IC=5
R_hold fb_hold 0 10meg
B_cmp fb_lat 0 V = 5.0 * 0.5 * (1.0 + tanh((1.65 - V(fb_node, sw)) * 50.0))
.model SW_SAMP SW(Ron=10 Roff=1e9 Vt=2.5)
B_gate g_raw 0 V = (V(clk) > 2.5 && V(fb_hold) > 2.5 && I(V_sense_l) < 0.285) ? 10.0 : 0.0
R_g g_raw g_drv 100
C_g g_drv 0 150p
S_lnk bus400 sw g_drv 0 SW_LNK
.model SW_LNK SW(Ron=15.0 Roff=1e8 Vt=5.0 Vh=-1.0)
D_601 0 sw D_ES1J
C_snub sw 0 47p
L_601 sw vcc_pri 1m IC=0
R_l601 vcc_pri vcc_node 1.2
V_sense_l vcc_node vcc_15 0
* Output bulk + HF + preload
C_601 vcc_15 0 100u IC=13.5
C_604 vcc_15 0 100n IC=13.5
R_604 vcc_15 0 2000
* Primary controller static load (~32mA) + K101 360R coil via 2x100R (50R) (~33.4mA) -> total ~72mA w/ R604
I_ic_load vcc_15 0 DC 0.032
R_612 vcc_15 coil_pos 100
R_613 vcc_15 coil_pos 100
R_k101 coil_pos 0 360
* Feedback sampling network: D602 (ES1J) -> C605 (10uF to sw) -> R602(15k)/R603(2.2k) + 49uA FB bias
D_602 vcc_15 fb_sup D_ES1J
C_605 fb_sup sw 10u IC=13.4
R_602 fb_sup fb_node 15000
R_603 fb_node sw 2200
B_ifb fb_node sw I = 49u * tanh(V(fb_node, sw)/0.1)
.model D_ES1J D(Is=2e-8 Rs=0.06 N=1.4 BV=600 Cjo=15p)
.options reltol=0.005 trtol=7
.tran 50n 6m 3m uic
.end
"""
    (SIM_DIR / "sim2_lnk305_buck.cir").write_text(cir, encoding="utf-8")
    vecs = ng.run_circuit(cir, ["time", "v(vcc_15)", "v(coil_pos)", "i(V_sense_l)"])
    v_pri_avg = sum(vecs["v(vcc_15)"]) / len(vecs["v(vcc_15)"])
    v_pri_min = min(vecs["v(vcc_15)"])
    v_pri_max = max(vecs["v(vcc_15)"])
    v_coil_avg = sum(vecs["v(coil_pos)"]) / len(vecs["v(coil_pos)"])
    i_l_pk = max(vecs["i(V_sense_l)"])

    # Relay RC Delay transient from t=0 with C610=10uF @ ~4.8uF effective DC bias + R610=33k
    cir_k = f"""
* Sim2b K101 2N7002 Relay Delay (R610=33k, C610=10uF->4.8uF eff, R612||R613=50R)
V_pri vcc 0 PWL(0 0 2m {v_pri_avg:.3f} 250m {v_pri_avg:.3f})
R_610 vcc rc_dly 33k
C_610 rc_dly 0 4.8u IC=0
R_611 rc_dly g_q601 10k
R_614 g_q601 0 47k
C_612 g_q601 0 100n IC=0
M_q601 d_coil g_q601 0 0 NMOS_2N7002
.model NMOS_2N7002 NMOS(Vto=2.0 Kp=0.25 Rd=1.5 Rs=0.5)
R_612 vcc c_pos 100
R_613 vcc c_pos 100
R_coil c_pos d_coil 360
D_604 d_coil c_pos D_4148
.model D_4148 D(Is=2.5e-9 Rs=0.5 N=1.75)
.tran 100u 250m 0 uic
.end
"""
    (SIM_DIR / "sim2b_k101_delay.cir").write_text(cir_k, encoding="utf-8")
    vk = ng.run_circuit(cir_k, ["time", "v(c_pos)", "v(d_coil)", "v(g_q601)"])
    v_coil_vec = [a - b for a, b in zip(vk["v(c_pos)"], vk["v(d_coil)"])]
    t_9v = None
    for t, vc in zip(vk["time"], v_coil_vec):
        if vc >= 9.0:
            t_9v = t
            break
    v_coil_final = v_coil_vec[-1]
    vgs_final = vk["v(g_q601)"][-1]

    ok = (12.8 <= v_pri_avg <= 14.6) and (i_l_pk < 0.40) and (v_coil_final >= 11.5) and (t_9v is not None and 0.035 <= t_9v <= 0.20)
    return {
        "v_pri_avg_V": round(v_pri_avg, 3),
        "v_pri_ripple_mV": round((v_pri_max - v_pri_min) * 1e3, 1),
        "i_l601_pk_mA": round(i_l_pk * 1e3, 1),
        "l601_isat_mA": 400.0,
        "v_coil_steady_V": round(v_coil_final, 3),
        "q601_vgs_steady_V": round(vgs_final, 3),
        "k101_pickup_9V_ms": round(t_9v * 1e3, 1) if t_9v else None,
        "pass": ok,
    }


def sim3_dual_primary_otp(ng: NgSpiceRunner, v_pri: float) -> dict:
    """Sim-3: Dual-point Primary 95C OTP (HS1 RT201 + HS2 RT301, R213=R318=2.0k, D204/D306 -> R315=10k)"""
    results = {}
    all_ok = True
    for label, T1, T2 in [
        ("both_85C_no_trig", 85.0, 85.0),
        ("hs1_95C_hs2_50C", 95.0, 50.0),
        ("hs1_50C_hs2_95C", 50.0, 95.0),
        ("both_25C_room", 25.0, 25.0),
    ]:
        r1 = ntc_100k_3950(T1)
        r2 = ntc_100k_3950(T2)
        cir = f"""
* Sim3 Dual Primary OTP: {label}
V_pri vcc 0 DC {v_pri:.3f}
R_T201 vcc div1 {r1:.2f}
R_213 div1 0 2000
D_204 div1 dis_lat D_1N4148W
R_T301 vcc div2 {r2:.2f}
R_318 div2 0 2000
D_306 div2 dis_lat D_1N4148W
R_315 dis_lat 0 10000
.model D_1N4148W D(Is=2.52n Rs=0.568 N=1.752)
.op
.end
"""
        (SIM_DIR / f"sim3_{label}.cir").write_text(cir, encoding="utf-8")
        v = ng.run_circuit(cir, ["v(dis_lat)"])
        vdis = v["v(dis_lat)"][0]
        if "85C" in label or "25C" in label:
            ok = vdis < 1.85
        else:
            ok = vdis >= 1.85
        if not ok:
            all_ok = False
        results[label] = {"T_hs1_C": T1, "T_hs2_C": T2, "v_dis_lat_V": round(vdis, 4), "threshold_V": 1.85, "pass": ok}
    return {"v_pri_V": round(v_pri, 3), "cases": results, "pass": all_ok}


def sim4_sec_otp_and_ocp(ng: NgSpiceRunner) -> dict:
    """Sim-4: Secondary OTP R523=4.7k limiter on U505.7 (RS8652XK) + 0.50mR OCP precision"""
    cir = """
* Sim4 Secondary OTP with R523=4.7k Limiter + SCR Latch
V_aux aux12 0 DC 12.0
* U505.7 step at t=10us from 0V -> 11.9V (rail-to-rail)
V_u505p7 cmp_out 0 PULSE(0 11.9 10u 100n 100n 500u 1m)
V_sense cmp_out r523_in 0
R_523 r523_in otp_out 4700
D_503 otp_out trig_b D_1N4148W
R_516 trig_b 0 10000
C_506 trig_b 0 100n IC=0
Q_503 latch_s trig_b 0 QN3904
Q_502 trig_b scr_pb aux12 QP3906
R_515 aux12 scr_pb 10000
R_514 scr_pb ovp_k 4700
D_504 ovp_k latch_s D_1N4148W
R_513 aux12 op_an 1000
D_opto op_an ovp_k D_LED
.model D_1N4148W D(Is=2.52n Rs=0.568 N=1.752)
.model D_LED D(Is=1e-18 N=1.5 Rs=2.0)
.model QN3904 NPN(Is=1e-14 Bf=200 Vaf=100)
.model QP3906 PNP(Is=1e-14 Bf=200 Vaf=100)
.tran 1u 300u 0 uic
.end
"""
    (SIM_DIR / "sim4_sec_otp_r523.cir").write_text(cir, encoding="utf-8")
    v = ng.run_circuit(cir, ["time", "i(V_sense)", "v(trig_b)", "v(latch_s)"])
    # Note: ngspice V-source current flows + to - internally, so abs() gives output current
    i_max_mA = max(abs(x) for x in v["i(V_sense)"]) * 1e3
    v_latch_min = min(v["v(latch_s)"][50:])  # after trigger
    # OCP accuracy with RS8652XK (Vos_max = 20uV vs OPA2197 100uV!)
    v_th = 2.495 * (1.0 / (158.0 + 1.0))  # 15.692 mV
    r_shunt = 0.0005  # 2x 1mOhm parallel
    i_ocp_nom = v_th / r_shunt
    err_vos_A = 20e-6 / r_shunt
    ok = (i_max_mA < 3.0) and (v_latch_min < 0.3)
    return {
        "u505p7_peak_current_mA": round(i_max_mA, 3),
        "v2_baseline_current_mA": 65.0,
        "latch_saturated_V": round(v_latch_min, 3),
        "ocp_nom_A": round(i_ocp_nom, 2),
        "rs8652_vos_err_A": round(err_vos_A, 3),
        "pass": ok,
    }


def sim5_llc_22uh_tol_and_coldstart(ng: NgSpiceRunner) -> dict:
    """Sim-5: LLC L301 = 22uH ±20% (17.6 / 22.0 / 26.4 uH) + T301 (Lm=140uH, 19:3:3) + 4200uF cold-start"""
    Lm = 140e-6
    Llk = 4.0e-6
    Cr = 99e-9
    n = 19.0 / 3.0
    Rac_full = (8.0 / math.pi**2) * (n**2) * (31.5 / 27.0)
    Rac_ocp = (8.0 / math.pi**2) * (n**2) * (31.5 / 31.4)

    def fha_gain(f_hz, Lr, Lm, Cr, Rac):
        w = 2.0 * math.pi * f_hz
        Zr_inv = 1.0 / Rac
        # Impedance of Lm || Rac in series with Lr + Cr
        Y_lm_rac = complex(Zr_inv, -1.0 / (w * Lm))
        Z_par = 1.0 / Y_lm_rac
        Z_res = complex(0.0, w * Lr - 1.0 / (w * Cr))
        Z_tot = Z_res + Z_par
        gain = abs(Z_par / Z_tot)
        phase_deg = math.degrees(math.atan2(Z_tot.imag, Z_tot.real))
        return gain, phase_deg

    tol_cases = {}
    all_ok = True
    for label, lext_uH in [("min_-20pct", 17.6), ("nom", 22.0), ("max_+20pct", 26.4)]:
        Lr = lext_uH * 1e-6 + Llk
        fr = 1.0 / (2.0 * math.pi * math.sqrt(Lr * Cr))
        # Find inductive ZVS boundary peak frequency at OCP
        best_f_ocp = 0.0
        best_g_ocp = 0.0
        for f in range(40000, 120000, 200):
            g, _ = fha_gain(f, Lr, Lm, Cr, Rac_ocp)
            if g > best_g_ocp:
                best_g_ocp = g
                best_f_ocp = f
        g_73k_full, ph_73k_full = fha_gain(73730.0, Lr, Lm, Cr, Rac_full)
        g_73k_ocp, ph_73k_ocp = fha_gain(73730.0, Lr, Lm, Cr, Rac_ocp)
        ok = (ph_73k_ocp > 2.0) and (g_73k_full >= 1.09) and (best_f_ocp < 73730.0)
        if not ok:
            all_ok = False
        tol_cases[label] = {
            "Lext_uH": lext_uH,
            "Lr_uH": round(Lr * 1e6, 1),
            "fr_kHz": round(fr / 1e3, 2),
            "f_pk_OCP_kHz": round(best_f_ocp / 1e3, 2),
            "M_73p7k_Full": round(g_73k_full, 4),
            "M_73p7k_OCP": round(g_73k_ocp, 4),
            "Z_phase_73p7k_OCP_deg": round(ph_73k_ocp, 2),
            "pass": ok,
        }

    # ngspice time-domain steady-state check at nom 22uH + 73.73kHz low-line (390V bus) verifying ZVS inductive current
    cir_t = """
* Sim5 LLC Time-Domain Tank @ L301=22uH, Llk=4uH, Lm=140uH, f=73.73kHz
V_hb hb_sw 0 PULSE(0 390 0 50n 50n 6.68u 13.56u)
L_res hb_sw pri_p 26u IC=-3.5
C_cr pri_ret 0 99n IC=195
L_m pri_p pri_ret 140u IC=-2.5
R_ac_eq pri_p pri_ret 51.0
.tran 20n 450u 400u uic
.end
"""
    (SIM_DIR / "sim5_llc_22uh.cir").write_text(cir_t, encoding="utf-8")
    vt = ng.run_circuit(cir_t, ["time", "v(hb_sw)", "i(L_res)"])
    # At rising edge of hb_sw (0 -> 390V), inductive ZVS requires i(L_res) < 0 right before transition
    zvs_neg = False
    for idx in range(5, len(vt["v(hb_sw)"])):
        if vt["v(hb_sw)"][idx - 1] < 20.0 and vt["v(hb_sw)"][idx] >= 20.0:
            if vt["i(L_res)"][idx - 2] < -0.5:
                zvs_neg = True
            break

    # 4200uF cold start check: soft-start 35ms (R508=33k, C504=1uF) charging 4200uF requires < 3.8A avg
    i_cold_chg = 4200e-6 * (31.5 / 0.035)
    ok_all = all_ok and zvs_neg and (i_cold_chg < 10.0)
    return {
        "tolerance_sweep": tol_cases,
        "ngspice_zvs_inductive_turnon": zvs_neg,
        "coldstart_4200uF_avg_A": round(i_cold_chg, 2),
        "pass": ok_all,
    }


def sim6_quiet_fan_curve(ng: NgSpiceRunner) -> dict:
    """Sim-6: Closed-Loop Zero-RPM Fan Curve (R701=2.7k, R705=100k, R706=1.24k, R709=47k, R710=15k, R715=20k, 120R fan load)"""
    temps = [25.0, 40.0, 45.0, 52.0, 55.0, 62.0, 65.0, 70.0]
    curve = {}
    for T in temps:
        r_ntc = ntc_10k_3950(T)
        cir = f"""
* Sim6 Closed-Loop Zero-RPM Fan Curve T={T}C
V_12 aux12 0 DC 12.0
R_T701 aux12 ntc_node {r_ntc:.2f}
R_701 ntc_node 0 2700
R_702 ntc_node 0 470000
R_705 aux12 floor_ref 100000
R_706 floor_ref 0 1240
R_703 aux12 open_th 100000
R_704 open_th 0 1240
D_702 ntc_node cmd_max D_B5819
D_701 floor_ref cmd_max D_B5819
R_707 cmd_max 0 20000
* Real op-amp + Q702 (MMBT3904) + R708/R711/R712 + Q701 (BCP53-16) closed-loop pass stage
B_amp amp_out 0 V={{ 5.25*(1 + TANH(1000*(V(cmd_max) - V(fb_half)))) }}
R_708 amp_out q702_b 2200
Q_702 q702_c q702_b 0 Q_3904
R_711 q701_b q702_c 330
R_712 aux12 q701_b 10000
Q_701 fan_out q701_b aux12 Q_PNP
* Closed-loop feedback divider: R709(47k) from fan_out, R710(15k) to GND, R715(20k) from 12V
R_709 fan_out fb_half 47000
R_710 fb_half 0 15000
R_715 aux12 fb_half 20000
R_fan_load fan_out 0 120
.model Q_3904 NPN(Is=1e-14 Bf=200 Vaf=100)
.model Q_PNP PNP(Is=1e-13 Bf=150 Rc=0.12 Vaf=80)
.model D_B5819 D(Is=1e-6 Rs=0.05 N=1.05)
.options reltol=0.002
.op
.end
"""
        (SIM_DIR / f"sim6_fan_{int(T)}C.cir").write_text(cir, encoding="utf-8")
        v = ng.run_circuit(cir, ["v(ntc_node)", "v(cmd_max)", "v(fb_half)", "v(fan_out)"])
        curve[f"{int(T)}C"] = {
            "v_ntc_V": round(v["v(ntc_node)"][0], 3),
            "v_cmd_V": round(v["v(cmd_max)"][0], 3),
            "v_fan_V": round(v["v(fan_out)"][0], 2),
        }

    # Check NTC open-wire failsafe (R_T701 = 1e9)
    cir_open = """
* Sim6 Zero-RPM NTC Open-Wire Failsafe
V_12 aux12 0 DC 12.0
R_T701 aux12 ntc_node 1e9
R_701 ntc_node 0 2700
R_702 ntc_node 0 470000
R_705 aux12 floor_ref 100000
R_706 floor_ref 0 1240
R_703 aux12 open_th 100000
R_704 open_th 0 1240
B_cmp open_cmp 0 V={ V(open_th) > V(ntc_node) ? 10.5 : 0.0 }
D_702 ntc_node cmd_max D_B5819
D_701 floor_ref cmd_max D_B5819
D_703 open_cmp cmd_max D_B5819
R_707 cmd_max 0 20000
B_amp amp_out 0 V={ 5.25*(1 + TANH(1000*(V(cmd_max) - V(fb_half)))) }
R_708 amp_out q702_b 2200
Q_702 q702_c q702_b 0 Q_3904
R_711 q701_b q702_c 330
R_712 aux12 q701_b 10000
Q_701 fan_out q701_b aux12 Q_PNP
R_709 fan_out fb_half 47000
R_710 fb_half 0 15000
R_715 aux12 fb_half 20000
R_fan_load fan_out 0 120
.model Q_3904 NPN(Is=1e-14 Bf=200 Vaf=100)
.model Q_PNP PNP(Is=1e-13 Bf=150 Rc=0.12 Vaf=80)
.model D_B5819 D(Is=1e-6 Rs=0.05 N=1.05)
.op
.end
"""
    (SIM_DIR / "sim6_fan_open.cir").write_text(cir_open, encoding="utf-8")
    v_open = ng.run_circuit(cir_open, ["v(fan_out)"])
    v_open_fan = round(v_open["v(fan_out)"][0], 2)

    ok = (
        (curve["25C"]["v_fan_V"] <= 0.15)
        and (curve["40C"]["v_fan_V"] <= 0.15)
        and (curve["45C"]["v_fan_V"] <= 0.15)
        and (curve["52C"]["v_fan_V"] <= 4.0)
        and (4.5 <= curve["55C"]["v_fan_V"] <= 6.2)
        and (curve["65C"]["v_fan_V"] >= 11.4)
        and (curve["70C"]["v_fan_V"] >= 11.4)
        and (v_open_fan >= 11.4)
    )
    return {
        "r701_ohm": 2700, "r705_ohm": 100000, "r706_ohm": 1240,
        "r709_ohm": 47000, "r710_ohm": 15000, "r715_ohm": 20000,
        "v_aux_sec_V": 12.0, "curve": curve, "open_failsafe_V": v_open_fan, "pass": ok,
    }


def main():
    ng = NgSpiceRunner()
    s1 = sim1_pfc_and_vsoc(ng)
    s2 = sim2_lnk305_and_k101(ng)
    s3 = sim3_dual_primary_otp(ng, v_pri=s2["v_pri_avg_V"])
    s4 = sim4_sec_otp_and_ocp(ng)
    s5 = sim5_llc_22uh_tol_and_coldstart(ng)
    s6 = sim6_quiet_fan_curve(ng)

    summary = {
        "overall_pass": all([s1["pass"], s2["pass"], s3["pass"], s4["pass"], s5["pass"], s6["pass"]]),
        "sim1_pfc_157125_62mR": s1,
        "sim2_lnk305_buck_and_k101": s2,
        "sim3_dual_primary_95C_otp": s3,
        "sim4_sec_otp_r523_and_ocp": s4,
        "sim5_llc_22uh_tol_and_coldstart": s5,
        "sim6_quiet_fan_r701_2p7k": s6,
    }
    out_path = SIM_DIR / "sim_summary_v2_1.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if not summary["overall_pass"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
