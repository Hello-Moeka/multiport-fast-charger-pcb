r"""Generate a 4-panel high-DPI engineering blueprint for Scheme 3B (v2.0.1 Final)
(Embedded 80x80x7 mm cross-cut pin-fin aluminum heatsink + 4.0->3.5 mm fiberglass-backed thermal pad
+ modified PETG/ABS bottom tray + optional KSD9700 55C NO thermal switch).

Outputs:
  - e:\OpenCode\多口快充模块pcb设计\v2\renders\scheme3b_implementation_diagram.png
"""
import json
import math
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PINS_PATH = Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")
OUT_PNG = Path(r"e:\OpenCode\多口快充模块pcb设计\v2\renders\scheme3b_implementation_diagram.png")

W, H = 3200, 2000

# Palette (clean engineering light theme)
BG = (248, 250, 252, 255)
HEADER_BG = (15, 23, 42, 255)
CARD_BG = (255, 255, 255, 255)
CARD_BORDER = (203, 213, 225, 255)
CARD_HDR_BG = (241, 245, 249, 255)

TEXT_DARK = (15, 23, 42, 255)
TEXT_MUTED = (71, 85, 105, 255)
TEXT_LIGHT = (248, 250, 252, 255)

PCB_FILL = (220, 252, 231, 255)
PCB_EDGE = (21, 128, 61, 255)
PCB_SOLID = (22, 163, 74, 255)

HS_BLUE_FILL = (59, 130, 246, 36)
HS_BLUE_EDGE = (29, 78, 216, 255)
HS_DARK = (51, 65, 85, 255)
HS_FIN = (30, 41, 59, 255)

PAD_TEAL_FILL = (13, 148, 136, 70)
PAD_TEAL_SOLID = (13, 148, 136, 235)
PAD_TEAL_EDGE = (15, 118, 110, 255)

KAPTON_FILL = (245, 158, 11, 95)
KAPTON_SOLID = (245, 158, 11, 220)
KAPTON_EDGE = (180, 83, 9, 255)

RED = (220, 38, 38, 255)
RED_SOFT = (254, 226, 226, 255)
ORANGE = (234, 88, 12, 255)
PURPLE = (124, 58, 237, 255)
GREEN = (22, 163, 74, 255)
GREEN_SOFT = (220, 252, 231, 255)
SLATE = (100, 116, 139, 255)
PETG_FILL = (203, 213, 225, 255)
PETG_EDGE = (71, 85, 105, 255)
CANOPY_FILL = (226, 232, 240, 255)
COPPER = (217, 119, 6, 255)
SOLDER = (148, 163, 184, 255)


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\msyh.ttc"]
        if bold
        else [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\msyhbd.ttc"]
    )
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


F_TITLE = load_font(36, bold=True)
F_SUB = load_font(21, bold=False)
F_CARD_HDR = load_font(25, bold=True)
F_H2 = load_font(21, bold=True)
F_BODY = load_font(18, bold=False)
F_BODY_B = load_font(18, bold=True)
F_SM = load_font(16, bold=False)
F_SM_B = load_font(16, bold=True)
F_XS = load_font(14, bold=False)


def draw_text(draw: ImageDraw.ImageDraw, xy, text: str, font, fill=TEXT_DARK, anchor="la"):
    draw.text(xy, text, font=font, fill=fill, anchor=anchor)


def draw_dashed_rect(draw: ImageDraw.ImageDraw, box, outline, width=2, dash=10, gap=6):
    x0, y0, x1, y1 = box
    draw_dashed_line(draw, (x0, y0), (x1, y0), outline, width, dash, gap)
    draw_dashed_line(draw, (x1, y0), (x1, y1), outline, width, dash, gap)
    draw_dashed_line(draw, (x1, y1), (x0, y1), outline, width, dash, gap)
    draw_dashed_line(draw, (x0, y1), (x0, y0), outline, width, dash, gap)


def draw_dashed_line(draw: ImageDraw.ImageDraw, p0, p1, fill, width=2, dash=10, gap=6):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return
    ux, uy = dx / dist, dy / dist
    pos = 0.0
    while pos < dist:
        end = min(pos + dash, dist)
        draw.line([(x0 + ux * pos, y0 + uy * pos), (x0 + ux * end, y0 + uy * end)], fill=fill, width=width)
        pos += dash + gap


def draw_arrow(draw: ImageDraw.ImageDraw, p0, p1, fill, width=3, head_len=13, head_w=6, double=False):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux

    sx0, sy0 = (x0 + ux * head_len, y0 + uy * head_len) if double else (x0, y0)
    sx1, sy1 = (x1 - ux * head_len, y1 - uy * head_len)
    draw.line([(sx0, sy0), (sx1, sy1)], fill=fill, width=width)

    tip1 = (x1, y1)
    b1a = (x1 - ux * head_len + px * head_w, y1 - uy * head_len + py * head_w)
    b1b = (x1 - ux * head_len - px * head_w, y1 - uy * head_len - py * head_w)
    draw.polygon([tip1, b1a, b1b], fill=fill)

    if double:
        tip0 = (x0, y0)
        b0a = (x0 + ux * head_len + px * head_w, y0 + uy * head_len + py * head_w)
        b0b = (x0 + ux * head_len - px * head_w, y0 + uy * head_len - py * head_w)
        draw.polygon([tip0, b0a, b0b], fill=fill)


def draw_dim_h(draw, x0, x1, y, text, color=TEXT_DARK, ext_y_from=None, text_offset=-18):
    if ext_y_from is not None:
        draw.line([(x0, ext_y_from), (x0, y - 6 if y < ext_y_from else y + 6)], fill=SLATE, width=1)
        draw.line([(x1, ext_y_from), (x1, y - 6 if y < ext_y_from else y + 6)], fill=SLATE, width=1)
    draw_arrow(draw, (x0, y), (x1, y), color, width=2, head_len=10, head_w=4, double=True)
    mx = (x0 + x1) / 2
    draw_text(draw, (mx, y + text_offset), text, F_SM_B, fill=color, anchor="mm")


def draw_dim_v(draw, x, y0, y1, text, color=TEXT_DARK, ext_x_from=None, text_dx=12, anchor="lm"):
    if ext_x_from is not None:
        sgn = -6 if x < ext_x_from else 6
        draw.line([(ext_x_from, y0), (x + sgn, y0)], fill=SLATE, width=1)
        draw.line([(ext_x_from, y1), (x + sgn, y1)], fill=SLATE, width=1)
    draw_arrow(draw, (x, y0), (x, y1), color, width=2, head_len=10, head_w=4, double=True)
    my = (y0 + y1) / 2
    draw_text(draw, (x + text_dx, my), text, F_SM_B, fill=color, anchor=anchor)


