"""Generate print-ready 600 DPI ISO A4 Top Hand-Soldering Assembly Maps (PNG + 3-page PDF)
with legible typography, zero label overlap, and pad-center placement.

Outputs:
  1) FastCharger_V2_Assembly_Map_Top.png : A4 Portrait (4961x7016 px @ 600 DPI)
     - 1.90x full-board view (190x190 mm on paper), single-line 8.8pt bold designators
       on 0805/SOT-23 parts + double-line designator/value pills on larger footprints
     - Bottom 8-item color/polarity legend + 3-column 0805/SOT-23 BOM quick lookup table
  2) FastCharger_V2_Assembly_Map_A4.pdf  : 3-page 600 DPI mixed-orientation A4 PDF
     - Page 1 (Portrait): same full-board + lookup table overview
     - Page 2 (Landscape, 2.72x): Upper board (Y = 39..101 mm) — ALL parts show value
     - Page 3 (Landscape, 2.72x): Lower board (Y = -1..61 mm)  — ALL parts show value

Reads live truth directly from FastCharger_V2_6L_Gerber.zip (FlyingProbeTesting.json),
PCB2.epcb2, and FastCharger_V2_BOM.csv.
"""
from __future__ import annotations

import csv
import json
import math
import re
import zipfile
from collections import defaultdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
EPCB_PATH = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
ZIP_PATH = ROOT / "outputs" / "FastCharger_V2_6L_Gerber.zip"
BOM_CSV_PATH = ROOT / "outputs" / "FastCharger_V2_BOM.csv"
OUT_PNG = ROOT / "outputs" / "FastCharger_V2_Assembly_Map_Top.png"
OUT_PDF = ROOT / "outputs" / "FastCharger_V2_Assembly_Map_A4.pdf"

MIL_TO_MM = 0.0254
DPI = 600
PX_PER_MM = DPI / 25.4
PT_TO_PX = DPI / 72.0

A4_PORTRAIT_PX = (4961, 7016)   # 210.0 x 297.0 mm @ 600 DPI
A4_LANDSCAPE_PX = (7016, 4961)  # 297.0 x 210.0 mm @ 600 DPI

FONT_BAHNSCHRIFT = r"C:\Windows\Fonts\bahnschrift.ttf"
FONT_MSYH_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_MSYH_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_ARIAL_BOLD = r"C:\Windows\Fonts\arialbd.ttf"


def mm_to_px(mm: float) -> int:
    return int(round(mm * PX_PER_MM))


def pt_to_px(pt: float) -> int:
    return max(8, int(round(pt * PT_TO_PX)))


_FONT_CACHE: dict[tuple, ImageFont.FreeTypeFont] = {}


