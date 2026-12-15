#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Exact Shapely-Verified, LEFT_BOTTOM-Calibrated Dual-Sided Silkscreen Generator for PSU v1 (4-Layer 150x100mm):
- Uses `audit_psu_v1_safety_drc.parse_epcb2_safety(PCB2.epcb2)` to extract 100% of component footprint pads
  (which `eda.pcb_PrimitivePad.getAll()` omits!), L5/L6 27A bare-copper solder-mask openings, vias, milling slots,
  and M3 corner keepouts.
- Calibrates every `ATTR` (`Designator`) and `STRING` coordinate to JLCEDA's true `origin: "LEFT_BOTTOM"` anchor
  with rotations strictly normalized to `{0, 90}` so Gerber `GTO` & `GBO` `G04 Text Start*` vector strokes have
  ZERO intersection with any exposed pad or solder-mask opening.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

from shapely.geometry import Point, box
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).parent))
import audit_psu_v1_safety_drc as audit

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1")
EPCB = ROOT / "project" / "高压功率板_850W_v1" / "pcb" / "PCB2.epcb2"
SLOTS_JSON = ROOT / "project" / "psu_v1_slots_and_busbars.json"
OUT_JS = ROOT / "scripts" / "apply_psu_silkscreen.js"

MIL_TO_MM = 0.0254


def compute_left_bottom_and_box(
    cx: float,
    cy: float,
    text: str,
    fsz_mil: int,
    rot: int,
    is_bot: bool,
) -> tuple[float, float, Any]:
    """
    Given desired visual center (cx, cy) in mm, return:
      (ax_mm, ay_mm, safe_collision_box)
    matching JLCEDA Pro's `origin = "LEFT_BOTTOM"` Gerber vector stroke geometry (#130):
      W = len(text) * h * 0.85 + 0.30
      H = h * 1.15 + 0.20
    """
    assert rot in (0, 90), f"Rotation must be normalized to 0 or 90, got {rot}"
    h = float(fsz_mil) * MIL_TO_MM
    w_raw = len(text) * h * 0.86 + 0.32
    h_raw = h * 1.16 + 0.22
    pad_m = 0.16  # extra stroke half-width + safety margin

    if not is_bot:
        # Layer 3 (Top, unmirrored)
        if rot == 0:
            ax = cx - w_raw * 0.5
            ay = cy - h_raw * 0.5
            cbox = box(cx - w_raw * 0.5 - pad_m, cy - h_raw * 0.5 - pad_m, cx + w_raw * 0.5 + pad_m, cy + h_raw * 0.5 + pad_m)
        else:
            ax = cx + h_raw * 0.5
            ay = cy - w_raw * 0.5
            cbox = box(cx - h_raw * 1.02 - pad_m, cy - w_raw * 0.5 - pad_m, cx + h_raw * 1.02 + pad_m, cy + w_raw * 0.5 + pad_m)
    else:
        # Layer 4 (Bottom, horizontally mirrored)
        if rot == 0:
            # Extends -X by W and +Y by H from (ax, ay)
            ax = cx + w_raw * 0.5
            ay = cy - h_raw * 0.5
            cbox = box(cx - w_raw * 0.5 - pad_m, cy - h_raw * 0.5 - pad_m, cx + w_raw * 0.5 + pad_m, cy + h_raw * 0.5 + pad_m)
        else:
            # Extends +Y by W from ay; X widened to [cx - H, cx + H] per GBO stroke calibration
            ax = cx + h_raw * 0.30
            ay = cy - w_raw * 0.5
            cbox = box(cx - h_raw * 1.05 - pad_m, cy - w_raw * 0.5 - pad_m, cx + h_raw * 1.05 + pad_m, cy + w_raw * 0.5 + pad_m)

    return round(ax, 3), round(ay, 3), cbox


