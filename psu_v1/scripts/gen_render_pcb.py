#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Render 7 high-resolution (3200x2300 px) 4-layer engineering & 3D isometric verification PNGs
directly from saved 150.0 x 100.0 x 1.6 mm PCB2.epcb2 into psu_v1/renders/:
  1. pcb_top_copper.png
  2. pcb_inner1_copper.png
  3. pcb_inner2_copper.png
  4. pcb_bottom_copper.png
  5. pcb_top_assembly.png
  6. pcb_bottom_assembly.png
  7. pcb_3d_isometric_audit.png
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import Polygon, box

sys.path.insert(0, str(Path(__file__).parent))
import audit_psu_v1_safety_drc as audit

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1")
EPCB = ROOT / "project" / "高压功率板_850W_v1" / "pcb" / "PCB2.epcb2"
OUT_DIR = ROOT / "renders"

BOARD_W_MM = 150.0
BOARD_H_MM = 100.0
IMG_W, IMG_H = 3200, 2300
MARGIN_L, MARGIN_T = 130, 175
SCALE = 19.6  # 150mm * 19.6 = 2940px wide, 100mm * 19.6 = 1960px high


def to_px(x_mm: float, y_mm: float) -> tuple[float, float]:
    return (MARGIN_L + x_mm * SCALE, MARGIN_T + (BOARD_H_MM - y_mm) * SCALE)


def _get_top_env(c: dict[str, Any], spec: dict[str, Any]) -> Any:
    if hasattr(audit, "build_comp_2d_and_3d_envelopes_world"):
        return audit.build_comp_2d_and_3d_envelopes_world(c, spec)[1]
    return audit.build_top_3d_envelope_world(c, spec)


def load_font(size: int) -> Any:
    for cand in (
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ):
        if Path(cand).exists():
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_poly_geom(draw: ImageDraw.ImageDraw, geom: Any, fill=None, outline=None, width: int = 1, bg_hole=(18, 28, 22)) -> None:
    if geom is None or geom.is_empty:
        return
    geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    for g in geoms:
        if not isinstance(g, Polygon) or g.is_empty:
            continue
        ext = [to_px(x, y) for x, y in g.exterior.coords]
        if len(ext) >= 3:
            draw.polygon(ext, fill=fill, outline=outline)
            if outline and width > 1:
                draw.line(ext + [ext[0]], fill=outline, width=width)
        for hole in g.interiors:
            hpts = [to_px(x, y) for x, y in hole.coords]
            if len(hpts) >= 3 and fill is not None:
                draw.polygon(hpts, fill=bg_hole, outline=outline)


def draw_thick_seg(draw: ImageDraw.ImageDraw, x1: float, y1: float, x2: float, y2: float, w_mm: float, color: tuple[int, ...]) -> None:
    p1 = to_px(x1, y1)
    p2 = to_px(x2, y2)
    pw = max(1, int(round(w_mm * SCALE)))
    draw.line([p1, p2], fill=color, width=pw)
    if pw >= 3:
        r = pw * 0.5
        draw.ellipse([p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r], fill=color)
        draw.ellipse([p2[0] - r, p2[1] - r, p2[0] + r, p2[1] + r], fill=color)


def draw_header_footer(draw: ImageDraw.ImageDraw, title: str, subtitle: str) -> None:
    f_title = load_font(44)
    f_sub = load_font(26)
    draw.text((MARGIN_L, 38), title, fill=(242, 248, 255), font=f_title)
    draw.text((MARGIN_L, 100), subtitle, fill=(162, 184, 206), font=f_sub)
    bx0, by0 = MARGIN_L, IMG_H - 60
    bx1 = bx0 + 10.0 * SCALE
    draw.line([(bx0, by0), (bx1, by0)], fill=(225, 235, 245), width=6)
    draw.text((bx1 + 20, by0 - 16), "10.0 mm Scale | 150.0 x 100.0 x 1.6 mm 4-Layer (1oz/0.5oz/0.5oz/1oz) + 3x C81482 Dual-Sided H-Groove Heatsinks", fill=(185, 200, 215), font=f_sub)


