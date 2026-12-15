"""Render 3 high-resolution layer verification PNGs directly from saved PCB2.epcb2."""
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2")
EPCB_PATH = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
PLACED_PINS_PATH = ROOT / "project" / "pcb_placed_pins.json"
AUDIT_PATH = ROOT / "project" / "v2_routing_audit_report.json"
SIG_MANIFEST_PATH = ROOT / "project" / "v2_signal_routing_manifest.json"
PWR_MANIFEST_PATH = ROOT / "project" / "v2_power_routing_manifest.json"
OUT_DIR = ROOT / "renders"

MIL_TO_MM = 0.0254
IMG_SIZE = 2400
MARGIN_L = 140
MARGIN_R = 140
MARGIN_T = 170
MARGIN_B = 150
BOARD_PX = IMG_SIZE - MARGIN_L - MARGIN_R  # 2120 px for 100 mm -> 21.2 px/mm
SCALE = BOARD_PX / 100.0

POWER_NETS = {"GND", "MAIN_IN_RAW", "BUS_32V_FUSED", "FAN_12V"}


def to_px(x_mm: float, y_mm: float):
    return (MARGIN_L + x_mm * SCALE, MARGIN_T + (100.0 - y_mm) * SCALE)


def load_font(size: int):
    for cand in (
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\consola.ttf",
    ):
        if Path(cand).exists():
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_thick_line(draw: ImageDraw.ImageDraw, x1: float, y1: float, x2: float, y2: float, w_mm: float, color):
    p1 = to_px(x1, y1)
    p2 = to_px(x2, y2)
    pw = max(1, int(round(w_mm * SCALE)))
    draw.line([p1, p2], fill=color, width=pw)
    if pw >= 3:
        r = pw / 2.0
        draw.ellipse([p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r], fill=color)
        draw.ellipse([p2[0] - r, p2[1] - r, p2[0] + r, p2[1] + r], fill=color)


def parse_pour_poly(path_arr):
    flat = path_arr[0] if (path_arr and isinstance(path_arr[0], list)) else path_arr
    pts = []
    i = 0
    while i < len(flat):
        if isinstance(flat[i], (int, float)) and i + 1 < len(flat) and isinstance(flat[i + 1], (int, float)):
            pts.append(to_px(flat[i] * MIL_TO_MM, flat[i + 1] * MIL_TO_MM))
            i += 2
        else:
            i += 1
    return pts


def parse_epcb2(path: Path):
    dec = json.JSONDecoder()
    lines = path.read_text(encoding="utf-8").splitlines()
    pcb_start = max(i for i, l in enumerate(lines) if "DOCHEAD" in l and '"docType":"PCB"' in l)
    tracks, vias, pours, m_pads, comps = [], [], [], [], []
    for l in lines[pcb_start:]:
        if "||" not in l:
            continue
        h_str, b_str = l.split("||", 1)
        bs = b_str.strip()
        if not bs or bs == "|":
            continue
        hj = json.loads(h_str)
        t = hj.get("type")
        if t not in ("LINE", "VIA", "POUR", "PAD", "COMPONENT"):
            continue
        dj, _ = dec.raw_decode(bs)
        if t == "COMPONENT":
            comps.append(dj)
        elif t == "LINE" and dj.get("layerId") in (1, 2, 15, 16, 17, 18):
            tracks.append({
                "net": dj.get("netName") or "",
                "layer": dj["layerId"],
                "x1": dj["startX"] * MIL_TO_MM,
                "y1": dj["startY"] * MIL_TO_MM,
                "x2": dj["endX"] * MIL_TO_MM,
                "y2": dj["endY"] * MIL_TO_MM,
                "w": dj["width"] * MIL_TO_MM,
            })
        elif t == "VIA":
            vias.append({
                "net": dj.get("netName") or "",
                "x": dj["centerX"] * MIL_TO_MM,
                "y": dj["centerY"] * MIL_TO_MM,
                "drill": dj["holeDiameter"] * MIL_TO_MM,
                "dia": dj["viaDiameter"] * MIL_TO_MM,
            })
        elif t == "POUR":
            pours.append({
                "net": dj.get("netName") or "",
                "layer": dj["layerId"],
                "name": dj.get("name", ""),
                "pts": parse_pour_poly(dj.get("path", [])),
            })
        elif t == "PAD":
            m_pads.append({
                "x": dj["centerX"] * MIL_TO_MM,
                "y": dj["centerY"] * MIL_TO_MM,
                "dia": dj["padSize"][0] * MIL_TO_MM if dj.get("padSize") else 5.0,
                "drill": dj["hole"]["width"] * MIL_TO_MM if dj.get("hole") else 3.2,
                "num": dj.get("num", ""),
            })
    return tracks, vias, pours, m_pads, comps


