import json, csv, pathlib

root = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计")

# 1. Check LM5164DDAR (U701) component values from v1 netlist
net = json.loads((root / "design" / "six_port_a_output_fixed.net.json").read_text(encoding="utf-8"))
u700 = {}
for c in net["components"].values():
    des = c["props"].get("Designator", "")
    if des.startswith(("U7", "R7", "C7", "L7", "J7", "R14")):
        u700[des] = {
            "val": c["props"].get("Value") or c["props"].get("Name"),
            "mpn": c["props"].get("Manufacturer Part"),
            "lcsc": c["props"].get("Supplier Part"),
            "pins": {k: v.get("net") for k, v in c.get("pinInfoMap", {}).items()},
        }

print("=== U701 & R1401/R1402 NET CONNECTIONS ===")
for k in sorted(u700):
    print(f"  {k:6s}: {u700[k]['mpn']:22s} ({u700[k]['lcsc']}) | pins={u700[k]['pins']}")

# 2. LM5164 calculations (TI SNVSAU4A datasheet: Vfb=1.2V, Ven_rising=1.5V, Ien_hys=11uA typ)
# Check which resistors are FB divider vs EN/UVLO vs RON
# Typical LM5164: Vout = 1.2 * (1 + R_top / R_bot)
# Given R701=60.4k, R702=453k, R703=49.9k, R704=220k:
print("\n=== LM5164 MATH CHECK ===")
print("  Vout (if R_top=453k, R_bot=49.9k):", round(1.2 * (1 + 453.0 / 49.9), 3), "V")
print("  Vout (if R_top=453k, R_bot=60.4k):", round(1.2 * (1 + 453.0 / 60.4), 3), "V")
# Let's check actual pin mapping printed above!

# 3. Main bleed resistors at 32V
v_in = 32.0
p_bleed = (v_in ** 2) / 20000.0
print(f"\n=== BLEED RESISTOR (R1401+R1402 = 10k+10k) at 32V ===")
print(f"  Total power = {p_bleed*1000:.2f} mW ({p_bleed*500:.2f} mW per 0805 resistor; 0805 rating = 125 mW)")

# 4. Fuse derating check (Littelfuse 0451008.MRL 8A vs 0451010.MRL 10A)
# At 31V min steady-state, 92% eff:
i_c140 = 140.0 / (31.0 * 0.92)
i_a100 = 100.0 / (31.0 * 0.92)
print(f"\n=== BRANCH FUSE THERMAL DERATING (0.75 * 0.85 = 0.6375 factor) ===")
print(f"  140W C-port steady input @31V,92%: {i_c140:.2f} A")
print(f"  100W A-port hardware budget @31V,92%: {i_a100:.2f} A")
print(f"  8A fuse (0451008.MRL) derated continuous max: {8*0.75*0.85:.2f} A (margin on C140W = {8*0.75*0.85 - i_c140:.2f} A)")
print(f"  10A fuse (0451010.MRL) derated continuous max: {10*0.75*0.85:.2f} A (margin on C140W = {10*0.75*0.85 - i_c140:.2f} A)")

# 5. Buck inductor calculations
# C1-C4: Vin=32V, Vout=28V/20V/16V/5V, Iout=5A, fsw=180kHz (min 160kHz), L=10uH (-20% = 8uH)
print(f"\n=== INDUCTOR RIPPLE & PEAK CHECK ===")
for label, vin, vout, iout, l_min_uH, f_min_kHz, dcr_mOhm, isat, irms in [
    ("C1-C4 AAPS1010M100F (worst Vin=33.6->16.8V)", 33.6, 16.8, 5.0, 8.0, 160.0, 13.8, 17.5, 15.5),
    ("C1-C4 AAPS1010M100F (28V/5A @32V)", 32.0, 28.0, 5.0, 8.0, 160.0, 13.8, 17.5, 15.5),
    ("A1-A2 FCH1365-220M (worst 33.6->16.8V/5A)", 33.6, 16.8, 5.0, 17.6, 110.0, 45.0, 10.0, 6.5),
    ("Fan LM5164 LVS606045L-330M-N (32->12V/1A)", 32.0, 12.0, 1.0, 26.4, 300.0, 170.0, 1.6, 1.6),
]:
    d = vout / vin
    dI = (vin - vout) * d / (l_min_uH * 1e-6 * f_min_kHz * 1e3)
    ipeak = iout + dI / 2.0
    irms_calc = (iout ** 2 + (dI ** 2) / 12.0) ** 0.5
    p_dcr = (irms_calc ** 2) * (dcr_mOhm * 1e-3)
    print(f"  {label}: dI_pp={dI:.2f}A, Ipeak={ipeak:.2f}A (Isat={isat}A), Irms={irms_calc:.2f}A (Irms_rate={irms}A), P_dcr={p_dcr:.2f}W")
