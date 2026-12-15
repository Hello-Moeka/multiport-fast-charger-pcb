import json
import csv
import pathlib
from collections import Counter

root = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计")
raw_text = (root / "v2" / "scripts" / "lcsc_audit_raw.json").read_text(encoding="utf-8")
json_line = next(l for l in raw_text.splitlines() if l.strip().startswith("{"))
data = json.loads(json_line)
val = data.get("value", {})

print("EDA ok:", data.get("ok"), "searchError:", val.get("searchError"))
print("\n=== BY LCSC CODE (31 items) ===")
for code, item in val.get("byCode", {}).items():
    if not item or "error" in item:
        print(f"  {code}: MISSING/ERROR -> {item}")
    else:
        op = item.get("otherProperty") or {}
        ds = op.get("Datasheet", "")
        print(
            f"  {code:10s} | name={item.get('name','')} | mpn={op.get('Manufacturer Part','')} "
            f"| fp={op.get('Supplier Footprint','')} | cls={op.get('JLCPCB Part Class','')} "
            f"| uuid={item.get('uuid','')[:8]} | ds={'YES' if ds else 'NO'}"
        )

print("\n=== BATCH SEARCH RESULTS ===")
for g in val.get("searchGroups", []):
    print(f"\n[WD: {g.get('wd')}] total={g.get('total')} returned={len(g.get('devices', []))}")
    for d in g.get("devices", [])[:6]:
        fp = (d.get("footprint") or {}).get("displayTitle")
        op = d.get("otherProperty") or {}
        print(
            f"  - {d.get('displayTitle','')} | sup={d.get('supplierId') or op.get('Supplier Part','')} "
            f"| mpn={d.get('manufacturerPart') or op.get('Manufacturer Part','')} "
            f"| fp={fp or op.get('Supplier Footprint','')} | cls={op.get('JLCPCB Part Class','')}"
        )

# Compute footprint area budget from v1 BOM + electrical_geometry_audit.json envelopes
bom_rows = list(csv.DictReader((root / "design" / "prototype_fused_bom.csv").open(encoding="utf-8-sig")))
print(f"\n=== SINGLE-SIDED AREA BUDGET (from {len(bom_rows)} v1 BOM parts) ===")

# Standard body+pad courtyard dimensions (mm) with nominal routing/solder margin
# Derived from real footprints in prototype_fused_bom.csv
COURTYARD_MM2 = {
    "CAP-TH_BD10.0-P5.00-D0.6-FD_2": 10.5 * 10.5,      # 110.25 (D10mm solid cap)
    "CAP-TH_BD12.5-P5.00-D0.6-FD": 13.0 * 13.0,        # 169.00 (D12.5mm electrolytic)
    "C1210": 4.2 * 3.2,                                # 13.44
    "C0805": 2.8 * 1.9,                                # 5.32
    "R0805": 2.8 * 1.9,                                # 5.32
    "R2512": 7.6 * 3.8,                                # 28.88
    "SMC_L7.1-W6.2-LS8.1-FD": 9.0 * 6.8,               # 61.20
    "FUSE-SMD_L6.1-W2.7": 7.4 * 3.4,                   # 25.16
    "FUSE-SMD_L12.1-W4.5": 14.0 * 5.4,                 # 75.60
    "USB-C-SMD_USB4145-03-0230-C": 9.8 * 7.2,          # 70.56 (9.0x6.5 body + pads)
    "USB-A-TH_USB-125-W-CU-5A": 14.5 * 6.5,            # 94.25 (vertical USB-A)
    "HDR-TH_2P-P2.54-V-M-1": 6.0 * 3.2,                # 19.20
    "HDR-TH_4P-P2.54-V-M": 11.0 * 3.2,                 # 35.20
    "XT60PW-F_2023V2_D2.9_SLOT1.9x0.8": 16.5 * 15.0,   # 247.50
    "IND-SMD_L11.3-W10.0_XAL1010-332ME": 12.2 * 10.8,  # 131.76
    "IND-SMD_L16.2-W15.2": 17.0 * 16.0,                # 272.00 (XAL1510-223MED)
    "IND-SMD_L13.8-W12.8": 14.6 * 13.6,                # 198.56 (FCH1365-220M)
    "IND-SMD_L12.0-W12.0_MSS1246": 13.0 * 13.0,        # 169.00
    "VSON-CLIP-8_L5.0-W6.0-P1.27-BL": 6.8 * 5.8,       # 39.44
    "QFN-32_L4.0-W4.0-P0.40-BL-EP2.8": 5.4 * 5.4,      # 29.16
    "QFN-28_L4.0-W4.0-P0.40-BL-EP": 5.4 * 5.4,         # 29.16
    "SO-8_L4.9-W3.9-P1.27-LS6.0-BL-EP": 6.8 * 5.6,     # 38.08
    "TH-2_103AT-2": 5.0 * 3.5,                         # 17.50
}