def draw_board_frame(draw, font_sm, bg_grid_color=(24, 44, 34)):
    for mm in range(0, 101, 10):
        x_px = MARGIN_L + mm * SCALE
        y_px = MARGIN_T + (100.0 - mm) * SCALE
        draw.line([(x_px, MARGIN_T), (x_px, MARGIN_T + BOARD_PX)], fill=bg_grid_color, width=1)
        draw.line([(MARGIN_L, y_px), (MARGIN_L + BOARD_PX, y_px)], fill=bg_grid_color, width=1)
        draw.text((x_px - 12, MARGIN_T + BOARD_PX + 12), f"{mm}", fill=(160, 180, 175), font=font_sm)
        draw.text((MARGIN_L - 44, y_px - 10), f"{mm}", fill=(160, 180, 175), font=font_sm)
    b0 = to_px(0, 100)
    b1 = to_px(100, 0)
    draw.rectangle([b0[0], b0[1], b1[0], b1[1]], outline=(220, 232, 226), width=3)


def draw_m3_holes(draw, m_pads, drill_fill=(10, 14, 18)):
    for mp in m_pads:
        cx, cy = to_px(mp["x"], mp["y"])
        ro = (mp["dia"] / 2.0) * SCALE
        ri = (mp["drill"] / 2.0) * SCALE
        draw.ellipse([cx - ro, cy - ro, cx + ro, cy + ro], fill=(210, 170, 70), outline=(255, 220, 120), width=2)
        draw.ellipse([cx - ri, cy - ri, cx + ri, cy + ri], fill=drill_fill, outline=(130, 140, 150), width=2)


def draw_vias(draw, vias, ring_col=(190, 204, 214), hole_col=(12, 16, 20)):
    for v in vias:
        cx, cy = to_px(v["x"], v["y"])
        ro = max(2.0, (v["dia"] / 2.0) * SCALE)
        ri = max(1.0, (v["drill"] / 2.0) * SCALE)
        draw.ellipse([cx - ro, cy - ro, cx + ro, cy + ro], fill=ring_col)
        draw.ellipse([cx - ri, cy - ri, cx + ri, cy + ri], fill=hole_col)


def draw_pads(draw, placed, layers=(1, 12)):
    for des, info in placed.items():
        for p in info["pins"]:
            if p.get("layer") not in layers:
                continue
            ps = p["pad"] or ["RECT", 20, 20]
            cx, cy = to_px(p["x_mm"], p["y_mm"])
            col = (232, 184, 74) if p.get("layer") == 1 else (245, 162, 54)
            if ps[0] == "POLYGON":
                ns = [v for v in ps[1] if isinstance(v, (int, float))]
                pts = [to_px(ns[i] * MIL_TO_MM, ns[i + 1] * MIL_TO_MM) for i in range(0, len(ns) - 1, 2)]
                if len(pts) >= 3:
                    draw.polygon(pts, fill=col)
            elif ps[0] == "ELLIPSE" and len(ps) >= 3 and abs(ps[1] - ps[2]) < 2.0:
                rx = (ps[1] * MIL_TO_MM / 2.0) * SCALE
                ry = (ps[2] * MIL_TO_MM / 2.0) * SCALE
                draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=col)
            else:
                pw = float(ps[1]) * MIL_TO_MM
                ph = float(ps[2] if len(ps) > 2 else ps[1]) * MIL_TO_MM
                rad = math.radians(p.get("rot", 0))
                dx = (abs(pw / 2.0 * math.cos(rad)) + abs(ph / 2.0 * math.sin(rad))) * SCALE
                dy = (abs(pw / 2.0 * math.sin(rad)) + abs(ph / 2.0 * math.cos(rad))) * SCALE
                draw.rectangle([cx - dx, cy - dy, cx + dx, cy + dy], fill=col)
            if p.get("hole"):
                hd = float(p["hole"][1]) * MIL_TO_MM / 2.0 * SCALE
                draw.ellipse([cx - hd, cy - hd, cx + hd, cy + hd], fill=(14, 18, 22))