def draw_card(draw: ImageDraw.ImageDraw, box, title: str):
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=2)
    draw.rounded_rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 54], radius=12, fill=CARD_HDR_BG)
    draw.rectangle([x0 + 2, y0 + 40, x1 - 2, y0 + 54], fill=CARD_HDR_BG)
    draw.line([(x0 + 2, y0 + 54), (x1 - 2, y0 + 54)], fill=CARD_BORDER, width=2)
    draw_text(draw, (x0 + 22, y0 + 28), title, F_CARD_HDR, fill=TEXT_DARK, anchor="lm")


def draw_hatched_rect(base_img: Image.Image, box, fill_rgba, edge_rgba, spacing=18, edge_w=3):
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    overlay = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rectangle([x0, y0, x1, y1], fill=fill_rgba)
    # 45-deg clipped hatch inside box
    w = x1 - x0
    h = y1 - y0
    for d in range(-h, w + h, spacing):
        pts = []
        # line y - y0 = (x - x0) - d
        # check intersections with 4 edges of [x0, x1] x [y0, y1]
        for xx in (x0, x1):
            yy = y0 + (xx - x0) - d
            if y0 <= yy <= y1:
                pts.append((xx, yy))
        for yy in (y0, y1):
            xx = x0 + (yy - y0) + d
            if x0 < xx < x1:
                pts.append((xx, yy))
        if len(pts) >= 2:
            pts.sort()
            od.line([pts[0], pts[-1]], fill=(15, 118, 110, 90), width=2)
    od.rectangle([x0, y0, x1, y1], outline=edge_rgba, width=edge_w)
    return Image.alpha_composite(base_img, overlay)


