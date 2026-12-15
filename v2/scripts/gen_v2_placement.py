import json
import math
import pathlib

NETLIST_JSON = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_schematic_netlist.json")
OUT_PLAN = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_placement_plan.json")

# True pad + silkscreen union bounding boxes (mm, at rot=0) extracted from PCB2.epcb2
FP_BOUNDS = {
    "CAP-TH_BD10.0-P5.00-D0.6-FD_2": (-5.00, 5.08, -5.00, 5.00),
    "CAP-TH_BD12.5-P5.00-D0.6-FD":   (-6.25, 6.25, -6.25, 6.25),
    "C1210":                         (-2.56, 2.56, -1.58, 1.58),
    "C0805":                         (-1.96, 1.96, -0.90, 0.90),
    "R0805":                         (-1.76, 1.76, -0.92, 0.92),
    "R2512":                         (-3.94, 3.94, -1.96, 1.96),
    "FUSE-SMD_L6.1-W2.7":            (-4.06, 4.06, -1.78, 1.78),
    "F2410":                         (-4.06, 4.06, -1.80, 1.80),
    "FUSE-SMD_L12.1-W4.5":           (-7.75, 7.75, -2.80, 2.80),
    "SMC_L7.1-W6.2-LS8.1-FD":        (-5.11, 5.04, -3.11, 3.11),
    "SMC_L6.9-W5.9-LS8.0-RD":        (-5.04, 5.04, -3.11, 3.11),
    "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL": (-1.82, 1.54, -1.78, 1.69),
    "SOT-23-3_L2.9-W1.6-P1.90-LS2.8-BR": (-1.77, 1.77, -1.54, 1.54),
    "VSON-CLIP-8_L5.0-W6.0-P1.27-BL":    (-2.75, 2.60, -3.63, 3.50),
    "TDSON-8_L5.9-W5.2-P1.27-BL-1":      (-2.75, 2.66, -2.68, 4.46),
    "IND-SMD_L11.9-W11.0_APS1060":       (-5.46, 5.46, -5.97, 5.97),
    "IND-SMD_L13.8-W12.8":               (-7.64, 7.64, -6.40, 6.40),
    "IND-SMD_L6.0-W6.0":                 (-3.60, 3.60, -3.18, 3.18),
    "IND-SMD_L6.0-W6.0_SMNR6045":        (-3.85, 3.85, -3.20, 3.20),
    "QFN-32_L4.0-W4.0-P0.40-BL-EP2.8":   (-2.40, 2.40, -2.49, 2.40),
    "QFN-28_L4.0-W4.0-P0.40-BL-EP":      (-2.24, 2.24, -2.61, 2.24),
    "SO-8_L4.9-W3.9-P1.27-LS6.0-BL-EP":  (-2.50, 2.50, -3.80, 3.80),
    "ESOP-8_L4.9-W3.9-P1.27-LS6.0-BL-EP2.6": (-2.50, 2.50, -3.80, 3.80),
    "USB-C-SMD_USB4145-03-0070-C":       (-4.80, 4.80, -2.05, 2.05),
    "USB-A-TH_USB-125-W-CU-5A":          (-7.05, 7.05, -3.08, 4.45),
    "TH_2P-XT60PW-F":                    (-7.75, 7.75, -4.90, 12.52),
    "CONN-TH_B2B-PH-K-S":                (-3.00, 3.05, -1.70, 2.80),
    "CONN-SMD_5019":                     (-0.55, 0.55, -0.55, 0.55),
    "HDR-TH_1P-P2.54-V-M":               (-0.78, 0.78, -0.78, 0.78),
}