def main() -> int:
    parsed = audit.parse_epcb2_safety(EPCB)
    slots_data = json.loads(SLOTS_JSON.read_text(encoding="utf-8"))
    comps = parsed["components"]

    board_safe = box(1.35, 1.35, 148.65, 98.65)
    m3_obs = [Point(mx, my).buffer(4.15) for mx, my in [(4.5, 4.5), (145.5, 4.5), (4.5, 95.5), (145.5, 95.5)]]
    slot_obs = [sl["geom"].buffer(0.35) for sl in parsed["slots"]] + [
        box(s["x0"], s["y0"], s["x1"], s["y1"]).buffer(0.35) for s in slots_data.get("milling_slots", [])
    ]

    top_hard_list = list(m3_obs) + list(slot_obs)
    bot_hard_list = list(m3_obs) + list(slot_obs)

    for c in comps.values():
        for p in c["pads"]:
            if p["is_tht"] or 1 in p["layers"]:
                top_hard_list.append(p["geom"].buffer(0.20))
            if p["is_tht"] or 2 in p["layers"]:
                bot_hard_list.append(p["geom"].buffer(0.20))

    for lp in parsed["loose_pads"]:
        top_hard_list.append(lp["geom"].buffer(0.25))
        bot_hard_list.append(lp["geom"].buffer(0.25))

    for mg in parsed["mask_openings"].get(5, []):
        top_hard_list.append(mg.buffer(0.32))
    for mg in parsed["mask_openings"].get(6, []):
        bot_hard_list.append(mg.buffer(0.32))
    for bz in slots_data.get("busbar_zones", []):
        b_geom = box(bz["x0"], bz["y0"], bz["x1"], bz["y1"]).buffer(0.42)
        top_hard_list.append(b_geom)
        bot_hard_list.append(b_geom)

    top_hard_u = unary_union(top_hard_list).buffer(0)
    bot_hard_u = unary_union(bot_hard_list).buffer(0)
    vias_u = unary_union([Point(v["x"], v["y"]).buffer(v["dia"] * 0.5 + 0.08) for v in parsed["vias"]]).buffer(0) if parsed["vias"] else Point()

    placed_top_boxes: list[Any] = []
    placed_bot_boxes: list[Any] = []

    def is_free(cbox: Any, is_bot: bool, avoid_vias: bool) -> bool:
        if not cbox.within(board_safe):
            return False
        hard_u = bot_hard_u if is_bot else top_hard_u
        if cbox.intersects(hard_u):
            return False
        if avoid_vias and not vias_u.is_empty and cbox.intersects(vias_u):
            return False
        placed = placed_bot_boxes if is_bot else placed_top_boxes
        for pb in placed:
            if cbox.intersects(pb):
                return False
        return True

    # 1. Solve board-level safety & busbar annotation STRINGs first
    j1 = comps["J101"]
    j4 = comps["J401"]
    b_pos = next(b for b in slots_data["busbar_zones"] if b["net"] == "VOUT_31V5")
    b_neg = next(b for b in slots_data["busbar_zones"] if b["net"] == "SGND")
    s_t3 = next(s for s in slots_data["milling_slots"] if s["id"] == "SLOT_M_T301")
    bar_x = round(0.5 * (s_t3["x0"] + s_t3["x1"]) - 2.3, 2)

    board_label_seeds = [
        # (layer, text, sx, sy, fsz_mil, lw_mil, pref_rot, is_bot)
        (3, "850W 220VAC->31.5V/27A 4L PSU v1", 32.0, 97.0, 34, 6, 0, False),
        (3, "DANGER 400VDC / 220VAC HV!",       30.0, 2.8,  34, 6, 0, False),
        (3, "REINFORCED ISOLATION >=8mm",       bar_x, 50.0, 30, 6, 90, False),
        (3, "AC IN (WIRE SOLDER)",              max(2.5, j1["x_mm"] + 4.8), j1["y_mm"], 30, 6, 90, False),
        (3, "DC OUT 31.5V/27A WIRE SOLDER",     j4["x_mm"] - 4.0, min(97.0, j4["y_mm"] + 5.5), 28, 5, 0, False),
        (4, "CU BUSBAR +31.5V 27A",             round(0.5 * (b_pos["x0"] + b_pos["x1"]), 2), round(0.5 * (b_pos["y0"] + b_pos["y1"]), 2), 28, 5, 90, True),
        (4, "CU BUSBAR SGND 27A",               round(0.5 * (b_neg["x0"] + b_neg["x1"]), 2), round(0.5 * (b_neg["y0"] + b_neg["y1"]), 2), 28, 5, 90, True),
        (4, "PRI HV HOT SIDE 400V",             32.0, 2.8,  32, 6, 0, True),
        (4, "SEC SELV 31.5V SAFE",              126.0, 97.0, 30, 6, 0, True),
    ]

    solved_strings = []
    str_angles = [i * (2.0 * math.pi / 16.0) for i in range(16)]
    str_radii = [0.0, 1.0, 2.0, 3.2, 4.5, 6.0, 8.0, 10.5, 13.5, 17.0]
    for lay, txt, sx, sy, sz, lw, pref_rot, is_bot in board_label_seeds:
        placed_ok = False
        for avoid_v in (True, False):
            if placed_ok:
                break
            for r in str_radii:
                if placed_ok:
                    break
                angs = [0.0] if r == 0.0 else str_angles
                for ang in angs:
                    cx = sx + r * math.cos(ang)
                    cy = sy + r * math.sin(ang)
                    for rot in (pref_rot, 0 if pref_rot == 90 else 90):
                        ax, ay, cbox = compute_left_bottom_and_box(cx, cy, txt, sz, rot, is_bot)
                        if is_free(cbox, is_bot, avoid_v):
                            solved_strings.append({
                                "layer": lay,
                                "ax": ax,
                                "ay": ay,
                                "text": txt,
                                "sz": sz,
                                "lw": lw,
                                "rot": rot,
                                "mirror": is_bot,
                            })
                            (placed_bot_boxes if is_bot else placed_top_boxes).append(cbox)
                            placed_ok = True
                            break
                    if placed_ok:
                        break

    # 2. Solve ALL 233 Designator ATTRs using exact LEFT_BOTTOM calibration!
    # Process smaller-area components first so tightly packed 0603/SOT-23 SMDs get closest spots first
    def comp_sort_key(des: str) -> tuple[int, float, str]:
        c = comps[des]
        pad_u = unary_union([p["geom"] for p in c["pads"]]) if c["pads"] else Point(c["x_mm"], c["y_mm"])
        return (0 if c["layer"] == 2 else 1, float(pad_u.envelope.area), des)

    sorted_des = sorted(comps.keys(), key=comp_sort_key)
    angles_24 = [
        math.pi * 0.5, -math.pi * 0.5, math.pi, 0.0,
        math.pi * 0.25, math.pi * 0.75, -math.pi * 0.25, -math.pi * 0.75,
    ] + [i * (2.0 * math.pi / 24.0) for i in range(24)]

    solved_attrs: dict[str, dict[str, Any]] = {}
    unresolved: list[str] = []

    for des in sorted_des:
        c = comps[des]
        is_bot = (c["layer"] == 2)
        px, py = float(c["x_mm"]), float(c["y_mm"])
        # Estimate half-size of component pad span so search starts right outside its own pads
        if c["pads"]:
            pb = unary_union([p["geom"] for p in c["pads"]]).bounds
            r_min = max(0.0, min(pb[2] - pb[0], pb[3] - pb[1]) * 0.45)
        else:
            r_min = 0.0

        cand_Configs = (
            [(30, True, 5.5), (26, True, 6.0), (26, False, 10.0), (24, False, 18.0), (22, False, 26.0)]
            if is_bot
            else [(38, True, 9.0), (34, False, 15.0), (30, False, 24.0)]
        )

        best_hit = None
        for fsz, avoid_v, r_max in cand_Configs:
            if best_hit is not None:
                break
            radii = [0.0] if not is_bot else []
            r_cur = max(0.75, round(r_min, 2))
            while r_cur <= r_max + 1e-6:
                radii.append(round(r_cur, 2))
                r_cur += 0.42
            for r in radii:
                if best_hit is not None:
                    break
                angs = [0.0] if r == 0.0 else angles_24
                for ang in angs:
                    cx = px + r * math.cos(ang)
                    cy = py + r * math.sin(ang)
                    for rot in (0, 90):
                        ax, ay, cbox = compute_left_bottom_and_box(cx, cy, des, fsz, rot, is_bot)
                        if is_free(cbox, is_bot, avoid_v):
                            best_hit = {"ax": ax, "ay": ay, "rot": rot, "fsz": fsz, "cbox": cbox}
                            break
                    if best_hit is not None:
                        break

        if best_hit is not None:
            solved_attrs[des] = {
                "ax": best_hit["ax"],
                "ay": best_hit["ay"],
                "rot": best_hit["rot"],
                "fsz": best_hit["fsz"],
            }
            (placed_bot_boxes if is_bot else placed_top_boxes).append(best_hit["cbox"])
        else:
            unresolved.append(des)

    # 3. Clean non-overlapping L4 guide line segments around 27A busbars (clipped against bot_hard_u without busbars)
    bot_pads_only_u = unary_union(
        [p["geom"].buffer(0.24) for c in comps.values() for p in c["pads"] if (p["is_tht"] or 2 in p["layers"])]
        + [mg.buffer(0.25) for mg in parsed["mask_openings"].get(6, [])]
    ).buffer(0)
    from shapely.geometry import LineString
    guide_lines = []
    for bz in slots_data.get("busbar_zones", []):
        x0, y0 = max(1.4, bz["x0"] - 0.35), max(1.4, bz["y0"] - 0.35)
        x1, y1 = min(148.6, bz["x1"] + 0.35), min(98.6, bz["y1"] + 0.35)
        for p1, p2 in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]:
            diff = LineString([p1, p2]).difference(bot_pads_only_u)
            segs = list(diff.geoms) if hasattr(diff, "geoms") else [diff]
            for s in segs:
                if isinstance(s, LineString) and s.length >= 0.8:
                    c0, c1 = s.coords[0], s.coords[-1]
                    guide_lines.append([round(c0[0], 3), round(c0[1], 3), round(c1[0], 3), round(c1[1], 3)])

    js = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const m = (mm) => Number((mm * MM_TO_MIL).toFixed(2));