missing_fp = set()
total_v1_area = 0.0
for r in bom_rows:
    fp = r["footprint"]
    if fp not in COURTYARD_MM2:
        missing_fp.add(fp)
    total_v1_area += COURTYARD_MM2.get(fp, 0.0)

# Case B: Remove dead 2nd-port hardware per v2 Optimization 1 + shrink L701 per Optimization 2
# Dead parts in C1..C4 (SW3566H unused port 2):
#   Q104/204/304/404 (4x VSON-CLIP-8)
#   R102/202/302/402 (4x R2512 3mOhm)
#   R105/205/305/405 (4x R0805 510R)
#   C114/214/314/414 (4x C0805 10uF CSP2/CSN2)
#   C119/120/219/220/319/320/419/420 (8x C0805 330pF CC12/CC22)
#   C122/222/322/422 (4x C0805 1uF VBUS2)
# Dead parts in A1..A2 (SW3516H unused C port):
#   Q503/603 (2x VSON-CLIP-8)
#   R502/602 (2x R2512 5mOhm)
#   C514/614 (2x C0805 100nF CSPC/CSNC)
#   C517/518/617/618 (4x C0805 330pF CC1/CC2)
#   C520/521/620/621 (4x C1210 10uF) -- keep C519/619 & C522/622? Wait: v1 had 4x 1210 on A output; C519/619 at J501/601, C522/622 pre-MOS, C520/521/620/621 were unused C-port 1210 caps!
dead_designators = set()
for b in [100, 200, 300, 400]:
    dead_designators.update([f"Q{b+4}", f"R{b+2}", f"R{b+5}", f"C{b+14}", f"C{b+19}", f"C{b+20}", f"C{b+22}"])
for b in [500, 600]:
    dead_designators.update([f"Q{b+3}", f"R{b+2}", f"C{b+14}", f"C{b+17}", f"C{b+18}", f"C{b+20}", f"C{b+21}"])

kept_rows = [r for r in bom_rows if r["designator"] not in dead_designators]
removed_rows = [r for r in bom_rows if r["designator"] in dead_designators]
total_v2_area = 0.0
for r in kept_rows:
    if r["designator"] == "L701":
        total_v2_area += 7.0 * 7.0  # compact 6x6mm inductor courtyard
    else:
        total_v2_area += COURTYARD_MM2.get(r["footprint"], 0.0)

# Plus 6x USB ESD (e.g. SOT-23 / DFN ~ 6 * 8mm2 = 48mm2, or 12x SOT-23-6 ~ 100mm2)
esd_area = 6 * 12.0  # 6 compact multi-line ESD arrays (e.g. USBLC6-2SC6 / 30V CC protection)

print("Missing footprints:", missing_fp)
print(f"Case A (v1 all parts = {len(bom_rows)}): courtyard sum = {total_v1_area:.1f} mm2 ({total_v1_area/100:.1f}% of 100x100mm)")
print(f"Removed dead 2nd-port parts ({len(removed_rows)}): saved {total_v1_area - sum(COURTYARD_MM2.get(r['footprint'],0) for r in kept_rows):.1f} mm2")
print(f"Case B (v2 pruned = {len(kept_rows)} + ESD): courtyard sum = {total_v2_area + esd_area:.1f} mm2 ({(total_v2_area+esd_area)/100:.1f}% of 100x100mm)")
print(f"Note: 233 parts vs 235: check diff -> BOM rows={len(bom_rows)}")