def draw_panel_a(img: Image.Image, pins_data: dict, box):
    """Panel A: PCB2 bottom-view (L6_BOT) planar positioning & keepout clearances."""
    px0, py0, px1, py1 = box
    draw = ImageDraw.Draw(img)

    # Coordinate mapper: PCB X in [0..100] -> right, PCB Y in [0..100] -> up
    # Enclosure spans [-2.8..102.8]. Give room for dimensions on top/bottom/left and legend on right.
    scale = 5.8  # 105.6 mm -> 612.5 px
    ox = px0 + 215  # PCB X=0 (enc X=-2.8 -> ox - 16.2)
    oy = py0 + 810  # PCB Y=0 (so Y=100 is at oy - 580 = py0 + 230)

    def m(xmm, ymm):
        return ox + xmm * scale, oy - ymm * scale

    def rect_xy(x_min, y_min, x_max, y_max):
        ax, ay = m(x_min, y_max)
        bx, by = m(x_max, y_min)
        return [ax, ay, bx, by]

    # Subtle grid every 10 mm on PCB
    enc_box = rect_xy(-2.8, -2.8, 102.8, 102.8)
    draw.rounded_rectangle(enc_box, radius=int(5 * scale), fill=(241, 245, 249, 255), outline=(100, 116, 139, 255), width=3)

    pcb_box = rect_xy(0, 0, 100, 100)
    draw.rounded_rectangle(pcb_box, radius=int(round(2.2 * scale)), fill=PCB_FILL, outline=PCB_EDGE, width=3)

    for g in range(10, 100, 10):
        gx0, gy0 = m(g, 0)
        gx1, gy1 = m(g, 100)
        draw.line([(gx0, gy0), (gx1, gy1)], fill=(187, 247, 208, 255), width=1)
        hx0, hy0 = m(0, g)
        hx1, hy1 = m(100, g)
        draw.line([(hx0, hy0), (hx1, hy1)], fill=(187, 247, 208, 255), width=1)

    # Overlay translucent layers on RGBA
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    # Kapton strips (X=12..18, X=23..33, X=57..72, Y=10..90)
    for kx0, kx1 in [(12.0, 18.0), (23.0, 33.0), (57.0, 72.0)]:
        kb = rect_xy(kx0, 10.0, kx1, 90.0)
        od.rectangle(kb, fill=KAPTON_FILL, outline=KAPTON_EDGE, width=2)

    # 80x80 Aluminum Heatsink: X=12..92, Y=10..90
    hs_box = rect_xy(12.0, 10.0, 92.0, 90.0)
    od.rectangle(hs_box, fill=HS_BLUE_FILL, outline=HS_BLUE_EDGE, width=4)
    img = Image.alpha_composite(img, ov)

    # 72x80 Thermal Pad (hatched): X=18..90, Y=10..90
    pad_box = rect_xy(18.0, 10.0, 90.0, 90.0)
    img = draw_hatched_rect(img, pad_box, PAD_TEAL_FILL, PAD_TEAL_EDGE, spacing=18, edge_w=3)
    draw = ImageDraw.Draw(img)

    # 4x M3 corner standoffs (Ø6.8 mm ring + Ø3.2 mm hole)
    m3_coords = [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]
    for mx, my in m3_coords:
        cx, cy = m(mx, my)
        r_out = 3.4 * scale
        r_in = 1.6 * scale
        draw.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], fill=(226, 232, 240, 255), outline=(71, 85, 105, 255), width=2)
        draw.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=(255, 255, 255, 255), outline=(51, 65, 85, 255), width=2)

    # Top-side F1401 hotspot dashed outline (X=9.2..14.7 approx, body spans fuse pads X=3.7..14.7, Y=58.5..65.5)
    f_box = rect_xy(9.2, 58.5, 14.7, 65.5)
    draw_dashed_rect(draw, f_box, RED, width=2, dash=7, gap=5)

    # Left THT components from pins JSON
    def draw_pin_dots(ref, color, r_mm=1.05):
        comp = pins_data.get(ref, {})
        for p in comp.get("pins", []):
            if p.get("hole") is not None:
                px, py = m(p["x_mm"], p["y_mm"])
                r = r_mm * scale
                draw.ellipse([px - r, py - r, px + r, py + r], fill=color, outline=TEXT_DARK, width=1)

    # J1401 XT60 keepout box + pins
    draw.rectangle(rect_xy(8.2, 42.2, 16.9, 57.8), fill=(254, 226, 226, 170), outline=RED, width=2)
    draw_pin_dots("J1401", RED, 1.35)

    # C1404 & C1405
    draw.rectangle(rect_xy(9.8, 77.2, 12.6, 84.8), fill=(254, 226, 226, 170), outline=RED, width=2)
    draw_pin_dots("C1404", RED, 1.0)
    draw.rectangle(rect_xy(9.8, 30.7, 12.6, 38.3), fill=(254, 226, 226, 170), outline=RED, width=2)
    draw_pin_dots("C1405", RED, 1.0)

    # J701 PH2.0
    draw.rectangle(rect_xy(9.6, 2.8, 14.0, 5.2), fill=(254, 226, 226, 170), outline=RED, width=2)
    draw_pin_dots("J701", RED, 0.9)

    # Right Type-C J101..J401 shell stakes (do not penetrate)
    for jref in ["J101", "J201", "J301", "J401"]:
        comp = pins_data.get(jref, {})
        ys = [p["y_mm"] for p in comp.get("pins", []) if p.get("hole") is not None]
        xs = [p["x_mm"] for p in comp.get("pins", []) if p.get("hole") is not None]
        if xs and ys:
            draw.rectangle(rect_xy(min(xs) - 0.6, min(ys) - 0.6, max(xs) + 0.6, max(ys) + 0.6),
                           fill=(226, 232, 240, 190), outline=SLATE, width=2)
            draw_pin_dots(jref, SLATE, 0.75)

    # Right Type-A J501 & J601
    for jref in ["J501", "J601"]:
        comp = pins_data.get(jref, {})
        ys = [p["y_mm"] for p in comp.get("pins", []) if p.get("hole") is not None]
        xs = [p["x_mm"] for p in comp.get("pins", []) if p.get("hole") is not None]
        if xs and ys:
            draw.rectangle(rect_xy(min(xs) - 1.0, min(ys) - 0.8, max(xs) + 1.0, max(ys) + 0.8),
                           fill=(237, 233, 254, 210), outline=PURPLE, width=2)
            draw_pin_dots(jref, PURPLE, 0.9)

    # Interior 12x Solid Cap THT pin pairs (C101..C601, C106..C606)
    cap_refs = ["C101", "C201", "C301", "C401", "C501", "C601",
                "C106", "C206", "C306", "C406", "C506", "C606"]
    for cref in cap_refs:
        draw_pin_dots(cref, ORANGE, 0.95)

    # Center crosshair of Heatsink (52, 50)
    hcx, hcy = m(52.0, 50.0)
    draw.line([(hcx - 10, hcy), (hcx + 10, hcy)], fill=HS_BLUE_EDGE, width=2)
    draw.line([(hcx, hcy - 10), (hcx, hcy + 10)], fill=HS_BLUE_EDGE, width=2)
    draw_text(draw, (hcx, hcy + 18), "散热片中心 (52.0, 50.0)", F_SM_B, fill=HS_BLUE_EDGE, anchor="mt")

    # Dimension lines around PCB (clean, non-overlapping)
    # Top: X=12..92 (80.0 mm) and X=18..90 (72.0 mm)
    x12, y90 = m(12.0, 90.0)
    x92, _ = m(92.0, 90.0)
    x18, _ = m(18.0, 90.0)
    x90, _ = m(90.0, 90.0)
    draw_dim_h(draw, x12, x92, py0 + 104, "铝散热片宽 80.0 mm (X=12.0..92.0)", color=HS_BLUE_EDGE, ext_y_from=y90, text_offset=-18)
    draw_dim_h(draw, x18, x90, py0 + 144, "导热硅胶垫宽 72.0 mm (X=18.0..90.0)", color=PAD_TEAL_EDGE, ext_y_from=y90, text_offset=-16)

    # Left: Y=10..90 (80.0 mm)
    _, y10 = m(12.0, 10.0)
    draw_dim_v(draw, px0 + 106, y90, y10, "80.0 mm\n(Y=10..90)", color=HS_BLUE_EDGE, ext_x_from=x12, text_dx=-10, anchor="rm")

    # Bottom: PCB 100.0 mm & Enclosure 105.6 mm
    x0_p, y0_p = m(0.0, 0.0)
    x100_p, _ = m(100.0, 0.0)
    draw_dim_h(draw, x0_p, x100_p, py0 + 888, "PCB2 = 100.0 × 100.0 mm（四角 R2.2 倒圆 / 外框 105.6 mm）", color=PCB_EDGE, ext_y_from=y0_p, text_offset=20)

    # Clean Right-Side Callouts & Legend Box inside Panel A (x = px0+940 .. px1-24)
    lx0, ly0, lx1, ly1 = px0 + 940, py0 + 86, px1 - 24, py1 - 24
    draw.rounded_rectangle([lx0, ly0, lx1, ly1], radius=12, fill=(248, 250, 252, 255), outline=CARD_BORDER, width=2)
    draw_text(draw, (lx0 + 20, ly0 + 24), "图例与精准避让说明", F_H2, fill=TEXT_DARK, anchor="lm")
    draw.line([(lx0 + 16, ly0 + 48), (lx1 - 16, ly0 + 48)], fill=CARD_BORDER, width=2)

    legend_items = [
        ("blue_box", "80×80×7 mm 铝散热片", "占 X=12..92, Y=10..90 (Z=-12.1..-5.1)\n2.5mm 基板 + 4.5mm 十字针翅\n配合 1.2mm 实体挡墙安全隔离 XT60"),
        ("teal_box", "72×80×4.0 mm 导热硅胶垫", "占 X=18..90, Y=10..90 (压至 3.5mm)\n完整覆盖 6 路 MOS/电感/IC\n彻底避开左侧/右侧直插焊盘"),
        ("kapton_box", "Kapton 高温绝缘胶带", "贴于 C101..C606 电容脚列\n(X=23..33, 57..72) 及左侧边\n(X=12..18)，防 32V/28V 短路"),
        ("red_dot", "左侧直插/热点避让区", "J1401 XT60 (引脚 -1.4 mm)\nC1404/C1405 (X=11.2)\nJ701 风扇座 (Y=4.0)"),
        ("purple_dot", "右侧 USB 与 M3 避让区", "J501/J601 A 口 (引脚 -0.9 mm)\nJ101..J401 C 口 (壳脚不穿透)\n四角 M3 柱 Ø6.8 mm / R2.2 零干涉"),
    ]
    cy = ly0 + 72
    for kind, title_t, desc_t in legend_items:
        bx, by = lx0 + 20, cy
        if kind == "blue_box":
            draw.rectangle([bx, by, bx + 32, by + 22], fill=(191, 219, 254, 255), outline=HS_BLUE_EDGE, width=3)
        elif kind == "teal_box":
            draw.rectangle([bx, by, bx + 32, by + 22], fill=(153, 246, 228, 255), outline=PAD_TEAL_EDGE, width=2)
        elif kind == "kapton_box":
            draw.rectangle([bx, by, bx + 32, by + 22], fill=(253, 230, 138, 255), outline=KAPTON_EDGE, width=2)
        elif kind == "red_dot":
            draw.ellipse([bx + 6, by + 2, bx + 26, by + 22], fill=RED, outline=TEXT_DARK, width=1)
        elif kind == "purple_dot":
            draw.ellipse([bx + 6, by + 2, bx + 26, by + 22], fill=PURPLE, outline=TEXT_DARK, width=1)

        draw_text(draw, (bx + 44, by + 11), title_t, F_BODY_B, fill=TEXT_DARK, anchor="lm")
        y_line = by + 34
        for line in desc_t.split("\n"):
            draw_text(draw, (bx + 44, y_line), line, F_SM, fill=TEXT_MUTED, anchor="lm")
            y_line += 23
        cy = y_line + 18

    # Callout arrows pointing cleanly to M3_TR, J1401, F1401, J501
    # Keep pointer labels brief and neatly placed inside free margin / outside PCB
    m3_x, m3_y = m(95.5, 95.5)
    draw.line([(m3_x + 10, m3_y - 10), (m3_x + 42, m3_y - 34)], fill=TEXT_DARK, width=2)
    draw_text(draw, (m3_x + 46, m3_y - 36), "M3 柱 Ø6.8", F_XS, fill=TEXT_DARK, anchor="lm")

    j5_x, j5_y = m(94.9, 15.6)
    draw.line([(j5_x + 12, j5_y), (j5_x + 56, j5_y)], fill=PURPLE, width=2)
    draw_text(draw, (j5_x + 60, j5_y), "A2 (-0.9)", F_XS, fill=PURPLE, anchor="lm")

    f_x, f_y = m(9.2, 62.0)
    f_tx = m(-5.0, 62.0)[0]
    draw.line([(f_x - 4, f_y), (f_tx + 4, f_y - 26)], fill=RED, width=2)
    draw_text(draw, (f_tx, f_y - 28), "F1401 热点", F_XS, fill=RED, anchor="rm")

    j14_x, j14_y = m(9.4, 50.0)
    j14_tx = m(-5.0, 50.0)[0]
    draw.line([(j14_x - 6, j14_y), (j14_tx + 4, j14_y)], fill=RED, width=2)
    draw_text(draw, (j14_tx, j14_y), "XT60 (-1.4)", F_XS, fill=RED, anchor="rm")

    return img


