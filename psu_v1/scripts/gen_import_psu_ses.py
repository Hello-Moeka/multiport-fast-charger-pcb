#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Specctra .ses Importer for PSU v1 (2-Layer 1oz, FreeRouting v2.6.0 -> JLCEDA Pro):
- Parses psu_v1_board.ses
- Filters out all `(type protect)` pour boundary/scanbar/strap segments & stitching vias
  (including protected segments split at T-junctions by FreeRouting!)
- Emits idempotent psu_v1/scripts/apply_psu_signals.js that preserves power straps/vias,
  creates all FreeRouting small-signal vias & tracks, rebuilds copper pours, and runs live DRC + ratline check!
"""
from __future__ import annotations

import collections
import json
import math
import sys
from pathlib import Path

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1")
SES_PATH = ROOT / "project" / "psu_v1_board.ses"
PROT_PATH = ROOT / "project" / "psu_v1_dsn_protected.json"
PWR_PATH = ROOT / "project" / "psu_v1_power_pours_manifest.json"
OUT_MANIFEST = ROOT / "project" / "psu_v1_signal_routing_manifest.json"
OUT_JS = ROOT / "scripts" / "apply_psu_signals.js"

NAME_TO_LAYER_ID = {
    "L1_TOP": 1,
    "L15_IN1": 15,
    "L16_IN2": 16,
    "L2_BOT": 2,
}


def parse_sexpr(text: str):
    stack = [[]]
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch == "(":
            lst = []
            stack[-1].append(lst)
            stack.append(lst)
            i += 1
        elif ch == ")":
            stack.pop()
            i += 1
        elif ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                else:
                    j += 1
            stack[-1].append(text[i + 1:j])
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            stack[-1].append(text[i:j])
            i = j
    return stack[0][0] if stack[0] else []


def find_sub(node, head: str):
    if not isinstance(node, list):
        return None
    for item in node:
        if isinstance(item, list) and item and item[0] == head:
            return item
    return None


def find_all_sub(node, head: str):
    if not isinstance(node, list):
        return []
    return [item for item in node if isinstance(item, list) and item and item[0] == head]


def unit_scale_to_mm(res_node) -> float:
    if not res_node or len(res_node) < 3:
        return 0.001
    u = str(res_node[1]).lower()
    denom = float(res_node[2])
    if u == "um":
        return 0.001 / denom
    if u == "mil":
        return 0.0254 / denom
    if u == "mm":
        return 1.0 / denom
    if u == "inch":
        return 25.4 / denom
    return 0.001 / denom


def dist_pt_to_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def is_subseg_of_protected(x1: float, y1: float, x2: float, y2: float, prot_list: list[tuple[float, float, float, float]], tol: float = 0.022) -> bool:
    """True if segment (x1,y1)-(x2,y2) lies collinearly inside any protected segment (handles T-split scanbars!)."""
    mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
    bx0, by0 = min(x1, x2) - tol, min(y1, y2) - tol
    bx1, by1 = max(x1, x2) + tol, max(y1, y2) + tol
    for ax, ay, cx, cy in prot_list:
        if max(ax, cx) < bx0 or min(ax, cx) > bx1 or max(ay, cy) < by0 or min(ay, cy) > by1:
            continue
        if (
            dist_pt_to_seg(x1, y1, ax, ay, cx, cy) <= tol
            and dist_pt_to_seg(x2, y2, ax, ay, cx, cy) <= tol
            and dist_pt_to_seg(mx, my, ax, ay, cx, cy) <= tol
        ):
            return True
    return False


def main() -> int:
    assert SES_PATH.exists(), f"Missing FreeRouting output: {SES_PATH}"
    prot = json.loads(PROT_PATH.read_text(encoding="utf-8"))
    pwr = json.loads(PWR_PATH.read_text(encoding="utf-8"))

    prot_by_nl: dict[tuple[str, int], list[tuple[float, float, float, float]]] = collections.defaultdict(list)
    for n, lid, x1, y1, x2, y2 in prot["prot_segs"]:
        prot_by_nl[(str(n).split("__")[0], int(lid))].append((float(x1), float(y1), float(x2), float(y2)))

    prot_vias_by_net: dict[str, list[tuple[float, float]]] = collections.defaultdict(list)
    for n, vx, vy in prot["prot_vias"]:
        prot_vias_by_net[str(n).split("__")[0]].append((float(vx), float(vy)))
    all_existing_via_pts: list[tuple[float, float]] = [(float(vx), float(vy)) for _, vx, vy in prot["prot_vias"]]

    root = parse_sexpr(SES_PATH.read_text(encoding="utf-8"))
    routes = find_sub(root, "routes")
    assert routes, "Invalid SES: missing (routes)"
    scale = unit_scale_to_mm(find_sub(routes, "resolution") or find_sub(find_sub(root, "placement"), "resolution"))
    net_out = find_sub(routes, "network_out")
    assert net_out, "Invalid SES: missing (network_out)"

    new_tracks = []
    new_vias = []
    seen_segs = set()
    seen_vias = set()

    for net_node in find_all_sub(net_out, "net"):
        net_name = str(net_node[1]).split("__")[0]

        for v_node in find_all_sub(net_node, "via"):
            ps_name = str(v_node[1])
            vx_mm = round(float(v_node[2]) * scale, 3)
            vy_mm = round(float(v_node[3]) * scale, 3)
            if any(math.hypot(vx_mm - px, vy_mm - py) <= 0.55 for px, py in all_existing_via_pts):
                continue
            dr, di = 0.30, 0.60
            parts = ps_name.split("_")
            if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
                dr = round(int(parts[1]) / 1000.0, 3)
                di = round(int(parts[2]) / 1000.0, 3)
            vk = (net_name, vx_mm, vy_mm)
            if vk not in seen_vias:
                seen_vias.add(vk)
                all_existing_via_pts.append((vx_mm, vy_mm))
                new_vias.append({"net": net_name, "x": vx_mm, "y": vy_mm, "drill": dr, "dia": di})

        for w_node in find_all_sub(net_node, "wire"):
            t_node = find_sub(w_node, "type")
            if t_node and len(t_node) >= 2 and str(t_node[1]) == "protect":
                continue
            path_node = find_sub(w_node, "path")
            if not path_node or len(path_node) < 7:
                continue
            lay_name = str(path_node[1])
            if lay_name == "L99_VIRT":
                continue
            lay_id = NAME_TO_LAYER_ID.get(lay_name)
            if lay_id not in (1, 15, 16, 2):
                raise RuntimeError(f"Unexpected layer in SES: {lay_name}")
            w_mm = round(max(0.16, float(path_node[2]) * scale), 3)
            coords = [float(v) * scale for v in path_node[3:]]
            pts = [(round(coords[i], 3), round(coords[i + 1], 3)) for i in range(0, len(coords) - 1, 2)]
            plist = prot_by_nl.get((net_name, lay_id), [])
            for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
                if math.hypot(x2 - x1, y2 - y1) < 0.008:
                    continue
                if plist and is_subseg_of_protected(x1, y1, x2, y2, plist):
                    continue
                p1, p2 = (x1, y1), (x2, y2)
                sk = (net_name, lay_id, min(p1, p2), max(p1, p2))
                if sk not in seen_segs:
                    seen_segs.add(sk)
                    new_tracks.append({"net": net_name, "layer": lay_id, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "w": w_mm})

    for fv in prot.get("fanout_vias", []):
        fx, fy = round(float(fv["x"]), 3), round(float(fv["y"]), 3)
        if any(math.hypot(fx - px, fy - py) <= 0.55 for px, py in all_existing_via_pts):
            continue
        vk = (fv["net"], fx, fy)
        if vk not in seen_vias:
            seen_vias.add(vk)
            all_existing_via_pts.append((fx, fy))
            new_vias.append({"net": vk[0], "x": vk[1], "y": vk[2], "drill": float(fv.get("drill", 0.30)), "dia": float(fv.get("dia", 0.60))})

    for et in prot.get("real_escape_tracks", []):
        enet, elay, ex1, ey1, ex2, ey2, ew = str(et[0]), int(et[1]), round(float(et[2]), 3), round(float(et[3]), 3), round(float(et[4]), 3), round(float(et[5]), 3), round(float(et[6]), 3)
        if math.hypot(ex2 - ex1, ey2 - ey1) < 0.008:
            continue
        p1, p2 = (ex1, ey1), (ex2, ey2)
        sk = (enet, elay, min(p1, p2), max(p1, p2))
        if sk not in seen_segs:
            seen_segs.add(sk)
            new_tracks.append({"net": enet, "layer": elay, "x1": ex1, "y1": ey1, "x2": ex2, "y2": ey2, "w": ew})

    OUT_MANIFEST.write_text(
        json.dumps({"tracks": new_tracks, "vias": new_vias}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Build O(1) hash-set backed idempotent apply_psu_signals.js (NEVER calls rebuildCopperRegion on track canvas!)
    pwr_strap_keys = list({
        f"{st['layer']}|{st['net']}|{min(round(st['x1'],1),round(st['x2'],1))},{min(round(st['y1'],1),round(st['y2'],1))}|{max(round(st['x1'],1),round(st['x2'],1))},{max(round(st['y1'],1),round(st['y2'],1))}"
        for st in pwr["straps"]
    })
    pwr_via_sigs = [[v["net"], round(v["x"], 2), round(v["y"], 2)] for v in pwr["vias"]]

    js = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const m = (mm) => Number((mm * MM_TO_MIL).toFixed(2));
const toMm = (mil) => Number((mil * MIL_TO_MM).toFixed(2));
const r1 = (mil) => Number((mil * MIL_TO_MM).toFixed(1));
const pcbUuid = '075f3ef0b3d65f91';

const pwrStrapSet = new Set({json.dumps(pwr_strap_keys, separators=(',', ':'))});
const pwrVias = {json.dumps(pwr_via_sigs, separators=(',', ':'))};
const sigVias = {json.dumps([[v["net"], v["x"], v["y"], v["drill"], v["dia"]] for v in new_vias], separators=(',', ':'))};
const sigTracks = {json.dumps([[t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"], t["w"]] for t in new_tracks], separators=(',', ':'))};

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(500);

function isPwrStrap(ln) {{
  const lay = ln.getState_Layer ? ln.getState_Layer() : 0;
  if (lay !== 1 && lay !== 2 && lay !== 15 && lay !== 16) return true;
  const net = ln.getState_Net ? ln.getState_Net() : '';
  const x1 = r1(ln.getState_StartX()), y1 = r1(ln.getState_StartY());
  const x2 = r1(ln.getState_EndX()), y2 = r1(ln.getState_EndY());
  const k = `${{lay}}|${{net}}|${{Math.min(x1,x2)}},${{Math.min(y1,y2)}}|${{Math.max(x1,x2)}},${{Math.max(y1,y2)}}`;
  return pwrStrapSet.has(k);
}}

function isPwrVia(v) {{
  const net = v.getState_Net ? v.getState_Net() : '';
  const vx = toMm(v.getState_X()), vy = toMm(v.getState_Y());
  for (const [pn, px, py] of pwrVias) {{
    if (pn === net && Math.abs(vx - px) <= 0.06 && Math.abs(vy - py) <= 0.06) return true;
  }}
  return false;
}}

const oldLines = await eda.pcb_PrimitiveLine.getAll();
const delLines = oldLines.filter((l) => [1, 2, 15, 16].includes(l.getState_Layer()) && !isPwrStrap(l)).map((l) => l.getState_PrimitiveId());
if (delLines.length) await eda.pcb_PrimitiveLine.delete(delLines);

const oldVias = await eda.pcb_PrimitiveVia.getAll();
const delVias = oldVias.filter((v) => !isPwrVia(v)).map((v) => v.getState_PrimitiveId());
if (delVias.length) await eda.pcb_PrimitiveVia.delete(delVias);

let viaOk = 0, trackOk = 0;
const errors = [];
for (const [net, x, y, dr, di] of sigVias) {{
  try {{
    await eda.pcb_PrimitiveVia.create(net, m(x), m(y), m(dr), m(di));
    viaOk++;
  }} catch (e) {{
    errors.push({{ type: 'via', net, x, y, err: String(e) }});
  }}
}}

for (const [net, lay, x1, y1, x2, y2, w] of sigTracks) {{
  try {{
    await eda.pcb_PrimitiveLine.create(net, lay, m(x1), m(y1), m(x2), m(y2), m(w), false);
    trackOk++;
  }} catch (e) {{
    errors.push({{ type: 'track', net, lay, x1, y1, x2, y2, err: String(e) }});
  }}
}}

await sleep(600);
if (eda.pcb_PrimitivePour && eda.pcb_PrimitivePour.rebuildAllCopperRegions) {{
  await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
}} else if (eda.pcb_Document.rebuildAllCopperRegions) {{
  await eda.pcb_Document.rebuildAllCopperRegions();
}}
await sleep(1800);
const saved = await eda.pcb_Document.save();
await sleep(1000);

const ratlines = (eda.pcb_ManufactureData && eda.pcb_ManufactureData.getRatlines)
  ? await eda.pcb_ManufactureData.getRatlines()
  : (eda.pcb_Document.getRatlines ? await eda.pcb_Document.getRatlines() : []);
const drcBool = await eda.pcb_Drc.check(true, false, true);
return {{
  ok: errors.length === 0,
  viaOk,
  trackOk,
  errorsCount: errors.length,
  errors: errors.slice(0, 10),
  saved,
  ratlineCount: Array.isArray(ratlines) ? ratlines.length : (ratlines?.total ?? ratlines?.items?.length ?? ratlines),
  ratlinesSample: Array.isArray(ratlines) ? ratlines.slice(0, 15) : (ratlines?.items || []).slice(0, 15),
  drcClean: drcBool === true || (Array.isArray(drcBool) && drcBool.length === 0),
  drcSample: Array.isArray(drcBool) ? drcBool.slice(0, 20) : drcBool,
}};
"""
    OUT_JS.write_text(js, encoding="utf-8")
    print(f"Parsed SES -> {OUT_JS.name}: +{len(new_tracks)} signal tracks, +{len(new_vias)} signal vias")
    return 0


if __name__ == "__main__":
    sys.exit(main())