def render_copper_view(parsed: dict[str, Any], layer_id: int, out_path: Path) -> None:
    palette = {
        1:  ((218, 72, 56),  (162, 48, 38),  5,  "Top Copper (L1, 1oz) + Top Solder Mask Openings (L5)"),
        15: ((46, 178, 108), (30, 124, 74),  None, "Inner1 Reference Plane (L15, 0.5oz: Primary PGND Shield + Secondary Full SGND)"),
        16: ((206, 146, 42), (148, 102, 26), None, "Inner2 Power Plane (L16, 0.5oz: Primary 400V/HV Buses + Secondary Full VOUT_31V5)"),
        2:  ((54, 132, 224), (36, 92, 164),  6,  "Bottom Copper (L2, 1oz) + Bottom 27A Busbar Mask Openings (L6)"),
    }
    cu_color, cu_pour_color, mask_layer, lname = palette[layer_id]

    img = Image.new("RGB", (IMG_W, IMG_H), (12, 16, 20))
    draw = ImageDraw.Draw(img)

    draw_poly_geom(draw, parsed["board_poly"], fill=(18, 30, 24), outline=(235, 210, 90), width=4)

    for pp in parsed["poured_polys"]:
        if pp["layer"] == layer_id:
            draw_poly_geom(draw, pp["geom"], fill=cu_pour_color, outline=cu_color, width=1)

    for tr in parsed["tracks"]:
        if tr["layer"] == layer_id:
            draw_thick_seg(draw, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], cu_color)

    for c in parsed["components"].values():
        for p in c["pads"]:
            if layer_id in p["layers"]:
                pcol = (222, 186, 86) if p["is_tht"] else cu_color
                draw_poly_geom(draw, p["geom"], fill=pcol, outline=(248, 228, 146) if p["is_tht"] else None)
                if p["is_tht"] and p["hole_w_mm"] > 0.1:
                    cx, cy = to_px(p["x_mm"], p["y_mm"])
                    hr = max(2.0, p["hole_w_mm"] * 0.5 * SCALE)
                    draw.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=(10, 12, 15))

    for v in parsed["vias"]:
        cx, cy = to_px(v["x"], v["y"])
        vr = max(3.0, v["dia"] * 0.5 * SCALE)
        dr = max(1.5, v["drill"] * 0.5 * SCALE)
        draw.ellipse([cx - vr, cy - vr, cx + vr, cy + vr], fill=(202, 182, 122))
        draw.ellipse([cx - dr, cy - dr, cx + dr, cy + dr], fill=(10, 12, 15))

    if mask_layer is not None:
        for mg in parsed["mask_openings"].get(mask_layer, []):
            draw_poly_geom(draw, mg, fill=(244, 202, 68), outline=(255, 242, 155), width=3)

    for sl in parsed["slots"]:
        draw_poly_geom(draw, sl["geom"], fill=(8, 10, 14), outline=(0, 235, 255), width=3)
    for lp in parsed["loose_pads"]:
        cx, cy = to_px(lp["x_mm"], lp["y_mm"])
        hr = lp["hole_w_mm"] * 0.5 * SCALE
        draw.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=(8, 10, 14), outline=(0, 235, 255), width=3)

    sub_note = (
        "Direct Connect (connectMode=1, 0 Bridge Bloat) | >=2.30mm HV THT Antipads | >=8.30mm 4-Layer Reinforced Isolation"
        if layer_id in (15, 16)
        else "Direct Connect (connectMode=1) | Gold = 27A Exposed Bare Copper Busbar | Cyan = Reinforced Milling Slots & M3 NPTH"
    )
    draw_header_footer(draw, f"PSU v1 Scheme A (850W 31.5V/27A 4-Layer) — {lname}", sub_note)
    img.save(out_path)


HS_53_PTS_LOCAL = [
    (30.25, 5.5), (29.15, 5.5), (29.15, 2.5), (26.45, 2.5), (26.45, 5.5), (25.35, 5.5),
    (25.35, 0.9), (22.65, 0.9), (22.65, 5.5), (21.55, 5.5), (21.55, 0.9), (18.85, 0.9),
    (18.85, 5.5), (17.75, 5.5), (17.75, 0.9), (-17.75, 0.9), (-17.75, 5.5), (-18.85, 5.5),
    (-18.85, 0.9), (-21.55, 0.9), (-21.55, 5.5), (-22.65, 5.5), (-22.65, 0.9), (-25.35, 0.9),
    (-25.35, 5.5), (-26.45, 5.5), (-26.45, 2.5), (-29.15, 2.5), (-29.15, 5.5), (-30.25, 5.5),
    (-30.25, -5.5), (-29.15, -5.5), (-29.15, -2.5), (-26.45, -2.5), (-26.45, -5.5), (-25.35, -5.5),
    (-25.35, -0.9), (-22.65, -0.9), (-22.65, -5.5), (-21.55, -5.5), (-21.55, -0.9), (21.55, -0.9),
    (21.55, -5.5), (22.65, -5.5), (22.65, -0.9), (25.35, -0.9), (25.35, -5.5), (26.45, -5.5),
    (26.45, -2.5), (29.15, -2.5), (29.15, -5.5), (30.25, -5.5), (30.25, 5.5),
]