def draw_panel_b(img: Image.Image, box):
    """Panel B: X-Z center cross section (Y=50 mm) & natural convection path (80x80x7 mm heatsink)."""
    px0, py0, px1, py1 = box
    draw = ImageDraw.Draw(img)

    # X in [-2.8 .. 102.8] (105.6 mm), Z in [-18.1 .. +29.9] (48.0 mm incl. 4.0mm stick-on feet)
    sx = 9.4    # 105.6 * 9.4 = 992.6 px
    sz = 14.0   # 48.0 * 14.0 = 672.0 px
    ox = px0 + 130   # X=0
    oz = py0 + 575   # Z=0 (Z=+29.9 -> py0+156, Z=-18.1 -> py0+828)

    def xz(xmm, zmm):
        return ox + xmm * sx, oz - zmm * sz

    def rect_xz(x0, z0, x1, z1):
        ax, ay = xz(x0, z1)
        bx, by = xz(x1, z0)
        return [ax, ay, bx, by]

    # Desk surface line Z = -18.1 (shell bottom Z=-14.1 + 4.0mm rubber feet)
    desk_y = xz(0, -18.1)[1]
    draw.rectangle([px0 + 40, desk_y, px1 - 240, desk_y + 18], fill=(226, 232, 240, 255))
    draw.line([(px0 + 40, desk_y), (px1 - 240, desk_y)], fill=(71, 85, 105, 255), width=3)
    draw_text(draw, (px0 + 70, desk_y + 30), "桌面基准面 (Z = -18.1 mm，含 4.0 mm 贴脚)", F_SM_B, fill=TEXT_MUTED, anchor="lm")

    # Top Canopy shell (X=-2.8..85.0, Z=5.4..29.9, wall=2.4, inner ceil=27.5)
    draw.rectangle(rect_xz(-2.8, 5.4, 85.0, 29.9), fill=CANOPY_FILL, outline=PETG_EDGE, width=2)
    draw.rectangle(rect_xz(-0.4, 5.4, 82.6, 27.5), fill=(248, 250, 252, 255), outline=PETG_EDGE, width=2)
    # Fan cutout opening at top roof X=24..80
    draw.rectangle(rect_xz(24.0, 27.5, 80.0, 29.9), fill=(255, 255, 255, 255), outline=SLATE, width=1)
    draw_text(draw, xz(52.0, 28.7), "六角蜂窝通风孔 (Ø56mm)", F_XS, fill=TEXT_MUTED, anchor="mm")

    # Internal 6010 fan outline inside top canopy (Z=17.5..27.5)
    draw_dashed_rect(draw, rect_xz(22.0, 17.5, 82.0, 27.5), SLATE, width=2, dash=8, gap=5)
    draw_text(draw, xz(52.0, 22.5), "顶置 12V 6010 风扇 (Z=17.5..27.5，半载停转 / 满载温控强冷)", F_SM_B, fill=TEXT_MUTED, anchor="mm")

    # USB Bezel (X=85.0..102.8, Z=5.4..9.9)
    draw.rectangle(rect_xz(85.0, 5.4, 102.8, 9.9), fill=(219, 234, 254, 255), outline=(59, 130, 246, 255), width=2)
    draw_text(draw, xz(93.9, 12.2), "阶梯USB面板", F_XS, fill=HS_BLUE_EDGE, anchor="mb")

    # Top-side component silhouettes
    # C1404/C1405 tall caps (25.0mm, dashed)
    draw_dashed_rect(draw, rect_xz(5.0, 0.0, 17.4, 25.0), SLATE, width=2, dash=6, gap=5)
    draw_text(draw, xz(11.2, 19.5), "C1404\n25mm", F_XS, fill=TEXT_MUTED, anchor="mm")
    # XT60 J1401
    draw.rectangle(rect_xz(0.0, 0.0, 17.15, 8.4), fill=(254, 202, 202, 255), outline=RED, width=2)
    draw_text(draw, xz(8.6, 4.2), "XT60", F_SM_B, fill=RED, anchor="mm")
    # XT60 pins down to -3.0 (-1.4mm below PCB)
    draw.rectangle(rect_xz(9.0, -3.0, 10.2, -1.6), fill=SOLDER, outline=RED, width=1)
    draw.rectangle(rect_xz(14.8, -3.0, 16.0, -1.6), fill=SOLDER, outline=RED, width=1)

    # Interior C101 / L101 / C106
    draw.rectangle(rect_xz(22.4, 0.0, 32.4, 12.5), fill=(254, 243, 199, 255), outline=ORANGE, width=2)
    draw_text(draw, xz(27.4, 6.2), "固态电容", F_XS, fill=ORANGE, anchor="mm")
    draw.rectangle(rect_xz(44.2, 0.0, 56.2, 10.0), fill=(224, 231, 255, 255), outline=HS_BLUE_EDGE, width=2)
    draw_text(draw, xz(50.2, 5.0), "电感 L101", F_XS, fill=HS_BLUE_EDGE, anchor="mm")
    draw.rectangle(rect_xz(58.6, 0.0, 68.6, 12.5), fill=(254, 243, 199, 255), outline=ORANGE, width=2)
    draw_text(draw, xz(63.6, 6.2), "输出电容", F_XS, fill=ORANGE, anchor="mm")

    # USB connector on right
    draw.rectangle(rect_xz(90.5, 0.0, 98.5, 10.0), fill=(226, 232, 240, 255), outline=TEXT_DARK, width=2)
    draw_text(draw, xz(94.5, 5.0), "USB", F_XS, fill=TEXT_DARK, anchor="mm")

    # PCB2 (X=0..100, Z=-1.6..0.0)
    draw.rectangle(rect_xz(0.0, -1.6, 100.0, 0.0), fill=PCB_SOLID, outline=PCB_EDGE, width=2)
    draw.line([xz(0, -1.6), xz(100, -1.6)], fill=COPPER, width=3)

    # Thermal Pad (X=18..90, Z=-5.1..-1.6, 4.0mm compressed to 3.5mm)
    draw.rectangle(rect_xz(18.0, -5.1, 90.0, -1.6), fill=PAD_TEAL_SOLID, outline=PAD_TEAL_EDGE, width=2)
    draw_text(draw, xz(54.0, -3.35), "4.0 → 3.5 mm 玻纤导热硅胶垫 (Z=-5.1..-1.6)", F_SM_B, fill=TEXT_LIGHT, anchor="mm")

    # PETG/ABS Bottom Tray (Z=-14.1..5.4):
    # Left & Right outer walls (X=-2.8..-0.4 and X=100.4..102.8, Z=-14.1..5.4)
    draw.rectangle(rect_xz(-2.8, -14.1, -0.4, 5.4), fill=PETG_FILL, outline=PETG_EDGE, width=2)
    draw.rectangle(rect_xz(100.4, -14.1, 102.8, 5.4), fill=PETG_FILL, outline=PETG_EDGE, width=2)
    # Stick-on 4.0mm silicone feet (Z=-18.1..-14.1)
    draw.rectangle(rect_xz(12.0, -18.1, 22.0, -14.1), fill=(100, 116, 139, 255), outline=TEXT_DARK, width=2)
    draw.rectangle(rect_xz(78.0, -18.1, 88.0, -14.1), fill=(100, 116, 139, 255), outline=TEXT_DARK, width=2)
    # 3.5 mm M3 Standoffs (X=0..8, X=92..100, Z=-5.1..-1.6)
    draw.rectangle(rect_xz(-0.4, -5.1, 8.0, -1.6), fill=(148, 163, 184, 255), outline=PETG_EDGE, width=2)
    draw.rectangle(rect_xz(92.0, -5.1, 100.4, -1.6), fill=(148, 163, 184, 255), outline=PETG_EDGE, width=2)
    # XT60 1.2mm PETG shield under J1401 (X=-0.4..18.0, Z=-4.7..-3.5)
    draw.rectangle(rect_xz(-0.4, -4.7, 18.0, -3.5), fill=PETG_FILL, outline=PETG_EDGE, width=2)
    # Bottom floor & 2.5mm retention lip cradling 80x80x7mm heatsink (Z=-14.1..-12.1, window 75x75mm)
    draw.rectangle(rect_xz(-0.4, -14.1, 14.5, -12.1), fill=PETG_FILL, outline=PETG_EDGE, width=2)
    draw.rectangle(rect_xz(89.5, -14.1, 100.4, -12.1), fill=PETG_FILL, outline=PETG_EDGE, width=2)
    # Side cradle walls holding heatsink pocket (X=-0.4..11.7 and 92.3..100.4, Z=-12.1..-5.1)
    draw.rectangle(rect_xz(-0.4, -12.1, 11.7, -5.1), fill=PETG_FILL, outline=PETG_EDGE, width=2)
    draw.rectangle(rect_xz(92.3, -12.1, 100.4, -5.1), fill=PETG_FILL, outline=PETG_EDGE, width=2)

    # 80x80x7 mm Black Anodized Aluminum Heatsink: X=12..92, Z=-12.1..-5.1
    # Baseplate: 2.5mm (Z=-7.6..-5.1)
    draw.rectangle(rect_xz(12.0, -7.6, 92.0, -5.1), fill=HS_DARK, outline=(15, 23, 42, 255), width=2)
    draw_text(draw, xz(52.0, -6.35), "80 × 80 × 7 mm 铝散热片 (2.5mm 基板 + 4.5mm 针翅)", F_SM_B, fill=TEXT_LIGHT, anchor="mm")
    # 15 downward pin-fins: 4.5mm (Z=-12.1..-7.6)
    n_fins = 15
    fin_w = 1.6
    for i in range(n_fins):
        fx = 13.5 + i * (75.4 / (n_fins - 1))
        draw.rectangle(rect_xz(fx, -12.1, fx + fin_w, -7.6), fill=HS_FIN, outline=(15, 23, 42, 255), width=1)

    # Airflow arrows under fins and out side vents
    draw_arrow(draw, xz(24.0, -16.1), xz(42.0, -16.1), (37, 99, 235, 255), width=4, head_len=12, head_w=6)
    draw_arrow(draw, xz(76.0, -16.1), xz(62.0, -16.1), (37, 99, 235, 255), width=4, head_len=12, head_w=6)
    draw_text(draw, xz(52.0, -16.1), "4.0mm 悬空进风", F_XS, fill=(29, 78, 216, 255), anchor="mm")

    # Warm air exchanging horizontally/outward along 4-way side convection ducts (Z=-10.5..-6.8)
    draw_arrow(draw, xz(44.0, -9.8), xz(16.0, -9.8), (234, 88, 12, 255), width=3, head_len=10, head_w=5)
    draw_arrow(draw, xz(60.0, -9.8), xz(88.0, -9.8), (234, 88, 12, 255), width=3, head_len=10, head_w=5)
    # Upper natural convection / fan exhaust out roof
    draw_arrow(draw, xz(42.0, 25.5), xz(42.0, 32.5), RED, width=3, head_len=10, head_w=5)
    draw_arrow(draw, xz(62.0, 25.5), xz(62.0, 32.5), RED, width=3, head_len=10, head_w=5)

    # Right-side Vertical Z-axis Dimension Stack
    dx_base = xz(102.8, 0)[0]
    dim_x1 = dx_base + 55
    dim_x2 = dx_base + 195

    draw_dim_v(draw, dim_x1, xz(0, 29.9)[1], xz(0, 0)[1], "上盖高\n29.9mm", color=SLATE, ext_x_from=dx_base, text_dx=10, anchor="lm")
    draw_dim_v(draw, dim_x1, xz(0, -1.6)[1], xz(0, -5.1)[1], "导热垫 3.5", color=PAD_TEAL_EDGE, ext_x_from=dx_base, text_dx=10, anchor="lm")
    draw_dim_v(draw, dim_x1, xz(0, -5.1)[1], xz(0, -12.1)[1], "铝散热片\n7.0mm", color=HS_BLUE_EDGE, ext_x_from=dx_base, text_dx=10, anchor="lm")
    draw_dim_v(draw, dim_x1, xz(0, -12.1)[1], xz(0, -14.1)[1], "底唇 2.0", color=PETG_EDGE, ext_x_from=dx_base, text_dx=10, anchor="lm")

    draw_dim_v(draw, dim_x2, xz(0, 29.9)[1], xz(0, -14.1)[1], "整机壳高\n44.0 mm\n(加 4mm 贴脚\n48.0 mm)", color=TEXT_DARK, ext_x_from=dx_base, text_dx=12, anchor="lm")

    draw_text(draw, (px0 + 46, py0 + 86), "PETG/ABS 改造底壳（开槽 80.6×80.6×7.0 mm + 2.5 mm 托唇 / 75×75 镂空）", F_BODY_B, fill=TEXT_DARK, anchor="lm")

    return img


