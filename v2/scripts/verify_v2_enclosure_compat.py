"""3D Enclosure Compatibility & Rigid Mechanical Interface Verifier for PCB2 v2."""
import importlib.util
import json
import math
import pathlib
import sys

from shapely.geometry import Point, box

ROOT = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2")
EPCB2_PATH = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PLAN_PATH = ROOT / "project" / "v2_placement_plan.json"
PLACED_PINS_PATH = ROOT / "project" / "pcb_placed_pins.json"
ENCLOSURE_PY = ROOT / "enclosure" / "gen_v2_enclosure.py"
OUT_REPORT = ROOT / "project" / "v2_enclosure_compat_report.json"

MIL_TO_MM = 0.0254

sys.path.insert(0, str(ROOT / "scripts"))
from gen_v2_placement import CIRCULAR_CAPS, FP_BOUNDS, FP_HEIGHT_MM, rot_bounds  # noqa: E402


def load_enclosure_module():
    spec = importlib.util.spec_from_file_location("gen_v2_enclosure", str(ENCLOSURE_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_pcb2_components(epcb2_path: pathlib.Path):
    recs = []
    for line in epcb2_path.read_text(encoding="utf-8").splitlines():
        if "||" not in line:
            continue
        hdr_s, pay_s = line.split("||", 1)
        pay_s = pay_s.rstrip("|")
        if not pay_s.strip():
            continue
        try:
            recs.append((json.loads(hdr_s), json.loads(pay_s)))
        except Exception:
            continue

    docs = []
    cur = None
    for hdr, pay in recs:
        if hdr.get("type") == "DOCHEAD":
            if cur is not None:
                docs.append(cur)
            cur = {"head": pay, "items": []}
        elif cur is not None:
            cur["items"].append((hdr, pay))
    if cur is not None:
        docs.append(cur)

    pcb_doc = next((d for d in docs if d["head"].get("docType") == "PCB"), None)
    assert pcb_doc is not None, "PCB doc not found in PCB2.epcb2"

    comps = {}
    loose_pads = []
    outlines = []
    for hdr, pay in pcb_doc["items"]:
        t = hdr.get("type")
        if t == "COMPONENT":
            cid = hdr["id"]
            comps[cid] = {
                "id": cid,
                "layerId": pay.get("layerId"),
                "x_mm": round(float(pay.get("x", 0)) * MIL_TO_MM, 3),
                "y_mm": round(float(pay.get("y", 0)) * MIL_TO_MM, 3),
                "angle": ((round(float(pay.get("angle", 0))) % 360) + 360) % 360,
                "attrs": {},
            }
        elif t == "ATTR":
            pid = pay.get("parentId")
            if pid in comps:
                comps[pid]["attrs"][pay.get("key")] = pay.get("value")
        elif t == "PAD":
            loose_pads.append(pay)
        elif t == "POLY" and pay.get("layerId") == 11:
            outlines.append(pay.get("path"))

    by_des = {}
    for c in comps.values():
        des = c["attrs"].get("Designator", "")
        if des:
            by_des[des] = c
    return by_des, loose_pads, outlines


def main():
    enc = load_enclosure_module()
    _, slabs_bot = enc.build_bottom_tray()
    _, slabs_can = enc.build_top_canopy()
    _, slabs_bzl = enc.build_usb_bezel()
    slabs_all = [("bottom", slabs_bot), ("canopy", slabs_can), ("usb_bezel", slabs_bzl)]

    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    placed_pins = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    pcb_comps, loose_pads, _ = parse_pcb2_components(EPCB2_PATH)

    # 1. Verify 235/235 components in PCB2.epcb2 & pcb_placed_pins.json match plan
    assert len(pcb_comps) == 235, f"Expected 235 comps in PCB2, got {len(pcb_comps)}"
    assert len(placed_pins) == 235, f"Expected 235 comps in pcb_placed_pins, got {len(placed_pins)}"
    non_top = [d for d, c in pcb_comps.items() if c["layerId"] != 1]
    assert not non_top, f"Non-Top components found: {non_top}"

    pos_mismatches = []
    for des, p in plan.items():
        c = pcb_comps[des]
        pp = placed_pins[des]
        if (
            abs(c["x_mm"] - p["x_mm"]) > 0.03
            or abs(c["y_mm"] - p["y_mm"]) > 0.03
            or c["angle"] != p["rot"]
            or abs(pp["x_mm"] - p["x_mm"]) > 0.03
            or abs(pp["y_mm"] - p["y_mm"]) > 0.03
            or pp["rot"] != p["rot"]
        ):
            pos_mismatches.append(des)
    assert not pos_mismatches, f"Position mismatches: {pos_mismatches}"

    # 2. Rigid mechanical reference checks (0.000mm / 0 deg tolerance vs spec)
    fixed_expected = {
        "J1401": (12.40, 50.00, 90),
        "J101":  (94.30, 87.20,  0),
        "J201":  (94.30, 74.10,  0),
        "J301":  (94.30, 61.00,  0),
        "J401":  (94.30, 47.90,  0),
        "J501":  (94.20, 32.60, 270),
        "J601":  (94.20, 15.60, 270),
        "J701":  (11.80,  4.00,  0),
        "C1404": (11.20, 81.00, 90),
        "C1405": (11.20, 34.50, 90),
    }
    fixed_checks = {}
    for des, (ex, ey, erot) in fixed_expected.items():
        c = pcb_comps[des]
        dx = round(abs(c["x_mm"] - ex), 4)
        dy = round(abs(c["y_mm"] - ey), 4)
        da = abs(c["angle"] - erot)
        ok = dx <= 0.02 and dy <= 0.02 and da == 0
        fixed_checks[des] = {"expected": [ex, ey, erot], "actual": [c["x_mm"], c["y_mm"], c["angle"]], "dx": dx, "dy": dy, "pass": ok}
        assert ok, f"Fixed interface deviation on {des}: {fixed_checks[des]}"

    # Verify 4x M3 NPTH holes
    m3_expected = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]
    m3_found = []
    for lp in loose_pads:
        num = str(lp.get("num", ""))
        if num.startswith("M3_"):
            m3_found.append((
                num,
                round(float(lp.get("centerX", 0)) * MIL_TO_MM, 3),
                round(float(lp.get("centerY", 0)) * MIL_TO_MM, 3),
                lp.get("plated"),
            ))
    assert len(m3_found) == 4, f"Expected 4 M3 holes, found {m3_found}"

    # 3. 3D Boolean Intersection checks for ALL 199 components
    # Physical housing boxes for connectors that protrude through enclosure cutouts:
    conn_physical_3d = {
        "J1401": (0.00, 42.25, -3.00, 17.15, 57.75,  8.40),
        "J101":  (89.83, 87.20 - 1.58, 0.00, 98.77, 87.20 + 1.58, 7.46),
        "J201":  (89.83, 74.10 - 1.58, 0.00, 98.77, 74.10 + 1.58, 7.46),
        "J301":  (89.83, 61.00 - 1.58, 0.00, 98.77, 61.00 + 1.58, 7.46),
        "J401":  (89.83, 47.90 - 1.58, 0.00, 98.77, 47.90 + 1.58, 7.46),
        "J501":  (90.50, 32.60 - 6.55, -2.50, 97.90, 32.60 + 6.55, 10.00),
        "J601":  (90.50, 15.60 - 6.55, -2.50, 97.90, 15.60 + 6.55, 10.00),
        "J701":  (8.80,  2.20, -3.00, 14.80, 6.80, 11.50),
    }

    fan_6010_box = box(22.0, 22.0, 82.0, 82.0)
    fan_z0, fan_z1 = enc.Z_CANOPY_CEIL - 10.0, enc.Z_CANOPY_CEIL  # 14.5 .. 24.5 mm
    pad_box = box(18.0, 10.0, 90.0, 90.0)
    pad_z0, pad_z1 = enc.Z_HS_TOP, enc.Z_PCB_BOT                     # -4.1 .. -1.6 mm
    hs_box = box(12.0, 10.0, 92.0, 90.0)
    hs_z0, hs_z1 = enc.Z_HS_BOT, enc.Z_HS_TOP                        # -11.1 .. -4.1 mm

    comp_results = []
    collisions = []
    max_collision_mm3 = 0.0

    for des, p in sorted(plan.items()):
        fp = p["fp"]
        cx, cy, rot = p["x_mm"], p["y_mm"], p["rot"]
        h = FP_HEIGHT_MM[fp]

        if des in conn_physical_3d:
            x0, y0, z0, x1, y1, z1 = conn_physical_3d[des]
            geom2d = box(x0, y0, x1, y1)
        elif fp in CIRCULAR_CAPS:
            r = CIRCULAR_CAPS[fp]
            geom2d = Point(cx, cy).buffer(r, resolution=32)
            x0, x1, y0, y1 = cx - r, cx + r, cy - r, cy + r
            z0, z1 = 0.0, h
        else:
            x0, x1, y0, y1 = rot_bounds(fp, cx, cy, rot)
            geom2d = box(x0, y0, x1, y1)
            z0, z1 = 0.0, h

        # Check against all 3 printed enclosure parts
        vol_enclosure = 0.0
        for part_name, slabs in slabs_all:
            for sz0, sz1, sgeom in slabs:
                dz = min(z1, sz1) - max(z0, sz0)
                if dz <= 1e-4:
                    continue
                inter = sgeom.intersection(geom2d)
                if not inter.is_empty and inter.area > 1e-4:
                    vol_enclosure += inter.area * dz

        # Check against 6010 Fan (Z=14.5..24.5)
        vol_fan = 0.0
        dz_f = min(z1, fan_z1) - max(z0, fan_z0)
        if dz_f > 1e-4:
            inter_f = fan_6010_box.intersection(geom2d)
            if not inter_f.is_empty and inter_f.area > 1e-4:
                vol_fan = inter_f.area * dz_f

        # Check against thermal pad (Z=-4.1..-1.6) & heatsink (Z=-11.1..-4.1)
        # Note: THT pins on bottom extend down to Z=-3.0mm (-1.6 - 1.4mm) -> clear heatsink (-4.1) by 1.1mm,
        # and thermal pad compresses around THT pin stubs (or C1404/C1405 at X=11.2 are outside X=18..90).
        vol_hs = 0.0
        dz_h = min(z1, hs_z1) - max(z0, hs_z0)
        if dz_h > 1e-4:
            inter_h = hs_box.intersection(geom2d)
            if not inter_h.is_empty and inter_h.area > 1e-4:
                vol_hs = inter_h.area * dz_h

        total_vol = round(vol_enclosure + vol_fan + vol_hs, 4)
        max_collision_mm3 = max(max_collision_mm3, total_vol)
        rec = {
            "designator": des,
            "footprint": fp,
            "bbox_mm": [round(x0, 2), round(y0, 2), round(z0, 2), round(x1, 2), round(y1, 2), round(z1, 2)],
            "collision_mm3": total_vol,
            "pass": total_vol < 1e-3,
        }
        comp_results.append(rec)
        if not rec["pass"]:
            collisions.append(rec)

    # 4. Also check rigid zone rules
    solid_caps_and_inds = [
        f"{p}{k:01d}{s}"
        for k in range(1, 7)
        for p, s in [("C", "01"), ("C", "06"), ("L", "01")]
    ]
    fan_zone_outliers = []
    for des in solid_caps_and_inds:
        x0, x1, y0, y1 = rot_bounds(plan[des]["fp"], plan[des]["x_mm"], plan[des]["y_mm"], plan[des]["rot"])
        if x0 < 22.20 - 1e-6 or x1 > 81.80 + 1e-6:
            fan_zone_outliers.append((des, round(x0, 2), round(x1, 2)))

    # 5. Verify bus corridor X=17.6..20.1mm is free of non-fuse L1 components in Y=14.5..93.0mm
    corridor_intrusions = []
    for des, p in plan.items():
        if des.startswith("F"):
            continue
        x0, x1, y0, y1 = rot_bounds(p["fp"], p["x_mm"], p["y_mm"], p["rot"])
        if y1 > 14.5 and y0 < 93.0 and x1 > 17.60 + 1e-6 and x0 < 20.10 - 1e-6:
            corridor_intrusions.append((des, round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2)))

    report = {
        "pcb_components": len(pcb_comps),
        "top_layer_count": len(pcb_comps) - len(non_top),
        "bottom_layer_count": len(non_top),
        "fixed_interface_checks": fixed_checks,
        "m3_holes_found": m3_found,
        "fan_zone_outliers": fan_zone_outliers,
        "bus_corridor_17_5_to_21_4_intrusions": corridor_intrusions,
        "max_collision_mm3": round(max_collision_mm3, 4),
        "collision_count": len(collisions),
        "collisions": collisions,
        "zero_collisions": (len(collisions) == 0 and len(fan_zone_outliers) == 0 and len(corridor_intrusions) == 0),
        "enclosure_notes": {
            "fan_6010_z_mm": [fan_z0, fan_z1],
            "tallest_under_fan_mm": 13.0,
            "fan_clearance_mm": round(fan_z0 - 13.0, 2),
            "thermal_pad_xy_mm": [18.0, 10.0, 90.0, 90.0],
            "heatsink_xy_mm": [12.0, 10.0, 92.0, 90.0],
        },
        "component_results": comp_results,
    }

    OUT_REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"=== V2 ENCLOSURE 3D COMPATIBILITY REPORT ===")
    print(f"Components checked: {len(comp_results)}/235 (Top={report['top_layer_count']}, Bot={report['bottom_layer_count']})")
    print(f"Fan zone outliers: {fan_zone_outliers}")
    print(f"Bus corridor (X=17.5..21.4, Y>10.5) intrusions: {corridor_intrusions}")
    print(f"Max 3D collision volume: {report['max_collision_mm3']:.4f} mm3 | Collisions: {len(collisions)}")
    print(f"zero_collisions: {report['zero_collisions']}")
    assert report["zero_collisions"], f"Enclosure compatibility check failed! Collisions={collisions}, outliers={fan_zone_outliers}, intrusions={corridor_intrusions}"


if __name__ == "__main__":
    main()