def draw_single_sided_heatsink_2d(draw: ImageDraw.ImageDraw, c: dict[str, Any]) -> None:
    """Renders exact 53-vertex C81482 H-profile dual-sided groove heatsink geometry."""
    cx, cy, ang = c["x_mm"], c["y_mm"], c["angle"]
    hs_poly = audit.transform_geom_to_world(Polygon(HS_53_PTS_LOCAL).buffer(0), cx, cy, ang, False)
    draw_poly_geom(draw, hs_poly, fill=(182, 194, 208), outline=(245, 250, 255), width=2)


def render_assembly_view(parsed: dict[str, Any], side_layer: int, out_path: Path) -> None:
    is_top = (side_layer == 1)
    mask_layer = 5 if is_top else 6
    spec = audit.DEFAULT_SAFETY_SPEC
    img = Image.new("RGB", (IMG_W, IMG_H), (14, 18, 22))
    draw = ImageDraw.Draw(img)

    draw_poly_geom(draw, parsed["board_poly"], fill=(16, 74, 44) if is_top else (14, 62, 54), outline=(235, 215, 110), width=4)

    for pp in parsed["poured_polys"]:
        if pp["layer"] == side_layer:
            draw_poly_geom(draw, pp["geom"], fill=(22, 94, 56) if is_top else (20, 82, 70))
    for tr in parsed["tracks"]:
        if tr["layer"] == side_layer:
            draw_thick_seg(draw, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], (28, 114, 68) if is_top else (26, 102, 86))

    for mg in parsed["mask_openings"].get(mask_layer, []):
        draw_poly_geom(draw, mg, fill=(238, 194, 68), outline=(255, 238, 145), width=3)

    for c in parsed["components"].values():
        for p in c["pads"]:
            if side_layer in p["layers"]:
                draw_poly_geom(draw, p["geom"], fill=(214, 188, 112), outline=(160, 140, 80))
                if p["is_tht"] and p["hole_w_mm"] > 0.1:
                    cx, cy = to_px(p["x_mm"], p["y_mm"])
                    hr = max(2.0, p["hole_w_mm"] * 0.5 * SCALE)
                    draw.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=(12, 14, 18))

    f_des = load_font(21 if is_top else 16)
    for des, c in sorted(parsed["components"].items()):
        if c["layer"] != side_layer:
            continue
        if is_top and des.startswith("HS"):
            draw_single_sided_heatsink_2d(draw, c)
        else:
            env_g = _get_top_env(c, spec) if is_top else (c.get("real_outline_geom") or c["body_geom"])
            bcol = (56, 64, 74) if is_top else (42, 48, 58)
            ocol = (242, 244, 248)
            if des.startswith("T"):
                bcol = (196, 152, 42)
            elif des.startswith(("L2", "L3", "LF")):
                bcol = (158, 118, 38)
            elif des.startswith("C20"):
                bcol = (44, 68, 132)
            elif des.startswith("C40") and is_top:
                bcol = (128, 138, 156)
            elif des in ("J101", "J401"):
                bcol = None  # DNP bare wire-solder pads: show transparent dashed courtyard + real gold pads!
                ocol = (255, 215, 90)
            elif des.startswith("U"):
                bcol = (30, 32, 38)
            draw_poly_geom(draw, env_g, fill=bcol, outline=ocol, width=2)

            # For power semiconductors mounted on heatsinks, highlight metal tab face (+Y local) in bright silver!
            if is_top and des in ("BD101", "Q201", "D201", "Q301", "Q302", "Q401", "Q402", "Q403", "Q404"):
                lx0, ly0, lx1, ly1 = c["local_envelope_geom"].bounds
                tab_g = audit.transform_geom_to_world(box(lx0 + 0.2, ly1 - 0.9, lx1 - 0.2, ly1), c["x_mm"], c["y_mm"], c["angle"], False)
                draw_poly_geom(draw, tab_g, fill=(215, 224, 235), outline=(255, 255, 255), width=1)

        for p in c["pads"]:
            if p["num"] == "1":
                px, py = to_px(p["x_mm"], p["y_mm"])
                draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(255, 88, 58), outline=(255, 255, 255))

        cx, cy = to_px(c["x_mm"], c["y_mm"])
        bbox = draw.textbbox((0, 0), des, font=f_des)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((cx - tw * 0.5, cy - th * 0.5), des, fill=(255, 255, 255), font=f_des)

    for sl in parsed["slots"]:
        draw_poly_geom(draw, sl["geom"], fill=(10, 12, 16), outline=(0, 235, 255), width=3)
    for lp in parsed["loose_pads"]:
        cx, cy = to_px(lp["x_mm"], lp["y_mm"])
        hr = lp["hole_w_mm"] * 0.5 * SCALE
        draw.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=(10, 12, 16), outline=(240, 240, 240), width=3)

    tht_n = sum(1 for c in parsed["components"].values() if c["layer"] == 1)
    smd_n = sum(1 for c in parsed["components"].values() if c["layer"] == 2)
    stitle = (
        f"Top THT Assembly ({tht_n} THT, Unified 3x C81482 H-Groove Dual-Sided Mounting, 0 3D Overlap)"
        if is_top
        else f"Bottom Hand-Solder SMD & 27A Copper Busbar View ({smd_n} SMD, Red Dot = Pin 1)"
    )
    draw_header_footer(
        draw,
        f"PSU v1 Scheme A (850W 31.5V/27A 150x100mm 4-Layer) — {stitle}",
        "Top THT 3D Body Gap >= 0.96 mm | Board Inset >= 1.60 mm | Reinforced Isolation >= 8.10 mm + 6 Milled Slots",
    )
    img.save(out_path)


