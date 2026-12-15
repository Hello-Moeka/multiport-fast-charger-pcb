"""Generate high-resolution Top Hand-Soldering Assembly Map PNG for FastCharger v2.0."""
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2")
EPCB_PATH = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PLACED_PINS_PATH = ROOT / "project" / "pcb_placed_pins.json"
BOM_CSV_PATH = ROOT / "bom_v2_cost_optimized.csv"
OUT_PNG = ROOT / "outputs" / "FastCharger_V2_Assembly_Map_Top.png"

MIL_TO_MM = 0.0254
IMG_W = 3400
IMG_H = 3600
MARGIN_L = 180
MARGIN_T = 220
BOARD_PX = 3040  # 30.4 px / mm
SCALE = BOARD_PX / 100.0


def to_px(x_mm: float, y_mm: float):
    return (MARGIN_L + x_mm * SCALE, MARGIN_T + (100.0 - y_mm) * SCALE)


def load_font(size: int, bold: bool = False):
    cands = (
        [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for c in cands:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def load_bom_values():
    import csv
    val_map = {}
    if not BOM_CSV_PATH.exists():
        return val_map
    with BOM_CSV_PATH.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            val = (row.get("Comment") or row.get("Value") or "").strip()
            des_str = row.get("Designator") or ""
            for d in des_str.replace(" ", "").split(","):
                if d:
                    val_map[d] = val
    return val_map


def short_val(des: str, raw: str) -> str:
    if not raw:
        return ""
    parts = raw.split()
    s = parts[1] if (parts[0].upper() == "NTC" and len(parts) > 1) else parts[0]
    for k, v in [("uF", "µF"), ("ohm", "Ω"), ("Ohm", "Ω"), ("mOhm", "mΩ")]:
        s = s.replace(k, v)
    return s[:12]


def parse_silkscreen_from_epcb2(path: Path):
    dec = json.JSONDecoder()
    lines = path.read_text(encoding="utf-8").splitlines()
    pcb_start = max(i for i, l in enumerate(lines) if "DOCHEAD" in l and '"docType":"PCB"' in l)
    recs = {}
    for ln in lines[pcb_start + 1:]:
        if "||" not in ln:
            continue
        hs, bs = ln.split("||", 1)
        bs = bs.strip()
        h = json.loads(hs)
        rid = (h.get("type"), h.get("id"))
        if not bs or bs == "|":
            recs.pop(rid, None)
        else:
            recs[rid] = dec.raw_decode(bs)[0]

    silk_lines = []
    silk_texts = []
    comp_des_attrs = []
    comps = {}
    for (t, rid), b in recs.items():
        if t == "COMPONENT":
            comps[rid] = b
        elif t == "POLY" and b.get("layerId") == 3:
            poly = b.get("path") or (b.get("polygon", {}).get("polygon", []) if isinstance(b.get("polygon"), dict) else (b.get("polygon") or []))
            nums = []
            for item in poly:
                if isinstance(item, (int, float)):
                    nums.append(float(item) * MIL_TO_MM)
            pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            w_mm = max(0.12, b.get("lineWidth", b.get("width", 5)) * MIL_TO_MM)
            for a, q in zip(pts[:-1], pts[1:]):
                silk_lines.append((a[0], a[1], q[0], q[1], w_mm))
        elif t == "STRING" and b.get("layerId") == 3:
            silk_texts.append((
                b.get("text", ""),
                b.get("x", 0) * MIL_TO_MM,
                b.get("y", 0) * MIL_TO_MM,
                b.get("fontSize", 40) * MIL_TO_MM,
                b.get("angle", 0),
            ))
        elif t == "ATTR" and b.get("key") == "Designator" and b.get("valueVisible", b.get("show", False)):
            comp_des_attrs.append((
                b.get("value", ""),
                b.get("x", 0) * MIL_TO_MM,
                b.get("y", 0) * MIL_TO_MM,
                b.get("fontSize", 32) * MIL_TO_MM,
                b.get("angle", 0),
            ))
    return silk_lines, silk_texts, comp_des_attrs


def main():
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    val_map = load_bom_values()
    silk_lines, silk_texts, comp_des_attrs = parse_silkscreen_from_epcb2(EPCB_PATH)

    img = Image.new("RGBA", (IMG_W, IMG_H), (248, 250, 252, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    f_title = load_font(44, bold=True)
    f_sub = load_font(25, bold=False)
    f_des_lg = load_font(20, bold=True)
    f_des_sm = load_font(15, bold=True)
    f_val_sm = load_font(13, bold=False)
    f_grid = load_font(20, bold=False)

    # Header
    draw.text((MARGIN_L, 48), "六口 760W 快充模块 v2.0.1 — 顶层手工焊接与元件摆位对照图 (Top Assembly Map)", fill=(15, 23, 42), font=f_title)
    draw.text((MARGIN_L, 110), "215 颗贴装/插件元件 + 20 个 2.54mm 调试排针孔 (DNP) | 红点 ● = Pin 1 / 阴极 | 红十字 + = 电容正极 | R2.2mm 板角倒圆 | R105..R606 = 2.2Ω 0.5W (C2078808)", fill=(71, 85, 105), font=f_sub)

    # Board background (R2.2mm rounded corners) & 5mm / 10mm ruler grid
    b0 = to_px(0, 100)
    b1 = to_px(100, 0)
    draw.rounded_rectangle([b0[0], b0[1], b1[0], b1[1]], radius=int(round(2.2 * SCALE)), fill=(235, 244, 239, 255), outline=(15, 118, 110, 255), width=4)
    for mm in range(0, 101, 5):
        xp = MARGIN_L + mm * SCALE
        yp = MARGIN_T + (100.0 - mm) * SCALE
        col = (203, 213, 225, 190) if mm % 10 == 0 else (226, 232, 240, 140)
        draw.line([(xp, MARGIN_T), (xp, MARGIN_T + BOARD_PX)], fill=col, width=2 if mm % 10 == 0 else 1)
        draw.line([(MARGIN_L, yp), (MARGIN_L + BOARD_PX, yp)], fill=col, width=2 if mm % 10 == 0 else 1)
        if mm % 10 == 0:
            draw.text((xp - 14, MARGIN_T + BOARD_PX + 12), f"{mm}mm", fill=(71, 85, 105), font=f_grid)
            draw.text((MARGIN_L - 78, yp - 12), f"{mm}mm", fill=(71, 85, 105), font=f_grid)

    # M3 mounting holes
    for mx, my in [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]:
        cx, cy = to_px(mx, my)
        r4 = 4.0 * SCALE
        r_dr = 1.6 * SCALE
        draw.ellipse([cx - r4, cy - r4, cx + r4, cy + r4], outline=(148, 163, 184, 180), width=2)
        draw.ellipse([cx - r_dr, cy - r_dr, cx + r_dr, cy + r_dr], fill=(255, 255, 255, 255), outline=(51, 65, 85, 255), width=3)

    # Category colors
    def comp_style(des: str):
        if des.startswith("U"):
            return ((219, 234, 254, 235), (29, 78, 216, 255))
        if des.startswith("Q"):
            return ((224, 231, 255, 235), (67, 56, 202, 255))
        if des.startswith("L"):
            return ((254, 243, 199, 235), (180, 83, 9, 255))
        if des in ("C1404", "C1405") or any(des == f"C{k}01" or des == f"C{k}06" for k in range(1, 7)):
            return ((254, 226, 226, 235), (185, 28, 28, 255))
        if des.startswith("C"):
            return ((254, 249, 195, 230), (161, 98, 7, 255))
        if des.startswith(("R", "RT")):
            return ((220, 252, 231, 235), (21, 128, 61, 255))
        if des.startswith(("F", "D")):
            return ((243, 232, 255, 235), (126, 34, 206, 255))
        if des.startswith("J"):
            return ((226, 232, 240, 240), (30, 41, 59, 255))
        if des.startswith("TP"):
            return ((241, 245, 249, 220), (100, 116, 139, 255))
        return ((241, 245, 249, 230), (71, 85, 105, 255))

    # Draw pads and component courtyard/body boxes
    for des, info in sorted(placed.items()):
        fill_c, stroke_c = comp_style(des)
        pins = info.get("pins", [])
        if not pins:
            continue
        pxs, pys = [], []
        pin1_xy = None
        pos_xy = None
        for p in pins:
            cx, cy = to_px(p["x_mm"], p["y_mm"])
            ps = p.get("pad") or ["RECT", 24, 24]
            pw = float(ps[1] if isinstance(ps[1], (int, float)) else 24) * MIL_TO_MM
            ph = float(ps[2] if len(ps) > 2 and isinstance(ps[2], (int, float)) else pw) * MIL_TO_MM
            rad = math.radians(p.get("rot", 0))
            dx = (abs(pw * 0.5 * math.cos(rad)) + abs(ph * 0.5 * math.sin(rad))) * SCALE
            dy = (abs(pw * 0.5 * math.sin(rad)) + abs(ph * 0.5 * math.cos(rad))) * SCALE
            pxs.extend([cx - dx, cx + dx])
            pys.extend([cy - dy, cy + dy])
            pad_col = (212, 175, 55, 210) if p.get("layer") == 1 else (180, 130, 40, 225)
            if des.startswith("TP"):
                r_tp = 0.78 * SCALE
                r_dr = 0.50 * SCALE
                draw.ellipse([cx - r_tp, cy - r_tp, cx + r_tp, cy + r_tp], fill=(217, 164, 65, 235), outline=(120, 80, 20, 255), width=2)
                draw.ellipse([cx - r_dr, cy - r_dr, cx + r_dr, cy + r_dr], fill=(255, 255, 255, 255), outline=(51, 65, 85, 255), width=1)
            else:
                draw.rectangle([cx - dx, cy - dy, cx + dx, cy + dy], fill=pad_col, outline=(161, 120, 30, 200), width=1)
            pnum = str(p.get("num", ""))
            if pnum in ("1", "A1"):
                pin1_xy = (cx, cy)
            if pnum == "1" and (des in ("C1404", "C1405") or any(des in (f"C{k}01", f"C{k}06") for k in range(1, 7))):
                pos_xy = (cx, cy)

        if des.startswith("TP"):
            continue

        # Circular vs rectangular body outline
        if des in ("C1404", "C1405"):
            cx, cy = to_px(info["x_mm"], info["y_mm"])
            rc = 6.35 * SCALE
            draw.ellipse([cx - rc, cy - rc, cx + rc, cy + rc], fill=fill_c, outline=stroke_c, width=3)
        elif any(des in (f"C{k}01", f"C{k}06") for k in range(1, 7)):
            cx, cy = to_px(info["x_mm"], info["y_mm"])
            rc = 5.15 * SCALE
            draw.ellipse([cx - rc, cy - rc, cx + rc, cy + rc], fill=fill_c, outline=stroke_c, width=3)
        else:
            x0, x1 = min(pxs) - 3, max(pxs) + 3
            y0, y1 = min(pys) - 3, max(pys) + 3
            draw.rectangle([x0, y0, x1, y1], fill=fill_c, outline=stroke_c, width=2)

        # Pin-1 red dot on polarized parts / ICs / MOSFETs / diodes
        if pin1_xy and des.startswith(("U", "Q", "D")):
            r_dot = 5.5
            draw.ellipse([pin1_xy[0] - r_dot, pin1_xy[1] - r_dot, pin1_xy[0] + r_dot, pin1_xy[1] + r_dot], fill=(220, 38, 38, 255))
        # Red '+' on electrolytic & solid caps
        if pos_xy:
            px, py = pos_xy
            draw.line([(px - 9, py), (px + 9, py)], fill=(220, 38, 38, 255), width=4)
            draw.line([(px, py - 9), (px, py + 9)], fill=(220, 38, 38, 255), width=4)

    # Draw custom Top Silkscreen lines (including 4x 1x5P GPIO header boxes!)
    for x1, y1, x2, y2, w_mm in silk_lines:
        p1, p2 = to_px(x1, y1), to_px(x2, y2)
        draw.line([p1, p2], fill=(15, 23, 42, 235), width=max(2, int(round(w_mm * SCALE))))

    def draw_centered_text(txt, cx_px, cy_px, font_obj, fill_col, rot_deg=0):
        if rot_deg == 90:
            bb = draw.textbbox((0, 0), txt, font=font_obj)
            tw, th = max(4, bb[2] - bb[0] + 6), max(4, bb[3] - bb[1] + 6)
            timg = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            ImageDraw.Draw(timg).text((tw / 2, th / 2), txt, fill=fill_col, font=font_obj, anchor="mm")
            rimg = timg.rotate(90, expand=True)
            img.alpha_composite(rimg, (int(round(cx_px - rimg.width / 2)), int(round(cy_px - rimg.height / 2))))
        else:
            draw.text((cx_px, cy_px), txt, fill=fill_col, font=font_obj, anchor="mm")

    # Draw Top Silkscreen strings (board title, GPIO header pin legends, '+' marks)
    for txt, tx, ty, fs_mm, ang in silk_texts:
        if not txt:
            continue
        px, py = to_px(tx, ty)
        f_use = load_font(max(14, int(round(fs_mm * SCALE * 0.82))), bold=True)
        draw_centered_text(txt, px, py, f_use, (15, 23, 42, 255), int(round(ang)) % 180)

    # Draw every soldered component's Designator (at its exact CENTER_CENTER silkscreen coordinate) + short value
    silk_des_pos = {d: (x, y, ang) for d, x, y, _, ang in comp_des_attrs if d and not d.startswith("TP")}
    for des, info in sorted(placed.items()):
        if des.startswith("TP"):
            continue
        cx, cy = to_px(info["x_mm"], info["y_mm"])
        sv = short_val(des, val_map.get(des, ""))
        is_big = des.startswith(("U", "L", "J", "F")) or des in ("C1404", "C1405", "D1401") or any(des in (f"C{k}01", f"C{k}06") for k in range(1, 7))
        if is_big:
            lbl = f"{des}\n{sv}" if sv else des
            bb = draw.multiline_textbbox((0, 0), lbl, font=f_des_lg, align="center", spacing=2)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            draw.multiline_text((cx - tw / 2, cy - th / 2), lbl, fill=(15, 23, 42, 255), font=f_des_lg, align="center", spacing=2)
        else:
            if des in silk_des_pos:
                sx, sy, sang = silk_des_pos[des]
                lx, ly = to_px(sx, sy)
                draw_centered_text(des, lx, ly, f_des_sm, (15, 23, 42, 255), int(round(sang)) % 180)
            else:
                draw_centered_text(des, cx, cy - 12, f_des_sm, (15, 23, 42, 255), 0)
            if sv:
                draw_centered_text(sv, cx, cy, f_val_sm, (51, 65, 85, 230), 0)

    # Legend bar at bottom
    legend = [
        ((219, 234, 254), (29, 78, 216), "主控/协议 IC (U*)"),
        ((224, 231, 255), (67, 56, 202), "功率/VBUS MOS (Q*)"),
        ((254, 243, 199), (180, 83, 9), "功率电感 (L*)"),
        ((254, 226, 226), (185, 28, 28), "固态/电解电容 (注意 + 极)"),
        ((254, 249, 195), (161, 98, 7), "MLCC 陶瓷电容 (C*)"),
        ((220, 252, 231), (21, 128, 61), "电阻 / NTC (R*, RT*)"),
        ((243, 232, 255), (126, 34, 206), "保险丝 / TVS / ESD (F*, D*)"),
        ((241, 245, 249), (100, 116, 139), "2.54mm 调试排针孔 (DNP 免焊)"),
    ]
    lx = MARGIN_L
    ly = IMG_H - 125
    for idx, (fc, sc, name) in enumerate(legend):
        rx = MARGIN_L + (idx % 4) * 760
        ry = ly + (idx // 4) * 50
        draw.rectangle([rx, ry, rx + 34, ry + 28], fill=fc + (255,), outline=sc + (255,), width=3)
        draw.text((rx + 46, ry - 1), name, fill=(15, 23, 42, 255), font=f_sub)

    img.convert("RGB").save(OUT_PNG, quality=95)
    print(f"Saved high-res Top Assembly Map -> {OUT_PNG} ({IMG_W}x{IMG_H} px)")


if __name__ == "__main__":
    main()