const pcbUuid = '075f3ef0b3d65f91';
const solvedStrings = {json.dumps(solved_strings, ensure_ascii=False)};
const solvedAttrs = {json.dumps(solved_attrs, ensure_ascii=False)};
const guideLines = {json.dumps(guide_lines)};

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(800);

// Remove previous board-level L3/L4 strings & silkscreen guide lines
const oldStrs = (await eda.pcb_PrimitiveString.getAll()) || [];
for (const s of oldStrs) {{
  if (s && s.getState_Layer && (s.getState_Layer() === 3 || s.getState_Layer() === 4)) {{
    try {{ await eda.pcb_PrimitiveString.delete(s.getState_PrimitiveId()); }} catch (_) {{}}
  }}
}}

const oldLines = (await eda.pcb_PrimitiveLine.getAll()) || [];
for (const l of oldLines) {{
  if (l && l.getState_Layer && (l.getState_Layer() === 3 || l.getState_Layer() === 4)) {{
    try {{ await eda.pcb_PrimitiveLine.delete(l.getState_PrimitiveId()); }} catch (_) {{}}
  }}
}}

let createdTopStr = 0, createdBotStr = 0;
for (const st of solvedStrings) {{
  await eda.pcb_PrimitiveString.create(st.layer, m(st.ax), m(st.ay), st.text, 'default', st.sz, st.lw, 3, st.rot, st.mirror, 0, false, false);
  if (st.layer === 3) createdTopStr++;
  else createdBotStr++;
}}