# Physical height (mm) above PCB top (Z=0) for 3D enclosure zone checks
FP_HEIGHT_MM = {
    "CAP-TH_BD10.0-P5.00-D0.6-FD_2": 13.0,
    "CAP-TH_BD12.5-P5.00-D0.6-FD":   26.0,
    "C1210":                         2.8,
    "C0805":                         1.5,
    "R0805":                         0.7,
    "R2512":                         0.8,
    "FUSE-SMD_L6.1-W2.7":            2.7,
    "F2410":                         2.7,
    "FUSE-SMD_L12.1-W4.5":           4.5,
    "SMC_L7.1-W6.2-LS8.1-FD":        2.6,
    "SMC_L6.9-W5.9-LS8.0-RD":        2.6,
    "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL": 1.3,
    "SOT-23-3_L2.9-W1.6-P1.90-LS2.8-BR": 1.3,
    "VSON-CLIP-8_L5.0-W6.0-P1.27-BL":    1.2,
    "TDSON-8_L5.9-W5.2-P1.27-BL-1":      1.2,
    "IND-SMD_L11.9-W11.0_APS1060":       10.0,
    "IND-SMD_L13.8-W12.8":               6.5,
    "IND-SMD_L6.0-W6.0":                 4.5,
    "IND-SMD_L6.0-W6.0_SMNR6045":        4.5,
    "QFN-32_L4.0-W4.0-P0.40-BL-EP2.8":   1.0,
    "QFN-28_L4.0-W4.0-P0.40-BL-EP":      1.0,
    "SO-8_L4.9-W3.9-P1.27-LS6.0-BL-EP":  1.75,
    "ESOP-8_L4.9-W3.9-P1.27-LS6.0-BL-EP2.6": 1.75,
    "USB-C-SMD_USB4145-03-0070-C":       7.46,
    "USB-A-TH_USB-125-W-CU-5A":          10.0,
    "TH_2P-XT60PW-F":                    8.4,
    "CONN-TH_B2B-PH-K-S":                11.5,
    "CONN-SMD_5019":                     0.2,
    "HDR-TH_1P-P2.54-V-M":               8.5,
}

CIRCULAR_CAPS = {
    "CAP-TH_BD10.0-P5.00-D0.6-FD_2": 5.0,
    "CAP-TH_BD12.5-P5.00-D0.6-FD":   6.25,
    "HDR-TH_1P-P2.54-V-M":           0.78,
}


def rot_bounds(fp_title: str, cx: float, cy: float, rot: int):
    x0, x1, y0, y1 = FP_BOUNDS[fp_title]
    rad = math.radians(rot)
    ca, sa = round(math.cos(rad)), round(math.sin(rad))
    corners = [(x0, y0), (x0, y1), (x1, y0), (x1, y1)]
    rc = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in corners]
    xs = [p[0] for p in rc]
    ys = [p[1] for p in rc]
    return (min(xs), max(xs), min(ys), max(ys))