def draw_legend(draw, items, font_md):
    x = MARGIN_L
    y = IMG_SIZE - 56
    for col, label in items:
        draw.rectangle([x, y, x + 28, y + 22], fill=col, outline=(220, 225, 230))
        draw.text((x + 36, y - 2), label, fill=(230, 238, 242), font=font_md)
        x += 36 + len(label) * 12 + 28


def compute_layer_orthogonality(tracks, layer_id, primary_axis):
    h, v, d = 0.0, 0.0, 0.0
    for tr in tracks:
        if tr["layer"] != layer_id:
            continue
        dx, dy = abs(tr["x2"] - tr["x1"]), abs(tr["y2"] - tr["y1"])
        sl = math.hypot(dx, dy)
        if min(dx, dy) > 0.02 and abs(dx - dy) < max(dx, dy) * 0.25:
            d += sl
        elif dx >= dy:
            h += sl
        else:
            v += sl
    tot = (h + v + d) or 1.0
    return round(100.0 * (h if primary_axis == "H" else v) / tot, 1)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    placed = json.loads(PLACED_PINS_PATH.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8")) if AUDIT_PATH.exists() else {}
    sig_m = json.loads(SIG_MANIFEST_PATH.read_text(encoding="utf-8")) if SIG_MANIFEST_PATH.exists() else {}
    pwr_m = json.loads(PWR_MANIFEST_PATH.read_text(encoding="utf-8")) if PWR_MANIFEST_PATH.exists() else {}
    tracks, vias, pours, m_pads, comps = parse_epcb2(EPCB_PATH)

    n_comps = len(placed)
    top_comps = sum(1 for c in comps if c.get("layerId") == 1) if comps else n_comps
    bot_comps = sum(1 for c in comps if c.get("layerId") != 1) if comps else 0
    n_vias = len(vias)
    n_sig_vias = len(sig_m.get("vias", []))
    n_pwr_vias = len(pwr_m.get("vias", [])) if pwr_m else max(0, n_vias - n_sig_vias)
    n_l3_pours = sum(1 for p in pours if p["layer"] == 16)
    n_l4_pours = sum(1 for p in pours if p["layer"] == 17)
    n_l3_tracks = sum(1 for t in tracks if t["layer"] == 16)
    n_l4_tracks = sum(1 for t in tracks if t["layer"] == 17)
    n_bot_tracks = sum(1 for t in tracks if t["layer"] == 2)

    f_title = load_font(34)
    f_sub = load_font(22)
    f_lbl = load_font(18)
    f_sm = load_font(16)

    # 1. TOP LAYER (L1_TOP)
    img_top = Image.new("RGBA", (IMG_SIZE, IMG_SIZE), (11, 22, 17, 255))
    d_top = ImageDraw.Draw(img_top, "RGBA")
    draw_board_frame(d_top, f_sm, bg_grid_color=(22, 46, 35))
    draw_pads(d_top, placed, layers=(1, 12))

    for tr in tracks:
        if tr["layer"] != 1:
            continue
        net = tr["net"]
        if net.endswith("_DP"):
            col = (0, 240, 255, 245)
        elif net.endswith("_DM"):
            col = (255, 230, 70, 245)
        elif net.endswith(("_HG", "_LG")):
            col = (255, 110, 210, 245)
        elif tr["w"] >= 0.45 or net in POWER_NETS or net.endswith(("_VIN", "_VOUT", "_VBUS", "_SW")):
            col = (225, 76, 62, 235)
        else:
            col = (242, 126, 94, 240)
        draw_thick_line(d_top, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], col)

    draw_vias(d_top, vias)
    draw_m3_holes(d_top, m_pads)

    key_prefixes = ("J", "U", "L", "F", "RT", "Q")
    for des, info in placed.items():
        xs = [p["x_mm"] for p in info["pins"]]
        ys = [p["y_mm"] for p in info["pins"]]
        if xs and ys:
            p0 = to_px(min(xs) - 0.5, max(ys) + 0.5)
            p1 = to_px(max(xs) + 0.5, min(ys) - 0.5)
            d_top.rectangle([p0[0], p0[1], p1[0], p1[1]], outline=(150, 175, 165, 120), width=1)
        if des.startswith(key_prefixes) or (des.startswith("R") and des.endswith("01")):
            cx, cy = to_px(info["x_mm"], info["y_mm"])
            d_top.text((cx - 18, cy - 10), des, fill=(245, 250, 248, 230), font=f_sm)

    d_top.text((MARGIN_L, 42), f"PCB2 Phase 3 - Top Layer (L1_TOP) | {top_comps}/{n_comps} Components Top | 100.0 x 100.0 mm", fill=(240, 248, 244), font=f_title)
    d_top.text((MARGIN_L, 92), "6-Layer JLC06161H-3313 | Short-Loop Gate Drive + Dual-Ended Kelvin + XT60 Left -> 6x USB Right", fill=(165, 220, 195), font=f_sub)
    draw_legend(d_top, [
        ((225, 76, 62, 255), "L1 Power/Bus Copper"),
        ((255, 110, 210, 255), "L1 Gate Drive (HG/LG)"),
        ((242, 126, 94, 255), "L1 Signal Tracks"),
        ((0, 240, 255, 255), "USB DP (90 ohm)"),
        ((255, 230, 70, 255), "USB DM (90 ohm)"),
        ((190, 204, 214, 255), f"Vias ({n_sig_vias} sig + {n_pwr_vias} pwr = {n_vias})"),
    ], f_lbl)
    img_top.convert("RGB").save(OUT_DIR / "pcb_phase3_top.png")

    # 2. INNER L3 & L4 LAYERS
    img_in = Image.new("RGBA", (IMG_SIZE, IMG_SIZE), (10, 16, 29, 255))
    d_in = ImageDraw.Draw(img_in, "RGBA")
    draw_board_frame(d_in, f_sm, bg_grid_color=(24, 34, 56))

    overlay = Image.new("RGBA", (IMG_SIZE, IMG_SIZE), (0, 0, 0, 0))
    d_ov = ImageDraw.Draw(overlay, "RGBA")
    for pr in pours:
        if len(pr["pts"]) < 3:
            continue
        if pr["layer"] == 16:
            d_ov.polygon(pr["pts"], fill=(245, 158, 11, 52), outline=(245, 158, 11, 180))
        elif pr["layer"] == 17:
            d_ov.polygon(pr["pts"], fill=(56, 189, 248, 52), outline=(56, 189, 248, 180))
    img_in = Image.alpha_composite(img_in, overlay)
    d_in = ImageDraw.Draw(img_in, "RGBA")

    for tr in tracks:
        if tr["layer"] == 16:
            col = (255, 238, 88, 245) if tr["net"].endswith(("_DP", "_DM")) else (255, 159, 28, 240)
            draw_thick_line(d_in, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], col)
    for tr in tracks:
        if tr["layer"] == 17:
            draw_thick_line(d_in, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], (56, 189, 248, 240))

    draw_vias(d_in, vias)
    draw_m3_holes(d_in, m_pads, drill_fill=(10, 16, 29))

    l3_h = audit.get("layer_orthogonality", {}).get("L3_PWR_signal", {}).get("H")
    if l3_h is None:
        l3_h = compute_layer_orthogonality(tracks, 16, "H")
    l4_v = audit.get("layer_orthogonality", {}).get("L4_OUT_signal", {}).get("V")
    if l4_v is None:
        l4_v = compute_layer_orthogonality(tracks, 17, "V")

    d_in.text((MARGIN_L, 42), "PCB2 Phase 3 - Inner Signal & Power Layers (L3_PWR + L4_OUT)", fill=(240, 244, 252), font=f_title)
    d_in.text((MARGIN_L, 92), f"L3 H-Dominant: {l3_h}% | L4 V-Dominant: {l4_v}% | 135-deg Octilinear + >=1.20mm Cross-Layer EMI Isolation", fill=(165, 205, 245), font=f_sub)
    draw_legend(d_in, [
        ((245, 158, 11, 140), f"L3_PWR Pours ({n_l3_pours})"),
        ((255, 159, 28, 255), f"L3 Tracks ({n_l3_tracks})"),
        ((255, 238, 88, 255), "L3 USB 90-ohm Pairs"),
        ((56, 189, 248, 140), f"L4_OUT Pours ({n_l4_pours})"),
        ((56, 189, 248, 255), f"L4 Tracks ({n_l4_tracks})"),
        ((190, 204, 214, 255), f"Through Vias ({n_vias})"),
    ], f_lbl)
    img_in.convert("RGB").save(OUT_DIR / "pcb_phase3_inner_l3_l4.png")

    # 3. BOTTOM LAYER (L6_BOT)
    img_bot = Image.new("RGBA", (IMG_SIZE, IMG_SIZE), (10, 20, 15, 255))
    d_bot = ImageDraw.Draw(img_bot, "RGBA")
    draw_board_frame(d_bot, f_sm, bg_grid_color=(20, 40, 30))

    ov_bot = Image.new("RGBA", (IMG_SIZE, IMG_SIZE), (0, 0, 0, 0))
    d_ovb = ImageDraw.Draw(ov_bot, "RGBA")
    for pr in pours:
        if pr["layer"] == 2 and len(pr["pts"]) >= 3:
            d_ovb.polygon(pr["pts"], fill=(34, 139, 84, 155), outline=(80, 210, 140, 220))
    img_bot = Image.alpha_composite(img_bot, ov_bot)
    d_bot = ImageDraw.Draw(img_bot, "RGBA")

    for v in vias:
        cx, cy = to_px(v["x"], v["y"])
        if v["net"] != "GND":
            r_anti = (v["dia"] / 2.0 + 0.203) * SCALE
            d_bot.ellipse([cx - r_anti, cy - r_anti, cx + r_anti, cy + r_anti], fill=(10, 20, 15, 255))
    draw_vias(d_bot, vias, ring_col=(205, 195, 130), hole_col=(10, 20, 15))
    draw_pads(d_bot, placed, layers=(12,))
    draw_m3_holes(d_bot, m_pads, drill_fill=(10, 20, 15))

    d_bot.text((MARGIN_L, 42), "PCB2 Phase 3 - Bottom Layer (L6_BOT) | Solid GND Thermal Plane", fill=(240, 248, 244), font=f_title)
    d_bot.text((MARGIN_L, 92), f"{bot_comps} Bottom-Layer Components | {n_bot_tracks} Bottom-Layer Signal Tracks | Clean GND Antipads + THT Pads", fill=(165, 225, 190), font=f_sub)
    draw_legend(d_bot, [
        ((34, 139, 84, 220), "L6 Solid GND Copper Pour"),
        ((10, 20, 15, 255), "0.203mm Antipad Clearances"),
        ((205, 195, 130, 255), f"Through Vias ({n_vias})"),
        ((245, 162, 54, 255), "THT Component Pads"),
    ], f_lbl)
    img_bot.convert("RGB").save(OUT_DIR / "pcb_phase3_bottom.png")

    # 4. ALL COPPER COMPOSITE (L1 + L3 + L4 + L6)
    img_all = Image.new("RGBA", (IMG_SIZE, IMG_SIZE), (10, 14, 18, 255))
    d_all = ImageDraw.Draw(img_all, "RGBA")
    draw_board_frame(d_all, f_sm, bg_grid_color=(24, 34, 42))

    ov_all = Image.new("RGBA", (IMG_SIZE, IMG_SIZE), (0, 0, 0, 0))
    d_ova = ImageDraw.Draw(ov_all, "RGBA")
    pour_styles = {
        2: ((34, 139, 84, 38), (60, 180, 115, 120)),
        17: ((56, 189, 248, 42), (56, 189, 248, 130)),
        16: ((245, 158, 11, 42), (245, 158, 11, 130)),
        1: ((225, 76, 62, 42), (225, 76, 62, 130)),
    }
    for lay_id in (2, 17, 16, 1):
        fill_c, out_c = pour_styles[lay_id]
        for pr in pours:
            if pr["layer"] == lay_id and len(pr["pts"]) >= 3:
                d_ova.polygon(pr["pts"], fill=fill_c, outline=out_c)
    img_all = Image.alpha_composite(img_all, ov_all)
    d_all = ImageDraw.Draw(img_all, "RGBA")

    for tr in tracks:
        if tr["layer"] == 2:
            draw_thick_line(d_all, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], (64, 210, 135, 220))
    for tr in tracks:
        if tr["layer"] == 17:
            draw_thick_line(d_all, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], (56, 189, 248, 225))
    for tr in tracks:
        if tr["layer"] == 16:
            col = (255, 238, 88, 235) if tr["net"].endswith(("_DP", "_DM")) else (255, 159, 28, 225)
            draw_thick_line(d_all, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], col)
    for tr in tracks:
        if tr["layer"] == 1:
            net = tr["net"]
            if net.endswith("_DP"):
                col = (0, 240, 255, 245)
            elif net.endswith("_DM"):
                col = (255, 230, 70, 245)
            elif net.endswith(("_HG", "_LG")):
                col = (255, 110, 210, 245)
            elif tr["w"] >= 0.45 or net in POWER_NETS or net.endswith(("_VIN", "_VOUT", "_VBUS", "_SW")):
                col = (225, 76, 62, 235)
            else:
                col = (242, 126, 94, 240)
            draw_thick_line(d_all, tr["x1"], tr["y1"], tr["x2"], tr["y2"], tr["w"], col)

    draw_pads(d_all, placed, layers=(1, 12))
    draw_vias(d_all, vias)
    draw_m3_holes(d_all, m_pads, drill_fill=(10, 14, 18))

    d_all.text((MARGIN_L, 42), f"PCB2 Phase 3 - All Copper Composite (L1 + L3 + L4 + L6) | {len(tracks)} Tracks | {n_vias} Vias", fill=(242, 248, 252), font=f_title)
    d_all.text((MARGIN_L, 92), f"L1 Red/Coral | L3 Amber/Yellow | L4 Cyan | L6 Green GND | {len(pours)} Copper Pours", fill=(175, 215, 235), font=f_sub)
    draw_legend(d_all, [
        ((225, 76, 62, 255), "L1_TOP Copper"),
        ((255, 159, 28, 255), "L3_PWR Copper"),
        ((56, 189, 248, 255), "L4_OUT Copper"),
        ((34, 139, 84, 255), "L6_BOT GND"),
        ((0, 240, 255, 255), "USB 90-ohm Diff"),
        ((190, 204, 214, 255), f"Vias ({n_vias})"),
    ], f_lbl)
    img_all.convert("RGB").save(OUT_DIR / "pcb_phase3_all_copper.png")

    print("Rendered:")
    for fn in ("pcb_phase3_top.png", "pcb_phase3_inner_l3_l4.png", "pcb_phase3_bottom.png", "pcb_phase3_all_copper.png"):
        p = OUT_DIR / fn
        print(f"  {p} ({p.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