for (const [x1, y1, x2, y2] of guideLines) {{
  try {{ await eda.pcb_PrimitiveLine.create('', 4, m(x1), m(y1), m(x2), m(y2), 6, false); }} catch (_) {{}}
}}

const attrs = (await eda.pcb_PrimitiveAttribute.getAll()) || [];
let movedAttr = 0;
for (const a of attrs) {{
  if (!a || !a.getState_Key || a.getState_Key() !== 'Designator') continue;
  const val = String(a.getState_Value() || '').trim();
  const target = solvedAttrs[val];
  if (!target) continue;
  await eda.pcb_PrimitiveAttribute.modify(a.getState_PrimitiveId(), {{
    x: m(target.ax),
    y: m(target.ay),
    rotation: target.rot,
    fontSize: target.fsz,
  }});
  movedAttr++;
}}

const saved = await eda.pcb_Document.save();
await sleep(900);
return {{ createdTopStr, createdBotStr, movedAttr, saved }};
"""
    OUT_JS.write_text(js, encoding="utf-8")
    print(
        f"Generated Shapely LEFT_BOTTOM-calibrated {OUT_JS.name}: "
        f"strings={len(solved_strings)}, attrs={len(solved_attrs)}/{len(comps)}, unresolved={len(unresolved)}"
    )
    if unresolved:
        print("UNRESOLVED:", unresolved)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