def main():
    nl = json.loads(NETLIST_JSON.read_text(encoding="utf-8"))
    comps = nl["components"]
    lcsc_to_fp = {
        "C5444674": "QFN-32_L4.0-W4.0-P0.40-BL-EP2.8",
        "C406808":  "QFN-28_L4.0-W4.0-P0.40-BL-EP",
        "C477928":  "SO-8_L4.9-W3.9-P1.27-LS6.0-BL-EP",
        "C2873264": "ESOP-8_L4.9-W3.9-P1.27-LS6.0-BL-EP2.6",
        "C86513":   "VSON-CLIP-8_L5.0-W6.0-P1.27-BL",
        "C51908845":"TDSON-8_L5.9-W5.2-P1.27-BL-1",
        "C49261540":"IND-SMD_L11.9-W11.0_APS1060",
        "C20415555":"IND-SMD_L13.8-W12.8",
        "C285820":  "IND-SMD_L6.0-W6.0",
        "C135307":  "IND-SMD_L6.0-W6.0_SMNR6045",
        "C5815189": "USB-C-SMD_USB4145-03-0070-C",
        "C22394177":"USB-A-TH_USB-125-W-CU-5A",
        "C428722":  "TH_2P-XT60PW-F",
        "C131337":  "CONN-TH_B2B-PH-K-S",
        "C238131":  "CONN-SMD_5019",
        "C213443":  "HDR-TH_1P-P2.54-V-M",
        "C720195":  "FUSE-SMD_L12.1-W4.5",
        "C44479":   "FUSE-SMD_L6.1-W2.7",
        "C142876":  "FUSE-SMD_L6.1-W2.7",
        "C136374":  "F2410",
        "C136390":  "F2410",
        "C356786":  "SMC_L7.1-W6.2-LS8.1-FD",
        "C3039953": "SMC_L6.9-W5.9-LS8.0-RD",
        "C2687116": "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL",
        "C85381":   "SOT-23-3_L2.9-W1.6-P1.90-LS2.8-BR",
        "C323766":  "R2512",
        "C323768":  "R2512",
        "C500617":  "R2512",
        "C46550451":"CAP-TH_BD10.0-P5.00-D0.6-FD_2",
        "C407954":  "CAP-TH_BD12.5-P5.00-D0.6-FD",
        "C437638":  "CAP-TH_BD12.5-P5.00-D0.6-FD",
        "C77102":   "C1210",
        "C50767259":"C1210",
        "C6112656": "C1210",
        "C48986181":"C1210",
        "C2168048": "C1210",
        "C54157512":"C1210",
        "C49678":   "C0805",
        "C28323":   "C0805",
        "C17024":   "C0805",
        "C408142":  "C0805",
        "C106244":  "C0805",
        "C107116":  "C0805",
        "C62768":   "C0805",
        "C107146":  "C0805",
        "C107149":  "C0805",
        "C113831":  "C0805",
        "C114566":  "R0805",
        "C114563":  "R0805",
        "C114572":  "R0805",
        "C84376":   "R0805",
        "C273994":  "R0805",
        "C276305":  "R0805",
        "C114540":  "R0805",
        "C137568":  "R0805",
        "C17561":   "R0805",
        "C17557":   "R0805",
        "C95970":   "R0805",
        "C7497160": "R0805",
    }
    des_to_fp = {c["props"]["Designator"]: lcsc_to_fp[c["props"]["Supplier Part"]] for c in comps.values()}

    plan = {}

    def put(des, x_mm, y_mm, rot=0):
        assert des in des_to_fp, f"Unknown designator {des}"
        assert des not in plan, f"Duplicate placement {des}"
        plan[des] = {
            "x_mm": round(x_mm, 3),
            "y_mm": round(y_mm, 3),
            "rot": rot % 360,
            "layer": 1,
            "fp": des_to_fp[des],
        }

    # 1. LEFT INPUT & PROTECTION ZONE (X <= 17.45, leaving X=17.5..21.5mm clear N-S bus corridor)
    put("J1401", 12.40, 50.00, 90)     # FIXED: X_max=17.30, Y: 42.25..57.75
    put("F1401",  9.20, 62.00,  0)     # X: 1.45..16.95, Y: 59.20..64.80
    put("D1401",  6.80, 70.00, 180)    # rot=180 puts Pin1(K=BUS_32V_FUSED) EAST and Pin2(A=GND) WEST!
    put("R1401", 15.30, 68.50,  0)     # X: 13.54..17.06 (< 17.5)
    put("R1402", 15.30, 71.50,  0)     # X: 13.54..17.06 (< 17.5)
    put("C1404", 11.20, 81.00, 90)     # FIXED tall cap: Ø12.5 -> X: 4.95..17.45, Y: 74.75..87.25
    put("C1402", 11.50, 90.00,  0)     # X: 8.94..14.06, clears (4.5,95.5) R=4.0mm
    put("C1403", 11.50, 94.00,  0)     # X: 8.94..14.06, dist to (4.5,95.5)=4.44mm >= 4.0mm
    put("C1405", 11.20, 34.50, 90)     # FIXED tall cap: Ø12.5 -> X: 4.95..17.45, Y: 28.25..40.75

    # 2. BOTTOM-LEFT AUX 12V LM5163 CLUSTER (X <= 17.3 above Y=9; U701.FB side quiet, >=2.5mm from L701)
    put("J701",  11.80,  4.00,   0)    # FIXED: X: 8.80..14.85, Y: 2.30..6.80, clears (4.5,4.5) R=4.0
    put("U701",   7.80, 18.30, 180)    # X: 5.30..10.30, Y: 14.50..22.10; Pin5(FB)=(5.90,15.30), Pin8(SW)=(9.71,15.30)
    put("L701",  13.70, 11.00, 180)    # rot=180 puts Pin1(AUX_SW) WEST and Pin2(FAN_12V) EAST!
    put("C701",   8.40, 24.88,  90)    # X: 6.82..9.98, Y: 22.32..27.44; Pin1(VIN)=(8.40,23.36) -> 2.06mm to U701.2
    put("C702",  11.80, 24.88,  90)    # X: 10.22..13.38, Y: 22.32..27.44 (clears C701 by 0.24mm & C704 by 0.74mm)
    put("R701",   4.00, 24.40,  90)    # X: 3.08..4.92, Y: 22.64..26.16 (AUX_RON next to U701.4)
    put("C705",   8.60, 12.20,  90)    # X: 7.70..9.50, Y: 10.24..14.16 (AUX_BST/SW right below U701.7/8)
    put("C704",  14.60, 20.00,   0)    # X: 12.04..17.16, Y: 18.42..21.58 (clears L701 & X>=17.5)
    put("C703",  17.60,  4.90,  90)    # X: 16.02..19.18, Y: 2.34..7.46 (gap to L701 7.82 = 0.36mm!)
    # Quiet AUX_FB / AUX_RIPPLE cluster on U701.FB side (X_max <= 6.82 -> >= 3.28mm from L701 X_min=10.10!)
    put("R702",   5.90, 12.50,  90)    # X: 4.98..6.82, Y: 10.74..14.26; Pin2(FB)=(5.90,13.50)
    put("R703",   3.75, 12.50, 270)    # X: 2.83..4.67, Y: 10.74..14.26; Pin1(FB)=(3.75,13.50), gap to R702=0.31mm
    put("C707",   3.10, 15.40,   0)    # X: 1.14..5.06, Y: 14.50..16.30; Pin2(FB)=(4.10,15.40)
    put("C706",   3.10, 17.50,   0)    # X: 1.14..5.06, Y: 16.60..18.40
    put("R704",   3.10, 19.60,   0)    # X: 1.34..4.86, Y: 18.68..20.52

    # 3. BRANCH FUSE COLUMN (X = 22.00 mm, rot = 90 -> clears BUS_32V corridor & frees 1.20mm east)
    c_ys = [87.2, 74.1, 61.0, 47.9]    # 13.1mm pitch
    a_ys = [32.6, 15.6]                # 17.0mm pitch
    for fdes, yc in zip(["F801", "F901", "F1001", "F1101"], c_ys):
        put(fdes, 22.00, yc, 90)
    for fdes, yc in zip(["F1201", "F1301"], a_ys):
        put(fdes, 22.00, yc, 90)

    # 4. TYPE-C CHANNELS C1..C4 (Y = 87.2, 74.1, 61.0, 47.9, pitch = 13.10mm)
    #    4x 1x5P (2.54mm pitch) SW3566H Debug Header rows placed cleanly at top margin Y=96.35 below title silkscreen
    hdr_group_x0 = {4: 21.50, 3: 35.50, 2: 49.50, 1: 63.50}
    for k, yc in enumerate(c_ys, start=1):
        put(f"C{k}01", 29.05, yc, 0)              # X: 24.05..34.13 (gap to Fk01 23.80 = 0.25mm)
        put(f"C{k}16", 24.60, yc + 5.52,   0)     # X: 22.64..26.56, Y: +4.62..+6.42
        put(f"C{k}11", 24.60, yc - 5.52,   0)     # X: 22.64..26.56, Y: -6.42..-4.62 (VDD5)
        put(f"C{k}10", 33.80, yc + 5.52,   0)     # X: 31.84..35.76, Y: +4.62..+6.42 (VDD3V3)
        put(f"R{k}03", 33.80, yc - 5.52,   0)     # X: 32.04..35.56, Y: -6.44..-4.60 (COMP_RC)
        gx0 = hdr_group_x0[k]
        for j_tp in range(5):
            put(f"TP{k}0{j_tp+1}", round(gx0 + 2.54 * j_tp, 2), 96.35, 0)
        # Tight Ck13 & Ck15 vertically between Ck01 (34.13) and Uk01 (36.41)
        put(f"C{k}13", 35.25, yc + 2.15,  90)     # X: 34.35..36.15, Y: +0.19..+4.11
        put(f"C{k}15", 35.25, yc - 2.15,  90)     # X: 34.35..36.15, Y: -4.11..-0.19
        # Controller & Input Bulk MLCCs Ck03/Ck04 right next to Qk01/Qk02 (<= 2.5mm hot-loop!)
        put(f"U{k}01", 38.90, yc, 270)            # X: 36.41..41.30, Y: -2.40..+2.40
        put(f"C{k}03", 38.92, yc + 4.85,   0)     # X: 36.36..41.48, Y: +3.27..+6.43
        put(f"C{k}04", 38.92, yc - 4.85, 180)     # X: 36.36..41.48, Y: -6.43..-3.27
        # Decoupling VIN (Ck05) & BST (Ck12) tight against Uk01 & Qk01/Qk02
        put(f"C{k}05", 42.65, yc + 2.25,  90)     # X: 41.75..43.55, Y: +0.29..+4.21
        put(f"C{k}12", 42.65, yc - 2.25, 270)     # X: 41.75..43.55, Y: -4.21..-0.29
        # Power MOSFETs shifted -2.15mm west (49.55 -> 47.40) to open 2.36mm SW/thermal pocket
        put(f"Q{k}01", 47.40, yc - 3.10,  90)     # X: 43.90..51.03, Y: -5.85..-0.50
        put(f"Q{k}02", 47.40, yc + 3.10, 270)     # X: 43.90..51.03, Y: +0.50..+5.85
        # SW-GND RC Snubber (yc-1.95..yc+2.00) leaves Y=yc+3.45 (upper SW) & Y=yc-4.95 (lower SW) clear!
        put(f"R{k}05", 52.21, yc + 2.00, 270)     # X: 51.29..53.13, Y: +0.24..+3.76 (Pin1 SW=+3.00, Pin2 SNUB=+1.00)
        put(f"C{k}23", 52.21, yc - 1.95, 270)     # X: 51.31..53.11, Y: -3.91..+0.01 (Pin1 SNUB=-0.95, Pin2 GND=-2.95)
        put(f"RT{k}01",67.00, yc - 6.55,   0)     # Inter-channel pocket between Lk01 & Ck06/Ck+1_06 (hotspot thermal path)
        # Inductor & Output Bulk Cap (strictly inside X_body in [22.2, 81.8])
        put(f"L{k}01", 58.85, yc, 0)              # X: 53.39..64.31, Y: -5.97..+5.97
        put(f"C{k}06", 69.55, yc, 0)              # X: 64.55..74.63 (<< 81.80!)
        # Output MLCCs & R2512 sense resistor
        put(f"C{k}07", 76.35, yc + 3.20,  90)     # X: 74.77..77.93, Y: +0.64..+5.76
        put(f"C{k}08", 76.35, yc - 3.20,  90)     # X: 74.77..77.93, Y: -5.76..-0.64
        put(f"C{k}09", 80.10, yc + 4.80,   0)     # X: 78.14..82.06, Y: +3.90..+5.70
        put(f"R{k}01", 80.10, yc - 1.20,  90)     # X: 78.14..82.06, Y: -5.14..+2.74
        # Low-profile output stage (X = 82.3..97.8, H <= 3.5mm)
        put(f"Q{k}03", 85.85, yc + 4.00, 180)     # X: 83.19..88.60, Y: -0.46..+6.68 (clears Rk04 & Ck18)
        put(f"R{k}04", 84.30, yc - 1.75,   0)     # X: 82.54..86.06, Y: -2.67..-0.83 (gap to Qk03=0.37mm)
        put(f"C{k}21", 84.30, yc - 3.85,   0)     # X: 82.34..86.26, Y: -4.75..-2.95 (gap to Rk04=0.28mm)
        put(f"C{k}17", 88.50, yc - 3.45,   0)     # X: 86.54..90.46, Y: -4.35..-2.55 (gap to Ck21=0.28mm)
        put(f"C{k}18", 89.80, yc + 4.40,  90)     # X: 88.90..90.70, Y: +2.44..+6.36 (gap to Qk03=0.24mm, k=1 dist to M3=5.18mm)
        put(f"D{k}01", 92.50, yc - 4.45,  90)     # X: 90.81..94.28, Y: -6.27..-2.91
        put(f"D{k}02", 96.20, yc - 4.45,  90)     # X: 94.66..97.74, Y: -6.22..-2.68
        put(f"J{k}01", 94.30, yc, 0)              # FIXED USB-C

    # 5. TYPE-A CHANNELS A1..A2 (k=5,6, Y = 32.6, 15.6, pitch = 17.0mm -> yc ± 8.3mm clear!)
    for k, yc in zip([5, 6], a_ys):
        put(f"C{k}01", 29.05, yc, 0)              # X: 24.05..34.13
        put(f"C{k}15", 33.80, yc + 6.95,   0)     # COMP
        put(f"R{k}03", 33.80, yc - 6.95,   0)     # COMP_RC
        put(f"C{k}16", 27.00, yc + 6.95,   0)     # COMP
        put(f"C{k}10", 27.00, yc - 6.95,   0)     # VDD
        put(f"C{k}13", 35.15, yc + 2.15,  90)     # CSPA/CSNA
        put(f"C{k}11", 35.15, yc - 2.15,  90)     # VDRV
        put(f"U{k}01", 39.10, yc, 270)            # X: 36.49..41.34, Y: -2.24..+2.24
        put(f"C{k}03", 38.92, yc + 4.85,   0)     # X: 36.36..41.48
        put(f"C{k}04", 38.92, yc - 4.85, 180)     # X: 36.36..41.48
        put(f"C{k}05", 42.65, yc + 2.25,  90)     # X: 41.75..43.55
        put(f"C{k}12", 42.65, yc - 2.25, 270)     # X: 41.75..43.55
        put(f"R{k}07", 39.10, yc + 7.60,   0)     # VBUSA 220R near U{k}01.11 (Y_min=6.68, clears Ck03 6.43)
        put(f"R{k}06", 43.20, yc - 7.60,   0)     # BST 2.2R near C{k}12 (Y_max=-6.68, clears Ck04 -6.43)
        put(f"Q{k}01", 47.40, yc - 3.10,  90)     # X: 43.90..51.03, Y: -5.85..-0.50
        put(f"Q{k}02", 47.40, yc + 3.10, 270)     # X: 43.90..51.03, Y: +0.50..+5.85
        put(f"R{k}04", 47.40, yc - 7.35,   0)     # 2k NTC series right next to RT{k}01
        put(f"R{k}05", 52.27, yc + 2.00, 270)     # X: 51.35..53.19, Y: +0.24..+3.76
        put(f"C{k}23", 52.27, yc - 1.95, 270)     # X: 51.37..53.17, Y: -3.91..+0.01
        put(f"RT{k}01",51.40, yc - 7.50,   0)     # East of R{k}04 (47.4, yc-7.35), south of Q{k}01/L{k}01
        put(f"L{k}01", 61.15, yc, 0)              # X: 53.51..68.79, Y: -6.40..+6.40
        put(f"C{k}06", 74.15, yc, 0)              # X: 69.15..79.23 (<< 81.80!)
        put(f"C{k}07", 81.05, yc + 3.20,  90)     # X: 79.47..82.63, Y: +0.64..+5.76
        put(f"C{k}08", 81.05, yc - 3.20,  90)     # X: 79.47..82.63, Y: -5.76..-0.64
        put(f"C{k}09", 81.05, yc + 6.90,   0)     # X: 79.09..83.01, Y: +6.00..+7.80 (gap to Ck07=0.24mm)
        put(f"R{k}01", 84.85, yc - 2.00,  90)     # X: 82.89..86.81, Y: -5.94..+1.94 (gap to Ck07/08=0.26mm)
        put(f"C{k}22", 74.00, yc - 6.80,   0)     # X: 71.44..76.56, Y: -8.38..-5.22 (0.22mm clear of Ck06 circle)
        put(f"Q{k}04", 88.20, yc + 5.20,  90)     # X: 84.14..90.88, Y: +2.45..+7.86 (gap to Ck09=1.28, Rk01=0.51, Jk01 91.12=0.24!)
        put(f"D{k}01", 89.10, yc - 0.80,  90)     # X: 87.41..90.88, Y: -2.62..+0.74
        put(f"C{k}19", 89.10, yc - 5.50,  90)     # X: 87.52..90.68, Y: -8.06..-2.94
        put(f"J{k}01", 94.20, yc, 270)            # FIXED USB-A

    missing = set(des_to_fp.keys()) - set(plan.keys())
    extra = set(plan.keys()) - set(des_to_fp.keys())
    print(f"Planned: {len(plan)} / {len(des_to_fp)} components (missing={missing}, extra={extra})")
    assert not missing and not extra, f"Mismatch components: missing={missing}, extra={extra}"

    bounds = {}
    oob = []
    m3_hits = []
    height_violations = []
    m3_holes = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]
    fixed_conns = {"J1401", "J101", "J201", "J301", "J401", "J501", "J601", "J701"}

    for des, p in plan.items():
        x0, x1, y0, y1 = rot_bounds(p["fp"], p["x_mm"], p["y_mm"], p["rot"])
        bounds[des] = (x0, x1, y0, y1)
        if des not in fixed_conns:
            if x0 < 0.60 - 1e-6 or x1 > 99.40 + 1e-6 or y0 < 0.60 - 1e-6 or y1 > 99.40 + 1e-6:
                oob.append((des, round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2)))
        for mx, my in m3_holes:
            nx = max(x0, min(mx, x1))
            ny = max(y0, min(my, y1))
            dist = math.hypot(nx - mx, ny - my)
            if dist < 4.00 - 1e-6:
                m3_hits.append((des, (mx, my), round(dist, 3)))

        h = FP_HEIGHT_MM[p["fp"]]
        if (des.startswith("C") and des[1:] in ("101","106","201","206","301","306","401","406","501","506","601","606")) or (
            des in ("L101","L201","L301","L401","L501","L601")
        ):
            if x0 < 22.20 - 1e-6 or x1 > 81.80 + 1e-6:
                height_violations.append((des, "fan_zone_X_22.2_81.8", round(x0, 2), round(x1, 2), h))
        if des not in {"J101","J201","J301","J401","J501","J601"}:
            if x1 > 82.00 + 1e-6 and h > 3.50 + 1e-6:
                height_violations.append((des, "right_bezel_wall_H<=3.5", round(x0, 2), round(x1, 2), h))

    overlaps = []
    keys = sorted(plan.keys())
    for i in range(len(keys)):
        d1 = keys[i]
        p1 = plan[d1]
        b1 = bounds[d1]
        for j in range(i + 1, len(keys)):
            d2 = keys[j]
            p2 = plan[d2]
            b2 = bounds[d2]
            pad = 0.20 - 1e-6
            ox = min(b1[1], b2[1]) - max(b1[0], b2[0]) + pad
            oy = min(b1[3], b2[3]) - max(b1[2], b2[2]) + pad
            if ox > 0 and oy > 0:
                r1 = CIRCULAR_CAPS.get(p1["fp"])
                r2 = CIRCULAR_CAPS.get(p2["fp"])
                if r1 and r2:
                    if math.hypot(p1["x_mm"] - p2["x_mm"], p1["y_mm"] - p2["y_mm"]) >= r1 + r2 + pad:
                        continue
                elif r1:
                    nx = max(b2[0], min(p1["x_mm"], b2[1]))
                    ny = max(b2[2], min(p1["y_mm"], b2[3]))
                    if math.hypot(nx - p1["x_mm"], ny - p1["y_mm"]) >= r1 + pad:
                        continue
                elif r2:
                    nx = max(b1[0], min(p2["x_mm"], b1[1]))
                    ny = max(b1[2], min(p2["y_mm"], b1[3]))
                    if math.hypot(nx - p2["x_mm"], ny - p2["y_mm"]) >= r2 + pad:
                        continue
                overlaps.append((d1, d2, round(ox - pad, 3), round(oy - pad, 3)))

    print(f"OOB: {len(oob)} -> {oob}")
    print(f"M3 hits (<4.0mm): {len(m3_hits)} -> {m3_hits}")
    print(f"Height/Zone violations: {len(height_violations)} -> {height_violations}")
    print(f"Overlaps (<0.20mm clr): {len(overlaps)}")
    for o in overlaps:
        print("  OV:", o)

    assert len(oob) == 0, f"OOB detected: {oob}"
    assert len(m3_hits) == 0, f"M3 keepout violations: {m3_hits}"
    assert len(height_violations) == 0, f"Height/Zone violations: {height_violations}"
    assert len(overlaps) == 0, f"Overlaps detected: {overlaps}"

    OUT_PLAN.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {OUT_PLAN}")


if __name__ == "__main__":
    main()