def draw_panel_c(img: Image.Image, box):
    """Panel C: Zoomed detail - 3-layer anti-puncture insulation & toolless sandwich step."""
    px0, py0, px1, py1 = box
    draw = ImageDraw.Draw(img)

    # Two distinct clearly-labeled sub-zones inside Panel C
    # Left zone: J1401 pin air gap + PETG step lip (x0..mid)
    # Right zone: C101 trimmed pin + 3-layer insulation stack (mid..x1)
    mid_x = (px0 + px1) // 2 - 20
    draw_dashed_line(draw, (mid_x, py0 + 82), (mid_x, py1 - 95), CARD_BORDER, width=2, dash=8, gap=6)

    # ---- LEFT SUB-ZONE: XT60 错层避让 + 免打孔托台 ----
    lx = px0 + 28
    draw_text(draw, (lx + 12, py0 + 86), "左区：J1401 引脚 Z 向错开 + 底壳托台夹紧（铝片免打孔）", F_H2, fill=TEXT_DARK, anchor="lm")

    # PCB section on left
    y_pcb_top = py0 + 170
    y_pcb_bot = y_pcb_top + 42
    draw.rectangle([lx + 24, y_pcb_top, mid_x - 30, y_pcb_bot], fill=PCB_SOLID, outline=PCB_EDGE, width=2)
    draw_text(draw, (lx + 165, (y_pcb_top + y_pcb_bot) / 2), "PCB2 (1.6 mm)", F_SM_B, fill=TEXT_LIGHT, anchor="mm")

    # J1401 pin protruding -1.4mm (46 px below PCB)
    pin_x0, pin_x1 = lx + 125, lx + 165
    y_pin_bot = y_pcb_bot + 46
    draw.polygon([(pin_x0, y_pcb_bot), (pin_x1, y_pcb_bot), (pin_x1 - 6, y_pin_bot), (pin_x0 + 6, y_pin_bot)],
                 fill=SOLDER, outline=RED, width=2)
    # Place XT60 label cleanly above-right or to the right of pin without colliding with M3
    draw.line([(pin_x1 - 2, y_pcb_bot + 20), (pin_x1 + 36, y_pcb_bot + 20)], fill=RED, width=2)
    draw_text(draw, (pin_x1 + 42, y_pcb_bot + 20), "XT60 引脚 (-1.4 mm)", F_SM_B, fill=RED, anchor="lm")

    # PETG left wall + M3 standoff + 2.0 mm step lip
    y_hs_top = y_pcb_bot + 110   # -4.1 mm plane (air gap = 110 - 46 = 64 px -> >=1.1 mm)
    y_hs_base = y_hs_top + 92    # -7.6 mm plane
    y_step_bot = y_hs_base + 52

    # Standoff 3.5mm + 1.2mm XT60 shield
    draw.rectangle([lx + 24, y_pcb_bot, lx + 92, y_hs_top], fill=(148, 163, 184, 255), outline=PETG_EDGE, width=2)
    draw_text(draw, (lx + 58, (y_pcb_bot + y_hs_top) / 2), "M3 柱\n3.5mm", F_XS, fill=TEXT_DARK, anchor="mm")
    draw.rectangle([lx + 92, y_hs_top - 38, lx + 225, y_hs_top - 10], fill=PETG_FILL, outline=PETG_EDGE, width=2)
    draw_text(draw, (lx + 158, y_hs_top - 24), "1.2mm 实体绝缘挡墙", F_XS, fill=TEXT_DARK, anchor="mm")

    # PETG Step cradle
    step_pts = [
        (lx + 24, y_hs_top),
        (lx + 195, y_hs_top),
        (lx + 195, y_hs_base),
        (lx + 280, y_hs_base),
        (lx + 280, y_step_bot),
        (lx + 24, y_step_bot),
    ]
    draw.polygon(step_pts, fill=PETG_FILL, outline=PETG_EDGE, width=2)
    draw_text(draw, (lx + 148, y_hs_base + 26), "PETG 2.0 mm 内侧托台", F_SM_B, fill=TEXT_DARK, anchor="mm")

    # Kapton strip on heatsink left edge
    draw.rectangle([lx + 205, y_hs_top - 10, lx + 355, y_hs_top], fill=KAPTON_SOLID, outline=KAPTON_EDGE, width=2)
    # Aluminum heatsink left portion
    draw.rectangle([lx + 205, y_hs_top, mid_x - 30, y_hs_base], fill=HS_DARK, outline=(15, 23, 42, 255), width=2)
    draw_text(draw, ((lx + 205 + mid_x - 30) / 2, (y_hs_top + y_hs_base) / 2), "铝散热片基板 (80×80)", F_SM_B, fill=TEXT_LIGHT, anchor="mm")
    # Fins below
    for fx in range(lx + 295, mid_x - 56, 44):
        draw.rectangle([fx, y_hs_base, fx + 20, y_step_bot + 64], fill=HS_FIN, outline=(15, 23, 42, 255), width=1)

    # Air gap double arrow between XT60 pin bottom and shield/heatsink
    draw_dim_v(draw, pin_x1 + 32, y_pin_bot, y_hs_top - 38, "L6铜皮内缩 + 1.2mm挡墙\n+ Kapton 多重绝缘", color=HS_BLUE_EDGE, text_dx=12, anchor="lm")

    # Sandwich note
    draw.rounded_rectangle([lx + 305, y_step_bot + 8, mid_x - 30, y_step_bot + 80], radius=8, fill=(239, 246, 255, 255), outline=HS_BLUE_EDGE, width=2)
    draw_text(draw, ((lx + 305 + mid_x - 30) / 2, y_step_bot + 44), "锁紧四角 M3 后上下夹紧\n铝片无需打孔攻丝", F_SM_B, fill=HS_BLUE_EDGE, anchor="mm")

    # ---- RIGHT SUB-ZONE: C101..C606 3 重防刺穿绝缘 ----
    rx = mid_x + 36
    slab_x1 = px1 - 360
    draw_text(draw, (rx, py0 + 86), "右区：C101..C606 电容引脚（32V/28V）3 重防刺穿绝缘", F_H2, fill=TEXT_DARK, anchor="lm")

    # Capacitor body above PCB
    cap_x0, cap_x1 = rx + 85, rx + 225
    draw.rounded_rectangle([cap_x0, py0 + 118, cap_x1, y_pcb_top], radius=10, fill=(219, 234, 254, 255), outline=HS_BLUE_EDGE, width=2)
    draw_text(draw, ((cap_x0 + cap_x1) / 2, py0 + 144), "固态电容 C101", F_SM_B, fill=HS_BLUE_EDGE, anchor="mm")

    # PCB2 slab
    draw.rectangle([rx + 25, y_pcb_top, slab_x1, y_pcb_bot], fill=PCB_SOLID, outline=PCB_EDGE, width=2)
    draw_text(draw, ((rx + 25 + slab_x1) / 2, (y_pcb_top + y_pcb_bot) / 2), "PCB2 L6_BOT (GND + 阻焊)", F_SM_B, fill=TEXT_LIGHT, anchor="mm")

    # Trimmed flush pin + rounded fillet <= 1.0 mm
    pxa, pxb = rx + 120, rx + 190
    y_fillet_bot = y_pcb_bot + 30
    draw.pieslice([pxa, y_pcb_bot - 30, pxb, y_fillet_bot], 0, 180, fill=SOLDER, outline=TEXT_DARK, width=2)

    # Layer 1: Kapton tape (0.08 mm)
    y_kap_bot = y_fillet_bot + 26
    draw.rectangle([rx + 25, y_fillet_bot, slab_x1, y_kap_bot], fill=KAPTON_SOLID, outline=KAPTON_EDGE, width=2)

    # Layer 2: 3.0mm Fiberglass-backed silicone thermal pad (compressed to 2.5mm)
    y_pad_bot = y_kap_bot + 100
    draw.rectangle([rx + 25, y_kap_bot, slab_x1, y_pad_bot], fill=PAD_TEAL_SOLID, outline=PAD_TEAL_EDGE, width=2)
    # Fiberglass mesh lines inside pad
    for my in (y_kap_bot + 33, y_kap_bot + 67):
        draw_dashed_line(draw, (rx + 30, my), (slab_x1 - 6, my), (204, 251, 241, 255), width=2, dash=12, gap=6)

    # Layer 3: Aluminum heatsink top
    y_al_bot = y_pad_bot + 72
    draw.rectangle([rx + 25, y_pad_bot, slab_x1, y_al_bot], fill=HS_DARK, outline=(15, 23, 42, 255), width=2)
    draw_text(draw, ((rx + 25 + slab_x1) / 2, (y_pad_bot + y_al_bot) / 2), "铝散热片顶面（接地，必须绝缘隔离）", F_SM_B, fill=TEXT_LIGHT, anchor="mm")

    # Clean Right-hand Callouts with spacious bent leader lines (no overlap!)
    cx_lbl = slab_x1 + 42
    callouts = [
        ((y_pcb_bot + y_fillet_bot) / 2, py0 + 210, "① 齐根剪脚 ≤ 1.0 mm\n    焊点圆润无尖刺", RED),
        ((y_fillet_bot + y_kap_bot) / 2, py0 + 292, "② 0.08 mm Kapton 胶带\n    耐高温聚酰亚胺绝缘", KAPTON_EDGE),
        ((y_kap_bot + y_pad_bot) / 2, py0 + 378, "③ 4.0 mm 玻纤防刺穿垫\n    6 W/(m·K) 压至 3.5 mm", PAD_TEAL_EDGE),
    ]
    for src_y, dst_y, txt, col in callouts:
        bend_x = slab_x1 + 18
        draw.line([(slab_x1, src_y), (bend_x, src_y), (bend_x, dst_y), (cx_lbl - 8, dst_y)], fill=col, width=2)
        draw_arrow(draw, (cx_lbl - 16, dst_y), (cx_lbl - 4, dst_y), col, width=2, head_len=8, head_w=4)
        draw_text(draw, (cx_lbl, dst_y), txt, F_SM_B, fill=col, anchor="lm")

    # Bottom material callout banner across Panel C
    draw.rounded_rectangle([px0 + 36, py1 - 74, px1 - 36, py1 - 20], radius=10, fill=(254, 243, 199, 255), outline=KAPTON_EDGE, width=2)
    draw_text(
        draw,
        ((px0 + px1) / 2, py1 - 47),
        "FDM 耗材要求：夏季半载铝片可达 ~54 °C，底壳请使用 PETG（耐温 ~75–80 °C）或 ABS/ASA（~95 °C），切勿使用普通 PLA！",
        F_BODY_B,
        fill=(146, 64, 14, 255),
        anchor="mm",
    )
    return img