def font_cn(pt: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = ("cn", round(pt, 2), bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    px = pt_to_px(pt)
    cands = [FONT_MSYH_BOLD, FONT_ARIAL_BOLD] if bold else [FONT_MSYH_REG, r"C:\Windows\Fonts\arial.ttf"]
    for c in cands:
        if Path(c).exists():
            try:
                f = ImageFont.truetype(c, px)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def font_eng(pt: float, condensed: bool = False) -> ImageFont.FreeTypeFont:
    """Load Bahnschrift Bold SemiCondensed / Condensed for compact engineering labels.
    Never pass U+2212 ('−') or U+25CF ('●') to this font; use ASCII '-' instead.
    """
    key = ("eng", round(pt, 2), condensed)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    px = pt_to_px(pt)
    if Path(FONT_BAHNSCHRIFT).exists():
        try:
            f = ImageFont.truetype(FONT_BAHNSCHRIFT, px)
            var = b"Bold Condensed" if condensed else b"Bold SemiCondensed"
            f.set_variation_by_name(var)
            _FONT_CACHE[key] = f
            return f
        except Exception:
            pass
    for c in [FONT_ARIAL_BOLD, FONT_MSYH_BOLD]:
        if Path(c).exists():
            try:
                f = ImageFont.truetype(c, px)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def load_bom_info() -> tuple[dict[str, dict], list[dict]]:
    info_map: dict[str, dict] = {}
    rows: list[dict] = []
    with BOM_CSV_PATH.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            rows.append(row)
            des_str = row.get("Designator") or ""
            for d in des_str.replace(" ", "").split(","):
                if d:
                    info_map[d] = row
    return info_map, rows


def short_val(des: str, bom_row: dict) -> str:
    if not bom_row:
        return ""
    val = (bom_row.get("Value") or "").strip()
    cmt = (bom_row.get("Comment") or "").strip()
    mpn = (bom_row.get("Manufacturer Part") or "").strip()
    if des.startswith("U"):
        if "SW3566" in mpn:
            return "SW3566H"
        if "SW3516" in mpn:
            return "SW3516H"
        if "LM5163" in mpn:
            return "LM5163"
        return mpn[:10]
    if des.startswith("Q"):
        return "0702"
    if des == "F1401":
        return "R1245 60A"
    if des in ("F801", "F901", "F1001", "F1101"):
        return "10A"
    if des in ("F1201", "F1301"):
        return "8A"
    if des == "D1401":
        return "5.0SMDJ33A"
    if des.startswith("D") and des[1:] in ("101", "201", "301", "401", "501", "601"):
        return "USBLC6"
    if des.startswith("D"):
        return "PESD36"
    if des == "J1401":
        return "XT60PW-M"
    if des in ("J101", "J201", "J301", "J401"):
        idx = int(des[1])
        return f"C{idx} 140W"
    if des in ("J501", "J601"):
        idx = int(des[1]) - 4
        return f"A{idx} 30W"
    if des == "J701":
        return "PH2.0 12V"
    if des.startswith("RT"):
        return "100k NTC" if "104" in mpn else "10k NTC"
    raw = val or cmt
    s = (
        raw.replace("uF", "µF")
        .replace("ohm", "Ω")
        .replace("Ohm", "Ω")
        .replace("mOhm", "mΩ")
        .replace("−", "-")
        .replace("100nF", "100nF")
        .replace("10uF 16V X7R", "10µF 16V")
        .replace("22uF 25V X7R", "22µF 25V")
        .replace("1nF 100V X7R", "1nF 100V")
        .replace("2.2Ω 500mW", "2.2Ω 0.5W")
        .replace("220Ω 1%", "220Ω")
        .replace("100kΩ 4250K", "100k NTC")
    )
    return s[:12]


def load_fpt_pins() -> dict[str, list[dict]]:
    with zipfile.ZipFile(ZIP_PATH) as zf:
        fpt = json.loads(zf.read("FlyingProbeTesting.json").decode("utf-8"))
    fields = fpt["pins"]["fields"]
    unit_scale = MIL_TO_MM if str(fpt.get("lengthUnit", "")).lower() == "mil" else 1.0
    by_des: dict[str, list[dict]] = defaultdict(list)
    seen: set[tuple] = set()
    for r in fpt["pins"]["rows"]:
        row = dict(zip(fields, r))
        pname = str(row["PIN_NAME"])
        if "_" not in pname:
            continue
        des, pnum = pname.split("_", 1)
        x_mm = float(row["PIN_X"]) * unit_scale
        y_mm = float(row["PIN_Y"]) * unit_scale
        key = (des, pnum, round(x_mm, 2), round(y_mm, 2))
        if key in seen:
            continue
        seen.add(key)
        by_des[des].append({
            "num": pnum,
            "net": row.get("NET_NAME", ""),
            "x_mm": x_mm,
            "y_mm": y_mm,
            "sx_mm": float(row["PAD_SIZEX"]) * unit_scale,
            "sy_mm": float(row["PAD_SIZEY"]) * unit_scale,
            "ang": float(row.get("PAD_ANGLE") or 0.0),
            "shape": row.get("PAD_SHAPE", "R"),
            "type": row.get("PIN_TYPE", "SMD"),
            "hs_mm": float(row.get("HOLE_SIZE") or 0.0) * unit_scale,
            "hl_mm": float(row.get("HOLE_LEN") or 0.0) * unit_scale,
        })
    return by_des


def load_board_silkscreen(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    pcb_start = max(i for i, l in enumerate(lines) if "DOCHEAD" in l and '"docType":"PCB"' in l)
    recs = {}
    for ln in lines[pcb_start + 1:]:
        if "||" not in ln or not ln.startswith("{"):
            continue
        hs, bs = ln.split("||", 1)
        bs_c = bs.strip().rstrip("|")
        h = json.loads(hs)
        rid = (h.get("type"), h.get("id"))
        if not bs_c:
            recs.pop(rid, None)
        else:
            recs[rid] = json.loads(bs_c)

    silk_lines = []
    silk_texts = []
    comp_centers = {}
    des_by_cid = {}
    for (t, rid), b in recs.items():
        if t == "ATTR" and b.get("key") == "Designator" and b.get("parentId"):
            des_by_cid[b["parentId"]] = b.get("value", "")
    for (t, rid), b in recs.items():
        if t == "COMPONENT" and rid in des_by_cid:
            comp_centers[des_by_cid[rid]] = (b["x"] * MIL_TO_MM, b["y"] * MIL_TO_MM)
        elif t == "POLY" and b.get("layerId") == 3:
            poly = b.get("path") or []
            nums = [float(v) * MIL_TO_MM for v in poly if isinstance(v, (int, float))]
            pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            w_mm = max(0.15, float(b.get("width", 6)) * MIL_TO_MM)
            for a, q in zip(pts[:-1], pts[1:]):
                silk_lines.append((a[0], a[1], q[0], q[1], w_mm))
        elif t == "STRING" and b.get("layerId") == 3:
            silk_texts.append((
                b.get("text", ""),
                b.get("x", 0) * MIL_TO_MM,
                b.get("y", 0) * MIL_TO_MM,
                float(b.get("fontSize", 32)) * MIL_TO_MM,
                float(b.get("angle", 0)),
            ))
    return silk_lines, silk_texts, comp_centers


def comp_style(des: str):
    if des.startswith("U"):
        return ((219, 234, 254, 195), (29, 78, 216, 255))
    if des.startswith("Q"):
        return ((224, 231, 255, 195), (67, 56, 202, 255))
    if des.startswith("L"):
        return ((254, 243, 199, 195), (180, 83, 9, 255))
    if des in ("C1404", "C1405") or re.match(r"^C[1-6]0[16]$", des):
        return ((254, 226, 226, 195), (185, 28, 28, 255))
    if des.startswith("C"):
        return ((254, 249, 195, 195), (161, 98, 7, 255))
    if des.startswith(("R", "RT")):
        return ((220, 252, 231, 195), (21, 128, 61, 255))
    if des.startswith(("F", "D")):
        return ((243, 232, 255, 195), (126, 34, 206, 255))
    if des.startswith("J"):
        return ((226, 232, 240, 205), (30, 41, 59, 255))
    return ((241, 245, 249, 200), (71, 85, 105, 255))


def draw_rotated_pill(
    base_img: Image.Image,
    cx_px: float,
    cy_px: float,
    lines: list[tuple[str, ImageFont.FreeTypeFont, tuple[int, int, int]]],
    border_col: tuple[int, int, int, int],
    rot_deg: int = 0,
    pad_x: int = 6,
    pad_y: int = 4,
    fill_col: tuple[int, int, int, int] = (255, 255, 255, 238),
    border_w: int = 2,
) -> tuple[float, float, float, float]:
    tmp_draw = ImageDraw.Draw(base_img)
    bboxes = [tmp_draw.textbbox((0, 0), txt, font=fnt) for txt, fnt, _ in lines]
    widths = [bb[2] - bb[0] for bb in bboxes]
    heights = [bb[3] - bb[1] for bb in bboxes]
    gap = max(2, int(round(0.15 * max(heights)))) if len(lines) > 1 else 0
    box_w = max(widths) + 2 * pad_x
    box_h = sum(heights) + gap * (len(lines) - 1) + 2 * pad_y

    pill = Image.new("RGBA", (int(math.ceil(box_w)) + 4, int(math.ceil(box_h)) + 4), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill)
    pd.rounded_rectangle(
        [1, 1, pill.width - 2, pill.height - 2],
        radius=min(10, max(4, int(min(box_w, box_h) * 0.22))),
        fill=fill_col,
        outline=border_col,
        width=border_w,
    )
    cur_y = 2 + pad_y
    for (txt, fnt, col), bb, h in zip(lines, bboxes, heights):
        w = bb[2] - bb[0]
        tx = pill.width * 0.5 - w * 0.5 - bb[0]
        ty = cur_y - bb[1]
        pd.text((tx, ty), txt, fill=col + (255,), font=fnt)
        cur_y += h + gap

    if rot_deg % 180 != 0:
        pill = pill.rotate(rot_deg % 180, expand=True, resample=Image.Resampling.BICUBIC)
    px0 = int(round(cx_px - pill.width * 0.5))
    py0 = int(round(cy_px - pill.height * 0.5))
    base_img.alpha_composite(pill, (px0, py0))
    return (px0, py0, px0 + pill.width, py0 + pill.height)


def comp_anchor_mm(des: str, plist: list[dict]) -> tuple[float, float, int]:
    if des.startswith(("U", "Q")):
        mp = max(plist, key=lambda p: p["sx_mm"] * p["sy_mm"])
        ax, ay = mp["x_mm"], mp["y_mm"]
    elif des in ("C1404", "C1405") or re.match(r"^C[1-6]0[16]$", des):
        ax = sum(p["x_mm"] for p in plist) / len(plist)
        ay = sum(p["y_mm"] for p in plist) / len(plist)
    elif des == "J1401":
        ax, ay = 7.2, 50.0
    elif re.match(r"^J[1-6]01$", des):
        ys = [p["y_mm"] for p in plist]
        ax = 94.8 if des in ("J501", "J601") else 95.5
        ay = 0.5 * (min(ys) + max(ys))
    elif des == "J701":
        xs = [p["x_mm"] for p in plist]
        ys = [p["y_mm"] for p in plist]
        ax = 0.5 * (min(xs) + max(xs))
        ay = 0.5 * (min(ys) + max(ys)) + 2.35
    else:
        xs = [p["x_mm"] for p in plist]
        ys = [p["y_mm"] for p in plist]
        ax = 0.5 * (min(xs) + max(xs))
        ay = 0.5 * (min(ys) + max(ys))

    rot_deg = 0
    if len(plist) == 2 and not (des in ("C1404", "C1405") or re.match(r"^C[1-6]0[16]$", des) or des == "J701"):
        dx_mm = abs(plist[0]["x_mm"] - plist[1]["x_mm"])
        dy_mm = abs(plist[0]["y_mm"] - plist[1]["y_mm"])
        if dy_mm > dx_mm + 0.1:
            rot_deg = 90
    return ax, ay, rot_deg


def render_board_viewport(
    page_img: Image.Image,
    dest_x_mm: float,
    dest_y_mm: float,
    scale_mult: float,
    y_min_mm: float,
    y_max_mm: float,
    show_sm_value: bool,
    bom_info: dict[str, dict],
    pins_by_des: dict[str, list[dict]],
    silk_lines: list,
    silk_texts: list,
    comp_centers: dict,
    axis_pt: float = 8.0,
) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Render PCB region [0..100] x [y_min_mm..y_max_mm] into page_img at exact physical scale."""
    scale = scale_mult * PX_PER_MM  # px per PCB mm
    vp_w = int(round(100.0 * scale))
    vp_h = int(round((y_max_mm - y_min_mm) * scale))

    board_img = Image.new("RGBA", (vp_w, vp_h), (248, 250, 252, 255))
    draw = ImageDraw.Draw(board_img, "RGBA")

    def b_px(x_mm: float, y_mm: float) -> tuple[float, float]:
        return (x_mm * scale, (y_max_mm - y_mm) * scale)

    def pad_bbox_bpx(p: dict) -> tuple[float, float, float, float]:
        cx, cy = b_px(p["x_mm"], p["y_mm"])
        rad = math.radians(p["ang"])
        w, h = p["sx_mm"], p["sy_mm"]
        dx = (abs(w * 0.5 * math.cos(rad)) + abs(h * 0.5 * math.sin(rad))) * scale
        dy = (abs(w * 0.5 * math.sin(rad)) + abs(h * 0.5 * math.cos(rad))) * scale
        return (cx - dx, cy - dy, cx + dx, cy + dy)

    # Pass 1: Board outline, 5mm/10mm grid, M3 mounting holes
    b0 = b_px(0.0, 100.0)
    b1 = b_px(100.0, 0.0)
    draw.rounded_rectangle(
        [b0[0], b0[1], b1[0], b1[1]],
        radius=int(round(2.2 * scale)),
        fill=(235, 244, 239, 255),
        outline=(15, 118, 110, 255),
        width=max(4, int(round(0.15 * scale))),
    )
    for mm in range(0, 101, 5):
        xp = mm * scale
        draw.line([(xp, b0[1]), (xp, b1[1])], fill=(203, 213, 225, 220) if mm % 10 == 0 else (226, 232, 240, 160), width=3 if mm % 10 == 0 else 1)
        yp = (y_max_mm - mm) * scale
        if 0 <= yp <= vp_h:
            draw.line([(b0[0], yp), (b1[0], yp)], fill=(203, 213, 225, 220) if mm % 10 == 0 else (226, 232, 240, 160), width=3 if mm % 10 == 0 else 1)

    f_m3 = font_eng(9.0 if not show_sm_value else 11.5)
    for mx, my in [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]:
        if my < y_min_mm - 4.0 or my > y_max_mm + 4.0:
            continue
        cx, cy = b_px(mx, my)
        r_ko, r_dr = 3.0 * scale, 1.6 * scale
        draw.ellipse([cx - r_ko, cy - r_ko, cx + r_ko, cy + r_ko], outline=(148, 163, 184, 190), width=3)
        draw.ellipse([cx - r_dr, cy - r_dr, cx + r_dr, cy + r_dr], fill=(255, 255, 255, 255), outline=(51, 65, 85, 255), width=4)
        draw.text((cx, cy), "M3", fill=(71, 85, 105, 255), font=f_m3, anchor="mm")

    # Component bodies & pads
    for des in sorted(pins_by_des.keys()):
        plist = pins_by_des[des]
        ys_p = [p["y_mm"] for p in plist]
        if max(ys_p) < y_min_mm - 7.0 or min(ys_p) > y_max_mm + 7.0:
            continue
        fill_c, stroke_c = comp_style(des)
        bbs = [pad_bbox_bpx(p) for p in plist]
        x0, y0 = min(b[0] for b in bbs) - 4, min(b[1] for b in bbs) - 4
        x1, y1 = max(b[2] for b in bbs) + 4, max(b[3] for b in bbs) + 4

        if des in ("C1404", "C1405"):
            cx, cy = b_px(*comp_centers.get(des, (plist[0]["x_mm"], plist[0]["y_mm"])))
            rc = 6.50 * scale
            draw.ellipse([cx - rc, cy - rc, cx + rc, cy + rc], fill=fill_c, outline=stroke_c, width=4)
        elif re.match(r"^C[1-6]0[16]$", des):
            cx, cy = b_px(*comp_centers.get(des, (plist[0]["x_mm"], plist[0]["y_mm"])))
            rc = 5.00 * scale
            draw.ellipse([cx - rc, cy - rc, cx + rc, cy + rc], fill=fill_c, outline=stroke_c, width=4)
        elif not des.startswith("TP"):
            draw.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=fill_c, outline=stroke_c, width=3)

        for p in plist:
            px, py = b_px(p["x_mm"], p["y_mm"])
            bx0, by0, bx1, by1 = pad_bbox_bpx(p)
            if des.startswith("TP"):
                r_pad, r_dr = 0.78 * scale, 0.50 * scale
                draw.ellipse([px - r_pad, py - r_pad, px + r_pad, py + r_pad], fill=(217, 164, 65, 240), outline=(120, 80, 20, 255), width=2)
                draw.ellipse([px - r_dr, py - r_dr, px + r_dr, py + r_dr], fill=(255, 255, 255, 255), outline=(51, 65, 85, 255), width=2)
            elif p["shape"] == "C":
                r_p = max(4.0, 0.5 * (bx1 - bx0))
                draw.ellipse([px - r_p, py - r_p, px + r_p, py + r_p], fill=(218, 178, 62, 235), outline=(140, 100, 20, 255), width=2)
                if p["hs_mm"] > 0:
                    r_h = 0.5 * p["hs_mm"] * scale
                    draw.ellipse([px - r_h, py - r_h, px + r_h, py + r_h], fill=(255, 255, 255, 240), outline=(71, 85, 105, 255), width=2)
            else:
                draw.rectangle([bx0, by0, bx1, by1], fill=(218, 178, 62, 235), outline=(140, 100, 20, 255), width=2)
                if p["hs_mm"] > 0:
                    r_h = 0.5 * p["hs_mm"] * scale
                    draw.ellipse([px - r_h, py - r_h, px + r_h, py + r_h], fill=(255, 255, 255, 240), outline=(71, 85, 105, 255), width=2)

    # Pass 2: Board-level silkscreen outlines & legends (raised floor >= 8.0pt)
    for x1, y1, x2, y2, w_mm in silk_lines:
        if max(y1, y2) < y_min_mm - 2.0 or min(y1, y2) > y_max_mm + 2.0:
            continue
        draw.line([b_px(x1, y1), b_px(x2, y2)], fill=(15, 23, 42, 195), width=max(2, int(round(w_mm * scale))))

    for txt, tx, ty, fs_mm, ang in silk_texts:
        if not txt or txt in ("+", "-", "G6", "G7", "G2", "G3"):
            continue
        if ty < y_min_mm + 0.5 or ty > y_max_mm - 0.5:
            continue
        px, py = b_px(tx, ty)
        pt_sz = max(8.0, fs_mm * scale / PT_TO_PX * 0.90)
        f_use = font_cn(pt_sz, bold=True) if any(ord(ch) > 127 for ch in txt) else font_eng(pt_sz)
        draw.text((px, py), txt, fill=(15, 23, 42, 235), font=f_use, anchor="mm")

    # Typography tiers per mode
    if not show_sm_value:
        # Page 1 (1.90x full-board)
        f_xl_d, f_xl_v = font_eng(11.5), font_eng(8.0, condensed=True)
        f_lg_d, f_lg_v = font_eng(9.5), font_eng(7.0, condensed=True)
        f_md_d, f_md_v = font_eng(8.8), font_eng(6.8, condensed=True)
        f_sm_d, f_sm_v = font_eng(8.8), None
        f_tp = font_eng(7.0)
        f_pol = font_cn(9.5, bold=True)
        f_pol_d14 = font_eng(8.0)
        f_pol_sm = font_eng(7.2, condensed=True)
        f_pin1 = None
        r_pin1_q, r_pin1_o = 14, 10
        bw = 2
    else:
        # Pages 2 & 3 (2.72x split landscape, ALL parts carry values)
        f_xl_d, f_xl_v = font_eng(14.5), font_eng(10.0, condensed=True)
        f_lg_d, f_lg_v = font_eng(12.0), font_eng(8.8, condensed=True)
        f_md_d, f_md_v = font_eng(10.8), font_eng(8.0, condensed=True)
        f_sm_d, f_sm_v = font_eng(9.2), font_eng(7.0, condensed=True)
        f_tp = font_eng(8.5)
        f_pol = font_cn(12.0, bold=True)
        f_pol_d14 = font_eng(10.0)
        f_pol_sm = font_eng(9.0, condensed=True)
        f_pin1 = font_cn(5.5, bold=True)
        r_pin1_q, r_pin1_o = 24, 19
        bw = 3

    # Pass 3: Designator + Value pills centered strictly on component pad center
    pill_boxes: list[tuple[str, tuple[float, float, float, float]]] = []
    large_caps = {"C1404", "C1405"}
    med_caps = {
        "C103", "C104", "C107", "C108", "C203", "C204", "C207", "C208",
        "C303", "C304", "C307", "C308", "C403", "C404", "C407", "C408",
        "C503", "C504", "C507", "C508", "C519", "C522", "C603", "C604",
        "C607", "C608", "C619", "C622", "C701", "C702", "C703", "C704",
        "C1402", "C1403",
    }

    for des in sorted(pins_by_des.keys()):
        if des.startswith("TP"):
            continue
        plist = pins_by_des[des]
        ax_mm, ay_mm, rot_deg = comp_anchor_mm(des, plist)
        # Skip components whose center falls outside this page's clipped viewport (avoid half-cut labels)
        if ay_mm < y_min_mm + 0.5 or ay_mm > y_max_mm - 0.5:
            continue

        _, stroke_c = comp_style(des)
        sv = short_val(des, bom_info.get(des, {}))
        cx_px, cy_px = b_px(ax_mm, ay_mm)

        if des in ("L101", "L201", "L301", "L401", "L501", "L601", "F1401"):
            lines = [(des, f_xl_d, (15, 23, 42)), (sv, f_xl_v, (71, 85, 105))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=0, pad_x=10, pad_y=5, border_w=bw)
        elif des in large_caps or re.match(r"^C[1-6]0[16]$", des):
            lines = [(des, f_xl_d, (15, 23, 42)), (sv, f_xl_v, (185, 28, 28))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=0, pad_x=8, pad_y=4, border_w=bw)
        elif des == "D1401":
            f_d14_v = font_eng(6.0, condensed=True) if not show_sm_value else f_lg_v
            lines = [(des, f_lg_d, (15, 23, 42)), (sv, f_d14_v, (71, 85, 105))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=0, pad_x=5, pad_y=3, border_w=bw)
        elif des == "J1401":
            lines = [(des, f_xl_d, (15, 23, 42)), (sv, f_xl_v, (30, 41, 59))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=0, pad_x=10, pad_y=5, border_w=bw)
        elif re.match(r"^J[1-6]01$", des):
            lines = [(des, f_lg_d, (15, 23, 42)), (sv, f_lg_v, (30, 41, 59))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=0, pad_x=8, pad_y=4, border_w=bw)
        elif des == "J701":
            lines = [(des, f_md_d, (15, 23, 42)), (sv, f_md_v, (30, 41, 59))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=0, pad_x=7, pad_y=3, border_w=bw)
        elif des.startswith(("U", "Q")):
            lines = [(des, f_lg_d, (15, 23, 42)), (sv, f_lg_v, (30, 64, 175))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=0, pad_x=7, pad_y=3, border_w=bw)
        elif des in ("L701", "R101", "R201", "R301", "R401", "R501", "R601") or re.match(r"^F(8|9|10|11|12|13)01$", des):
            lines = [(des, f_lg_d, (15, 23, 42)), (sv, f_lg_v, (71, 85, 105))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=rot_deg, pad_x=8, pad_y=4, border_w=bw)
        elif des in med_caps:
            lines = [(des, f_md_d, (15, 23, 42)), (sv, f_md_v, (71, 85, 105))]
            bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=rot_deg, pad_x=6, pad_y=3, border_w=bw)
        else:
            if show_sm_value and sv and f_sm_v is not None:
                lines = [(des, f_sm_d, (15, 23, 42)), (sv, f_sm_v, (51, 65, 85))]
                bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=rot_deg, pad_x=5, pad_y=2, fill_col=(255, 255, 255, 234), border_w=bw)
            else:
                lines = [(des, f_sm_d, (15, 23, 42))]
                bb = draw_rotated_pill(board_img, cx_px, cy_px, lines, stroke_c, rot_deg=rot_deg, pad_x=5, pad_y=3, fill_col=(255, 255, 255, 236), border_w=bw)
        pill_boxes.append((des, bb))

    # Pass 4 (topmost): Polarity markers, TP pad labels & Pin-1 red badges so nothing occludes them
    draw = ImageDraw.Draw(board_img, "RGBA")
    for des in sorted(pins_by_des.keys()):
        plist = pins_by_des[des]
        ys_p = [p["y_mm"] for p in plist]
        if max(ys_p) < y_min_mm - 2.0 or min(ys_p) > y_max_mm + 2.0:
            continue
        if des.startswith("TP"):
            lbl_map = {"1": "G6", "2": "G7", "3": "G2", "4": "G3", "5": "-"}
            idx = des[-1]
            px, py = b_px(plist[0]["x_mm"], plist[0]["y_mm"])
            if 0 <= py <= vp_h:
                draw.text((px, py), lbl_map.get(idx, des), fill=(15, 23, 42, 255), font=f_tp, anchor="mm")
            continue

        if des in large_caps or re.match(r"^C[1-6]0[16]$", des):
            for p in plist:
                px, py = b_px(p["x_mm"], p["y_mm"])
                if not (0 <= py <= vp_h):
                    continue
                if p["num"] == "1":
                    draw.text((px, py), "+", fill=(220, 38, 38, 255), font=f_pol, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255, 240))
                elif p["num"] == "2":
                    draw.text((px, py), "−", fill=(30, 64, 175, 255), font=f_pol, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255, 240))

        if des == "D1401":
            for p in plist:
                px, py = b_px(p["x_mm"], p["y_mm"])
                if not (0 <= py <= vp_h):
                    continue
                if p["num"] == "1":
                    draw.text((px, py), "K(-)", fill=(220, 38, 38, 255), font=f_pol_d14, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255, 240))
                elif p["num"] == "2":
                    draw.text((px, py), "A(+)", fill=(30, 64, 175, 255), font=f_pol_d14, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255, 240))

        if des == "J1401":
            for p in plist:
                px, py = b_px(p["x_mm"], p["y_mm"])
                if not (0 <= py <= vp_h):
                    continue
                if p["num"] == "2":
                    draw.text((px, py), "+31.5V", fill=(220, 38, 38, 255), font=f_pol_sm, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255, 240))
                elif p["num"] == "1":
                    draw.text((px, py), "GND(-)", fill=(30, 64, 175, 255), font=f_pol_sm, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255, 240))

        if des == "J701":
            for p in plist:
                px, py = b_px(p["x_mm"], p["y_mm"])
                if not (0 <= py <= vp_h):
                    continue
                if p["num"] == "2":
                    draw.text((px, py), "+12V", fill=(220, 38, 38, 255), font=f_pol_sm, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255, 240))
                elif p["num"] == "1":
                    draw.text((px, py), "GND", fill=(30, 64, 175, 255), font=f_pol_sm, anchor="mm", stroke_width=3, stroke_fill=(255, 255, 255, 240))

        if des.startswith(("U", "Q")) or (des.startswith("D") and des != "D1401"):
            p1 = next((p for p in plist if p["num"] == "1"), None)
            if p1:
                px, py = b_px(p1["x_mm"], p1["y_mm"])
                if 0 <= py <= vp_h:
                    r_d = r_pin1_q if des.startswith("Q") else r_pin1_o
                    draw.ellipse([px - r_d, py - r_d, px + r_d, py + r_d], fill=(220, 38, 38, 255), outline=(255, 255, 255, 255), width=2)
                    if f_pin1 is not None:
                        draw.text((px, py), "1", fill=(255, 255, 255, 255), font=f_pin1, anchor="mm")

    # Composite board viewport onto A4 page & draw ruler tick labels outside
    vx0, vy0 = mm_to_px(dest_x_mm), mm_to_px(dest_y_mm)
    page_img.alpha_composite(board_img, (vx0, vy0))
    pd = ImageDraw.Draw(page_img, "RGBA")
    pd.rectangle([vx0, vy0, vx0 + vp_w, vy0 + vp_h], outline=(100, 116, 139, 255), width=2)

    f_axis = font_eng(axis_pt)
    for mm in range(0, 101, 10):
        tx = vx0 + mm * scale
        pd.text((tx, vy0 + vp_h + mm_to_px(1.6)), f"{mm}mm", fill=(51, 65, 85, 255), font=f_axis, anchor="mt")
        if y_min_mm <= mm <= y_max_mm:
            ty = vy0 + (y_max_mm - mm) * scale
            pd.text((vx0 - mm_to_px(1.5), ty), f"{mm}mm", fill=(51, 65, 85, 255), font=f_axis, anchor="rm")

    return pill_boxes


def check_overlaps(tag: str, pill_boxes: list[tuple[str, tuple[float, float, float, float]]]) -> int:
    overlaps = []
    for i in range(len(pill_boxes)):
        d1, a = pill_boxes[i]
        for j in range(i + 1, len(pill_boxes)):
            d2, b = pill_boxes[j]
            ox = min(a[2], b[2]) - max(a[0], b[0])
            oy = min(a[3], b[3]) - max(a[1], b[1])
            if ox > 0 and oy > 0:
                overlaps.append((ox * oy, d1, d2, ox, oy))
    if overlaps:
        overlaps.sort(reverse=True)
        print(f"[WARN] {tag}: {len(overlaps)} pill overlaps found:")
        for _, d1, d2, ox, oy in overlaps[:10]:
            print(f"  {d1} <-> {d2}: ox={ox:.1f}px, oy={oy:.1f}px")
    else:
        print(f"[OK] {tag}: 0 pill overlaps across {len(pill_boxes)} components.")
    return len(overlaps)


def build_compact_lookup_entries(bom_rows: list[dict]) -> list[tuple[str, str, str]]:
    """Build concise, unambiguous (designator_pattern, value_str, kind) rows for 0805/SOT-23 parts."""
    target_fps = {"C0805", "R0805", "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL", "SOT-23-3_L2.9-W1.6-P1.90-LS2.8-BR"}
    compact_des_map = {
        "C105,C109,C112,C113,C205,C209,C212,C213,C305,C309,C312,C313,C405,C409,C412,C413,C505,C509,C512,C513,C605,C609,C612,C613": ("C1..6:{05,09,12,13} (24)", "100nF 50V X7R (C49678)"),
        "C110,C121,C210,C221,C310,C321,C410,C421,C510,C511,C610,C611": ("C1-4:{10,21}, 5-6:{10,11}", "1uF 50V X7R (C28323)"),
        "C111,C211,C311,C411": ("C111, C211, C311, C411 (4)", "10uF 16V X7R (C380347)"),
        "C115,C215,C315,C415,C515,C615,C705": ("C115..C615, C705 (7)", "2.2nF 50V X7R (C107146)"),
        "C116,C216,C316,C416,C516,C616": ("C116..C616 (6)", "100pF 50V NP0 (C62768)"),
        "C117,C118,C217,C218,C317,C318,C417,C418": ("C1..4:{17,18} (8)", "330pF 50V NP0 (C107116)"),
        "C123,C223,C323,C423,C523,C623": ("C123..C623 (6)", "1nF 100V X7R (C282718)"),
        "C706": ("C706 (1)", "3.3nF 50V X7R (C107149)"),
        "C707": ("C707 (1)", "56pF 50V NP0 (C113831)"),
        "D101,D201,D301,D401,D501,D601": ("D101..D601 (6)", "USBLC6-2SC6 ESD"),
        "D102,D202,D302,D402": ("D102..D402 (4)", "PESD36VS2UT ESD"),
        "R103,R203,R303,R403,R503,R603": ("R103..R603 (6)", "20kΩ 1% (C4328)"),
        "R104,R204,R304,R404": ("R104..R404 (4)", "510Ω 1% (C17734)"),
        "R105,R205,R305,R405,R505,R506,R605,R606": ("R1-4:05, R5-6:{05,06}", "2.2Ω 500mW (C543414)"),
        "R504,R604": ("R504, R604 (2)", "2kΩ 1% (C17604)"),
        "R507,R607": ("R507, R607 (2)", "220Ω 1% (C2933369)"),
        "R701": ("R701 (1)", "60.4kΩ 1% (C48806)"),
        "R702": ("R702 (1)", "453kΩ 1% (C17702)"),
        "R703": ("R703 (1)", "49.9kΩ 1% (C17719)"),
        "R704": ("R704 (1)", "220kΩ 1% (C17556)"),
        "R1401,R1402": ("R1401, R1402 (2)", "10kΩ 1% (C17414)"),
        "RT101,RT201,RT301,RT401": ("RT101..RT401 (4)", "100kΩ NTC 4250K"),
        "RT501,RT601": ("RT501, RT601 (2)", "10kΩ NTC 3435K"),
    }
    entries: list[tuple[str, str, str]] = []
    for row in bom_rows:
        fp = (row.get("Footprint") or "").strip()
        if fp not in target_fps:
            continue
        des_key = (row.get("Designator") or "").replace(" ", "").strip()
        kind = "C" if fp == "C0805" else ("D" if fp.startswith("SOT") else "R")
        if des_key in compact_des_map:
            lbl, val = compact_des_map[des_key]
        else:
            lbl = des_key
            val = (row.get("Value") or row.get("Comment") or "").strip()
        entries.append((lbl, val, kind))
    return entries


def render_page1_a4_portrait(bom_info, bom_rows, pins_by_des, silk_lines, silk_texts, comp_centers) -> tuple[Image.Image, int]:
    page = Image.new("RGBA", A4_PORTRAIT_PX, (255, 255, 255, 255))
    draw = ImageDraw.Draw(page, "RGBA")

    f_title = font_cn(14.5, bold=True)
    f_sub = font_cn(7.8, bold=False)
    draw.text((mm_to_px(7.0), mm_to_px(5.8)), "六口 620W 快充模块 v2.0.2 — A4 顶层焊接定位图（单页全板 + 速查表）", fill=(15, 23, 42, 255), font=f_title)
    draw.text(
        (mm_to_px(7.0), mm_to_px(12.8)),
        "比例 1.90:1 (190×190mm) | 红点●=Pin1 | 红+/蓝−=极性 | TP*=DNP排针孔(孔内标脚) | 0805/SOT23 参数见表，带参数超大版见PDF第2/3页",
        fill=(71, 85, 105, 255),
        font=f_sub,
    )

    pill_boxes = render_board_viewport(
        page_img=page,
        dest_x_mm=13.5,
        dest_y_mm=18.5,
        scale_mult=1.90,
        y_min_mm=0.0,
        y_max_mm=100.0,
        show_sm_value=False,
        bom_info=bom_info,
        pins_by_des=pins_by_des,
        silk_lines=silk_lines,
        silk_texts=silk_texts,
        comp_centers=comp_centers,
        axis_pt=7.5,
    )
    ov = check_overlaps("Page1_A4_Portrait_1.90x", pill_boxes)

    # 8-item color/polarity legend at Y = 215.5 .. 226.5 mm
    legend = [
        ((219, 234, 254), (29, 78, 216), "主控/协议IC (U* · 中心在EP)"),
        ((224, 231, 255), (67, 56, 202), "功率/开关MOS (Q* · 中心在漏极)"),
        ((254, 243, 199), (180, 83, 9), "功率电感 (L* · 中心跨两焊盘)"),
        ((254, 226, 226), (185, 28, 28), "固态/电解电容 (红+/蓝−在孔心)"),
        ((254, 249, 195), (161, 98, 7), "MLCC电容 (C* · 居中跨焊盘)"),
        ((220, 252, 231), (21, 128, 61), "电阻/NTC (R*,RT* · 居中跨焊盘)"),
        ((243, 232, 255), (126, 34, 206), "保险丝/TVS/ESD (F*,D*)"),
        ((241, 245, 249), (100, 116, 139), "2.54排针孔 (TP* · DNP免焊)"),
    ]
    f_leg = font_cn(7.5, bold=False)
    for idx, (fc, sc, name) in enumerate(legend):
        col_i = idx % 4
        row_i = idx // 4
        rx = mm_to_px(7.0 + col_i * 49.0)
        ry = mm_to_px(215.8 + row_i * 5.2)
        draw.rounded_rectangle([rx, ry, rx + mm_to_px(4.2), ry + mm_to_px(3.4)], radius=4, fill=fc + (255,), outline=sc + (255,), width=3)
        draw.text((rx + mm_to_px(5.2), ry + mm_to_px(1.7)), name, fill=(15, 23, 42, 255), font=f_leg, anchor="lm")

    # 3-column 0805 / SOT-23 BOM Quick Lookup Table at Y = 227.5 .. 290.5 mm
    entries = build_compact_lookup_entries(bom_rows)
    tbl_x0, tbl_y0 = mm_to_px(7.0), mm_to_px(227.5)
    tbl_x1, tbl_y1 = mm_to_px(203.0), mm_to_px(290.8)
    hdr_h = mm_to_px(5.6)
    draw.rounded_rectangle([tbl_x0, tbl_y0, tbl_x1, tbl_y1], radius=8, fill=(248, 250, 252, 255), outline=(148, 163, 184, 255), width=2)
    draw.rectangle([tbl_x0 + 1, tbl_y0 + 1, tbl_x1 - 1, tbl_y0 + hdr_h], fill=(226, 232, 240, 255))
    draw.text(
        (tbl_x0 + mm_to_px(3.0), tbl_y0 + hdr_h * 0.5),
        f"0805 / SOT-23 紧凑元件参数速查表（共 {len(entries)} 组 · 对应全板 113 颗贴片电阻/电容/NTC/ESD）",
        fill=(15, 23, 42, 255),
        font=font_cn(8.5, bold=True),
        anchor="lm",
    )

    n_cols = 3
    n_rows = math.ceil(len(entries) / n_cols)  # 8 rows for 23 entries
    col_w = (tbl_x1 - tbl_x0) / n_cols
    body_y0 = tbl_y0 + hdr_h
    row_h = (tbl_y1 - body_y0 - mm_to_px(0.8)) / n_rows
    f_tbl_d = font_eng(7.6)
    f_tbl_v = font_cn(7.6, bold=False)

    for c_idx in range(1, n_cols):
        lx = int(round(tbl_x0 + c_idx * col_w))
        draw.line([(lx, body_y0), (lx, tbl_y1)], fill=(203, 213, 225, 255), width=2)

    badge_cols = {
        "C": ((254, 249, 195, 255), (161, 98, 7, 255)),
        "R": ((220, 252, 231, 255), (21, 128, 61, 255)),
        "D": ((243, 232, 255, 255), (126, 34, 206, 255)),
    }
    for idx, (lbl, val, kind) in enumerate(entries):
        c_idx = idx // n_rows
        r_idx = idx % n_rows
        cx0 = int(round(tbl_x0 + c_idx * col_w))
        ry0 = int(round(body_y0 + r_idx * row_h))
        ry1 = int(round(ry0 + row_h))
        if r_idx % 2 == 1:
            draw.rectangle([cx0 + 2, ry0, int(round(cx0 + col_w)) - 2, ry1], fill=(241, 245, 249, 255))
        fc, sc = badge_cols[kind]
        ym = 0.5 * (ry0 + ry1)
        bx = cx0 + mm_to_px(1.8)
        draw.rectangle([bx, ry0 + mm_to_px(1.5), bx + mm_to_px(1.5), ry1 - mm_to_px(1.5)], fill=fc, outline=sc, width=2)
        draw.text((bx + mm_to_px(2.4), ym), lbl, fill=(15, 23, 42, 255), font=f_tbl_d, anchor="lm")
        draw.text((int(round(cx0 + col_w)) - mm_to_px(1.8), ym), val, fill=(51, 65, 85, 255), font=f_tbl_v, anchor="rm")

    return page.convert("RGB"), ov


def render_split_landscape(
    tag: str,
    title_str: str,
    sub_str: str,
    y_min_mm: float,
    y_max_mm: float,
    bom_info,
    pins_by_des,
    silk_lines,
    silk_texts,
    comp_centers,
) -> tuple[Image.Image, int]:
    page = Image.new("RGBA", A4_LANDSCAPE_PX, (255, 255, 255, 255))
    draw = ImageDraw.Draw(page, "RGBA")

    draw.text((mm_to_px(16.5), mm_to_px(5.2)), title_str, fill=(15, 23, 42, 255), font=font_cn(14.0, bold=True))
    draw.text((mm_to_px(16.5), mm_to_px(12.2)), sub_str, fill=(71, 85, 105, 255), font=font_cn(8.2, bold=False))

    pill_boxes = render_board_viewport(
        page_img=page,
        dest_x_mm=16.5,
        dest_y_mm=19.0,
        scale_mult=2.72,
        y_min_mm=y_min_mm,
        y_max_mm=y_max_mm,
        show_sm_value=True,
        bom_info=bom_info,
        pins_by_des=pins_by_des,
        silk_lines=silk_lines,
        silk_texts=silk_texts,
        comp_centers=comp_centers,
        axis_pt=8.5,
    )
    ov = check_overlaps(tag, pill_boxes)

    # Bottom concise legend strip at Y = 197.5 mm
    legend = [
        ((219, 234, 254), (29, 78, 216), "IC(U*)"),
        ((224, 231, 255), (67, 56, 202), "MOS(Q*)"),
        ((254, 243, 199), (180, 83, 9), "电感(L*)"),
        ((254, 226, 226), (185, 28, 28), "电解(红+/蓝−)"),
        ((254, 249, 195), (161, 98, 7), "MLCC电容(C*)"),
        ((220, 252, 231), (21, 128, 61), "电阻/NTC(R*,RT*)"),
        ((243, 232, 255), (126, 34, 206), "保险丝/TVS/ESD"),
    ]
    f_leg = font_cn(8.0, bold=False)
    cur_x = 16.5
    ry = mm_to_px(197.5)
    for fc, sc, name in legend:
        rx = mm_to_px(cur_x)
        draw.rounded_rectangle([rx, ry, rx + mm_to_px(4.5), ry + mm_to_px(3.6)], radius=4, fill=fc + (255,), outline=sc + (255,), width=3)
        draw.text((rx + mm_to_px(5.5), ry + mm_to_px(1.8)), name, fill=(15, 23, 42, 255), font=f_leg, anchor="lm")
        cur_x += 38.8

    return page.convert("RGB"), ov


def main() -> None:
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    bom_info, bom_rows = load_bom_info()
    pins_by_des = load_fpt_pins()
    silk_lines, silk_texts, comp_centers = load_board_silkscreen(EPCB_PATH)

    p1, ov1 = render_page1_a4_portrait(bom_info, bom_rows, pins_by_des, silk_lines, silk_texts, comp_centers)
    p2, ov2 = render_split_landscape(
        "Page2_A4_Landscape_Upper_2.72x",
        "六口 620W 快充模块 v2.0.2 — A4 放大免查表焊接图（上半板：Ch1–Ch4 140W Type-C + 总输入保护区）",
        "比例 2.72:1 (Y = 39..101 mm) | 全板元件直接双行显示【位号 9.2–14.5pt + 阻容值/型号 7.0–10pt】| 红点●+1=Pin1 | 红+/蓝−=极性",
        39.0,
        101.0,
        bom_info,
        pins_by_des,
        silk_lines,
        silk_texts,
        comp_centers,
    )
    p3, ov3 = render_split_landscape(
        "Page3_A4_Landscape_Lower_2.72x",
        "六口 620W 快充模块 v2.0.2 — A4 放大免查表焊接图（下半板：XT60输入 + Ch5–Ch6 30W USB-A + 12V辅助电源）",
        "比例 2.72:1 (Y = -1..61 mm) | 与第2页含 22mm 重叠过渡区 | 全板元件直接双行显示【位号 + 阻容值/型号】| TP*=DNP排针孔",
        -1.0,
        61.0,
        bom_info,
        pins_by_des,
        silk_lines,
        silk_texts,
        comp_centers,
    )

    p1.save(OUT_PNG, format="PNG", dpi=(DPI, DPI), optimize=True)
    p1.save(OUT_PDF, format="PDF", resolution=float(DPI), save_all=True, append_images=[p2, p3])
    print(f"Saved {OUT_PNG} ({p1.size[0]}x{p1.size[1]} px @ {DPI} DPI)")
    print(f"Saved {OUT_PDF} (3 pages: Page1 Portrait + Page2/3 Landscape @ {DPI} DPI)")
    if ov1 + ov2 + ov3 > 0:
        raise RuntimeError(f"Detected label overlaps: ov1={ov1}, ov2={ov2}, ov3={ov3}")


if __name__ == "__main__":
    main()