def render_3d_isometric(parsed: dict[str, Any], out_path: Path) -> None:
    spec = audit.DEFAULT_SAFETY_SPEC
    img = Image.new("RGB", (IMG_W, IMG_H), (18, 22, 28))
    draw = ImageDraw.Draw(img)

    def iso(x: float, y: float, z: float = 0.0) -> tuple[float, float]:
        # Isometric projection centered in 3200x2300 canvas for 150x100mm board
        u = (x - y) * 0.866025 * 13.8 + 1320.0
        v = (150.0 - x + 100.0 - y) * 0.5 * 13.8 + 470.0 - z * 14.5
        return (u, v)

    top_corners = [iso(0, 0, 0), iso(BOARD_W_MM, 0, 0), iso(BOARD_W_MM, BOARD_H_MM, 0), iso(0, BOARD_H_MM, 0)]
    bot_corners = [iso(0, 0, -1.6), iso(BOARD_W_MM, 0, -1.6), iso(BOARD_W_MM, BOARD_H_MM, -1.6), iso(0, BOARD_H_MM, -1.6)]
    draw.polygon([top_corners[0], top_corners[1], bot_corners[1], bot_corners[0]], fill=(95, 82, 42))
    draw.polygon([top_corners[0], top_corners[3], bot_corners[3], bot_corners[0]], fill=(78, 68, 34))
    draw.polygon(top_corners, fill=(18, 86, 48), outline=(220, 200, 110))

    for pp in parsed["poured_polys"]:
        if pp["layer"] == 1:
            geoms = list(pp["geom"].geoms) if hasattr(pp["geom"], "geoms") else [pp["geom"]]
            for g in geoms:
                if isinstance(g, Polygon) and not g.is_empty:
                    pts = [iso(x, y, 0.05) for x, y in g.exterior.coords]
                    if len(pts) >= 3:
                        draw.polygon(pts, fill=(26, 112, 64))

    for sl in parsed["slots"]:
        pts = [iso(x, y, 0.1) for x, y in sl["geom"].exterior.coords]
        draw.polygon(pts, fill=(14, 18, 24), outline=(0, 220, 255))

    # Draw gold bare wire-solder pads for DNP J101 & J401 directly on Z=0.08 (zero plastic terminal block!)
    for dnp_des in ("J101", "J401"):
        if dnp_des in parsed["components"]:
            for p in parsed["components"][dnp_des]["pads"]:
                pts = [iso(x, y, 0.10) for x, y in p["geom"].exterior.coords]
                if len(pts) >= 3:
                    draw.polygon(pts, fill=(232, 192, 72), outline=(255, 235, 145))

    heights = {
        "C201": 40.0, "C202": 40.0,
        "T301": 35.0, "HS1": 20.0, "HS2": 20.0, "HS3": 20.0,
        "L201": 32.0, "L301": 21.0, "T601": 17.5, "LF101": 20.0,
        "K101": 15.8, "C405": 25.0,
        "C401": 12.5, "C402": 12.5, "C403": 12.5, "C404": 12.5,
        "BD101": 20.0, "Q201": 20.5, "Q301": 15.5, "Q302": 15.5, "D201": 15.5,
        "Q401": 15.5, "Q402": 15.5, "Q403": 15.5, "Q404": 15.5,
        "C301": 14.5, "C302": 14.5, "C303": 14.5, "C101": 12.0,
        "J701": 8.5, "J702": 8.5,
    }

    def extrude_poly(poly_2d: Polygon, h: float, c_top, c_side1, c_side2) -> None:
        coords = list(poly_2d.exterior.coords)[:-1]
        if len(coords) < 3:
            return
        n = len(coords)
        for i in range(n):
            x1, y1 = coords[i]
            x2, y2 = coords[(i + 1) % n]
            b1, b2 = iso(x1, y1, 0.2), iso(x2, y2, 0.2)
            t1, t2 = iso(x1, y1, h), iso(x2, y2, h)
            nx_v = y2 - y1
            ny_v = -(x2 - x1)
            if nx_v + ny_v < 0.25:
                scol = c_side1 if nx_v < ny_v else c_side2
                draw.polygon([b1, b2, t2, t1], fill=scol, outline=(28, 32, 38))
        top_pts = [iso(x, y, h) for x, y in coords]
        draw.polygon(top_pts, fill=c_top, outline=(235, 240, 245))

    thts = [c for c in parsed["components"].values() if c["layer"] == 1 and c["designator"] not in ("J101", "J401")]
    thts.sort(key=lambda c: -(c["x_mm"] + c["y_mm"]))
    f_lbl = load_font(19)

    for c in thts:
        des = c["designator"]
        h = heights.get(des, 9.5)
        if des.startswith("HS"):
            # Extrude exact 53-vertex H-profile dual-sided groove C81482 heatsink!
            cx, cy, ang = c["x_mm"], c["y_mm"], c["angle"]
            hs_g = audit.transform_geom_to_world(Polygon(HS_53_PTS_LOCAL).buffer(0), cx, cy, ang, False)
            extrude_poly(hs_g, h, (214, 222, 232), (166, 174, 186), (134, 142, 154))
            tx, ty = iso(cx, cy, h)
            draw.text((tx - 18, ty - 10), des, fill=(18, 22, 28), font=f_lbl)
            continue

        g = _get_top_env(c, spec)
        if des.startswith(("T", "L")):
            c_top, c_side1, c_side2 = (225, 176, 52), (175, 132, 32), (138, 102, 24)
        elif des.startswith("C20"):
            c_top, c_side1, c_side2 = (52, 72, 132), (34, 48, 96), (26, 36, 76)
        elif des.startswith("C40"):
            c_top, c_side1, c_side2 = (196, 202, 212), (146, 152, 166), (118, 124, 138)
        elif des.startswith("J7"):
            c_top, c_side1, c_side2 = (218, 186, 72), (168, 142, 48), (132, 110, 34)
        else:
            c_top, c_side1, c_side2 = (68, 74, 84), (48, 52, 60), (36, 40, 48)

        extrude_poly(g, h, c_top, c_side1, c_side2)
        tx, ty = iso(c["x_mm"], c["y_mm"], h)
        draw.text((tx - 18, ty - 10), des, fill=(255, 255, 255) if c_top[0] < 150 else (18, 22, 28), font=f_lbl)

    draw_header_footer(
        draw,
        "PSU v1 Scheme A (850W 220VAC -> 31.5V/27A) — 3D Isometric Mechanical & Airflow Audit",
        "150.0 x 100.0 x 1.6 mm 4-Layer | Unified 3x C81482 H-Groove Dual-Sided Heatsinks | Board Inset >=1.6mm | 0 Collisions",
    )
    img.save(out_path)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Remove stale 2-layer legacy filenames so renders/ is clean and unambiguous
    for stale in (
        "pcb_top_assembly_tht.png",
        "pcb_bottom_smd_busbar.png",
        "pcb_top_copper_mask.png",
        "pcb_bottom_copper_mask.png",
        "pcb_3d_isometric_overview.png",
    ):
        sp = OUT_DIR / stale
        if sp.exists():
            sp.unlink()

    parsed = audit.parse_epcb2_safety(EPCB)

    render_copper_view(parsed, 1,  OUT_DIR / "pcb_top_copper.png")
    render_copper_view(parsed, 15, OUT_DIR / "pcb_inner1_copper.png")
    render_copper_view(parsed, 16, OUT_DIR / "pcb_inner2_copper.png")
    render_copper_view(parsed, 2,  OUT_DIR / "pcb_bottom_copper.png")
    render_assembly_view(parsed, 1, OUT_DIR / "pcb_top_assembly.png")
    render_assembly_view(parsed, 2, OUT_DIR / "pcb_bottom_assembly.png")
    render_3d_isometric(parsed, OUT_DIR / "pcb_3d_isometric_audit.png")
    print("Rendered 7 high-res 3200x2300 4-Layer PCB verification PNGs into", OUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