def draw_panel_d(img: Image.Image, box):
    """Panel D: KSD9700 thermal switch wiring + half-load 356W fanless temp comparison."""
    px0, py0, px1, py1 = box
    draw = ImageDraw.Draw(img)

    # ---- UPPER HALF: Wiring Diagram ----
    draw_text(draw, (px0 + 36, py0 + 86), "可选进阶：零改板 “半载 0 dB + 满载自动启停” 温控接线", F_H2, fill=TEXT_DARK, anchor="lm")

    wy0 = py0 + 126
    # J701 Box
    j_box = [px0 + 48, wy0 + 10, px0 + 325, wy0 + 130]
    draw.rounded_rectangle(j_box, radius=10, fill=GREEN_SOFT, outline=PCB_EDGE, width=2)
    draw_text(draw, (j_box[0] + 108, wy0 + 46), "PCB2 J701", F_BODY_B, fill=PCB_EDGE, anchor="mm")
    draw_text(draw, (j_box[0] + 108, wy0 + 82), "(PH2.0-2P)", F_SM, fill=TEXT_DARK, anchor="mm")
    draw_text(draw, (j_box[2] - 14, wy0 + 40), "+12V", F_XS, fill=RED, anchor="rm")
    draw_text(draw, (j_box[2] - 14, wy0 + 105), "GND", F_XS, fill=TEXT_DARK, anchor="rm")

    # KSD9700 Switch Box
    sw_box = [px0 + 465, wy0 + 2, px0 + 865, wy0 + 88]
    draw.rounded_rectangle(sw_box, radius=10, fill=(254, 243, 199, 255), outline=KAPTON_EDGE, width=2)
    draw_text(draw, ((sw_box[0] + sw_box[2]) / 2, wy0 + 32), "KSD9700 55°C 常开(NO) 开关", F_BODY_B, fill=(146, 64, 14, 255), anchor="mm")
    draw_text(draw, ((sw_box[0] + sw_box[2]) / 2, wy0 + 62), "金属/塑封面紧贴铝散热片基板边缘", F_SM, fill=TEXT_MUTED, anchor="mm")

    # Fan Box
    fan_box = [px0 + 1020, wy0 + 10, px0 + 1390, wy0 + 130]
    draw.rounded_rectangle(fan_box, radius=10, fill=(239, 246, 255, 255), outline=HS_BLUE_EDGE, width=2)
    draw_text(draw, ((fan_box[0] + fan_box[2]) / 2, wy0 + 50), "顶置 12V 6010 风扇", F_BODY_B, fill=HS_BLUE_EDGE, anchor="mm")
    draw_text(draw, ((fan_box[0] + fan_box[2]) / 2, wy0 + 85), "12V 直流（含自复位温控保护）", F_SM, fill=TEXT_MUTED, anchor="mm")

    # Red +12V wire via KSD9700
    draw.line([(j_box[2], wy0 + 40), (sw_box[0], wy0 + 40)], fill=RED, width=4)
    draw.line([(sw_box[2], wy0 + 40), (fan_box[0], wy0 + 40)], fill=RED, width=4)
    draw_text(draw, ((j_box[2] + sw_box[0]) / 2, wy0 + 24), "红线 +12V", F_XS, fill=RED, anchor="mm")
    draw_text(draw, ((sw_box[2] + fan_box[0]) / 2, wy0 + 24), "受控 +12V", F_XS, fill=RED, anchor="mm")

    # Black GND wire direct
    draw.line([(j_box[2], wy0 + 108), (fan_box[0], wy0 + 108)], fill=(30, 41, 59, 255), width=4)
    draw_text(draw, ((j_box[2] + fan_box[0]) / 2, wy0 + 125), "黑线 GND 直连", F_XS, fill=TEXT_DARK, anchor="mm")

    # Mode status pills
    pill_y0, pill_y1 = wy0 + 158, wy0 + 216
    draw.rounded_rectangle([px0 + 48, pill_y0, px0 + 730, pill_y1], radius=10, fill=GREEN_SOFT, outline=GREEN, width=2)
    draw_text(draw, (px0 + 389, (pill_y0 + pill_y1) / 2), "铝片 < 55 °C（半载 ≤360W）：触点断开 → 0 dB 纯静音", F_SM_B, fill=PCB_EDGE, anchor="mm")

    draw.rounded_rectangle([px0 + 760, pill_y0, px1 - 48, pill_y1], radius=10, fill=(254, 226, 226, 255), outline=RED, width=2)
    draw_text(draw, ((px0 + 760 + px1 - 48) / 2, (pill_y0 + pill_y1) / 2), "铝片 ≥ 55 °C（满载 500–765W）：自动闭合 → 风扇强冷介入", F_SM_B, fill=RED, anchor="mm")

    # Divider
    div_y = wy0 + 242
    draw.line([(px0 + 36, div_y), (px1 - 36, div_y)], fill=CARD_BORDER, width=2)

    # ---- LOWER HALF: Verified 356W Half-Load Fanless Thermal Comparison ----
    draw_text(draw, (px0 + 36, div_y + 34), "半载（356 W）无风扇实模 PCB 峰值温度对比", F_H2, fill=TEXT_DARK, anchor="lm")

    bars = [
        ("原封闭塑料底壳（25 °C 室温，无风扇）", 100.6, "100.6 °C（热风险偏高）", RED),
        ("方案 3B（35 °C 夏季室温，0 dB 无风扇）", 68.5, "68.5 °C（铝片 53.7 °C）", PAD_TEAL_EDGE),
        ("方案 3B（25 °C 标准室温，0 dB 无风扇）", 58.7, "58.7 °C（铝片 43.9 °C）", GREEN),
    ]

    bar_x0 = px0 + 450
    bar_max_w = 720  # represents 120 °C -> 6 px / °C
    t_max = 120.0
    by = div_y + 98

    # 85°C safety margin reference line
    x85 = bar_x0 + (85.0 / t_max) * bar_max_w
    draw_dashed_line(draw, (x85, by - 12), (x85, by + 230), ORANGE, width=2, dash=8, gap=6)
    draw_text(draw, (x85, by - 18), "85 °C 器件安全裕量线", F_SM_B, fill=ORANGE, anchor="mb")

    for label, val, val_str, col in bars:
        draw_text(draw, (bar_x0 - 16, by + 22), label, F_SM_B, fill=TEXT_DARK, anchor="rm")
        # Track background
        draw.rounded_rectangle([bar_x0, by, bar_x0 + bar_max_w, by + 44], radius=8, fill=(241, 245, 249, 255))
        bw = (val / t_max) * bar_max_w
        draw.rounded_rectangle([bar_x0, by, bar_x0 + bw, by + 44], radius=8, fill=col)
        draw_text(draw, (bar_x0 + bw + 14, by + 22), val_str, F_BODY_B, fill=col, anchor="lm")
        by += 74

    # Footer note inside Panel D
    draw_text(
        draw,
        (px0 + 36, py1 - 36),
        "物料总成本约 ¥15–25：80×80×7 mm 黑化十字针铝片 (¥8-12) + 4.0mm 玻纤导热垫 (¥6-12) + Kapton 胶带 (¥2) + KSD9700 55°C NO (¥1-2)",
        F_SM_B,
        fill=TEXT_MUTED,
        anchor="lm",
    )
    return img


def main():
    pins_data = json.loads(PINS_PATH.read_text(encoding="utf-8"))

    img = Image.new("RGBA", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Top Title Banner
    draw.rectangle([0, 0, W, 108], fill=HEADER_BG)
    draw_text(
        draw,
        (48, 40),
        "六口快充模块 v2.0.1 · 方案 3B（底嵌 80×80×7 mm 铝散热片 + 4.0→3.5 mm 导热垫）工程实现示意图",
        F_TITLE,
        fill=TEXT_LIGHT,
        anchor="lm",
    )
    draw_text(
        draw,
        (48, 82),
        "PCB2 四角 R2.2 mm 倒圆零干涉 · 整机壳高 44.0 mm（加 4mm 贴脚 48.0 mm） · 适配 12V 6010 顶置风扇 + 7mm 底嵌铝片",
        F_SUB,
        fill=(148, 163, 184, 255),
        anchor="lm",
    )

    # Panel cards
    box_a = (40, 128, 1580, 1120)
    box_b = (1620, 128, 3160, 1120)
    box_c = (40, 1150, 1580, 1960)
    box_d = (1620, 1150, 3160, 1960)

    draw_card(draw, box_a, "① PCB2 底面（L6_BOT）平面定位与器件避让俯视图（1:1 实测坐标）")
    draw_card(draw, box_b, "② 整机 X-Z 中心剖面图（Y = 50 mm）与自然对流散热路径")
    draw_card(draw, box_c, "③ 局部放大详图：3 重防刺穿绝缘 & 无打孔三明治夹紧台阶")
    draw_card(draw, box_d, "④ “半载 0 dB + 满载自动启停” 温控接线与仿真温度对比")

    img = draw_panel_a(img, pins_data, box_a)
    img = draw_panel_b(img, box_b)
    img = draw_panel_c(img, box_c)
    img = draw_panel_d(img, box_d)

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(OUT_PNG, format="PNG", dpi=(200, 200))
    print(f"Saved: {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
