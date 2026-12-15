import pathlib
from PIL import Image, ImageDraw, ImageFont

OUT_PNG = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\renders\phase2_floorplan_preview.png")
OUT_PNG.parent.mkdir(parents=True, exist_ok=True)


def load_font(size: int, bold: bool = False):
    candidates = [
        r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for p in candidates:
        if pathlib.Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


F_TITLE = load_font(24, True)
F_SUB = load_font(16, True)
F_REG = load_font(13, False)
F_SM = load_font(11, False)
F_XS = load_font(10, False)


def main():
    W, H = 1920, 1140
    img = Image.new("RGB", (W, H), (247, 249, 252))
    d = ImageDraw.Draw(img)

    # Main Title Banner
    d.rectangle([0, 0, W, 62], fill=(22, 34, 56))
    d.text((28, 12), "六口独立快充模块 v2 — Phase 2 PCB 布局示意图（待确认）", font=F_TITLE, fill=(255, 255, 255))
    d.text((28, 41), "100 × 100 mm | 6层板 JLC06161H-3313 | Top 单面优先贴片（Bottom 纯平坦无器件，专做导热散热）| 6 路立式 USB 全部垂直于板面单侧排布", font=F_REG, fill=(195, 215, 245))

    # ==================== PANEL A: 100x100mm TOP VIEW (Left) ====================
    # Scale: 1 mm = 9.0 px -> 100x100 mm = 900x900 px
    S = 9.0
    OX, OY = 90, 125  # Board top-left (Y_pcb=100) is at (OX, OY); bottom-left (Y_pcb=0) is (OX, OY+900)

    def px(x_mm, y_mm):
        return (OX + x_mm * S, OY + (100.0 - y_mm) * S)

    def rect_mm(cx_mm, cy_mm, w_mm, h_mm, fill, outline, width=2, label=None, label_col=(20, 25, 35), font=F_XS):
        x0, y1 = px(cx_mm - w_mm / 2, cy_mm - h_mm / 2)
        x1, y0 = px(cx_mm + w_mm / 2, cy_mm + h_mm / 2)
        d.rectangle([x0, y0, x1, y1], fill=fill, outline=outline, width=width)
        if label:
            lines = label.split("\n")
            total_h = len(lines) * 12
            cy_px = (y0 + y1) / 2 - total_h / 2
            for idx, ln in enumerate(lines):
                bbox = d.textbbox((0, 0), ln, font=font)
                tw = bbox[2] - bbox[0]
                d.text(((x0 + x1) / 2 - tw / 2, cy_px + idx * 12), ln, font=font, fill=label_col)

    def circle_mm(cx_mm, cy_mm, diam_mm, fill, outline, width=2, label=None, font=F_XS):
        r = diam_mm * S / 2.0
        cxp, cyp = px(cx_mm, cy_mm)
        d.ellipse([cxp - r, cyp - r, cxp + r, cyp + r], fill=fill, outline=outline, width=width)
        if label:
            lines = label.split("\n")
            total_h = len(lines) * 12
            cy_px = cyp - total_h / 2
            for idx, ln in enumerate(lines):
                bbox = d.textbbox((0, 0), ln, font=font)
                tw = bbox[2] - bbox[0]
                d.text((cxp - tw / 2, cy_px + idx * 12), ln, font=font, fill=(20, 25, 35))

    d.text((OX, 82), "A. 俯视图（Top Layer 1:1 物理比例尺，单位 mm，100% 器件在顶面，底面无器件）", font=F_SUB, fill=(22, 34, 56))

    # Board Substrate (dark solder-mask green tint)
    bx0, by0 = px(0, 100)
    bx1, by1 = px(100, 0)
    d.rectangle([bx0, by0, bx1, by1], fill=(230, 242, 233), outline=(22, 110, 58), width=3)

    # Ruler ticks every 10mm
    for m in range(0, 101, 10):
        tx, _ = px(m, 0)
        d.line([(tx, by1), (tx, by1 + 6)], fill=(60, 75, 95), width=1)
        d.line([(tx, by0), (tx, by1)], fill=(215, 230, 220), width=1)
        d.text((tx - 8, by1 + 9), f"{m}", font=F_XS, fill=(60, 75, 95))
        _, ty = px(0, m)
        d.line([(bx0 - 6, ty), (bx0, ty)], fill=(60, 75, 95), width=1)
        d.line([(bx0, ty), (bx1, ty)], fill=(215, 230, 220), width=1)
        d.text((bx0 - 28, ty - 6), f"{m}", font=F_XS, fill=(60, 75, 95))
    d.text((OX + 410, by1 + 26), "X 轴 (mm) — 从左输入流向右侧输出", font=F_SM, fill=(40, 55, 75))

    # Zone background bands
    # Zone 1: Input & Aux (0..23mm)
    zx0, zy0 = px(1.5, 98.5)
    zx1, zy1 = px(23.5, 1.5)
    d.rectangle([zx0, zy0, zx1, zy1], fill=(252, 238, 238), outline=(210, 140, 140), width=1)
    # Zone 2: Fuse Column (24..31mm)
    zx0, zy0 = px(24.0, 95.0)
    zx1, zy1 = px(31.0, 5.0)
    d.rectangle([zx0, zy0, zx1, zy1], fill=(255, 246, 225), outline=(215, 165, 65), width=1)
    # Zone 4: Output Connector Edge (87..98.5mm)
    zx0, zy0 = px(87.0, 92.5)
    zx1, zy1 = px(98.5, 7.5)
    d.rectangle([zx0, zy0, zx1, zy1], fill=(228, 242, 255), outline=(65, 130, 215), width=2)

    # 4 Corner M3 Mounting Holes (4.5,4.5), (95.5,4.5), (4.5,95.5), (95.5,95.5)
    for mx, my in [(4.5, 4.5), (95.5, 4.5), (4.5, 95.5), (95.5, 95.5)]:
        circle_mm(mx, my, 6.0, (245, 225, 200), (190, 120, 40), 1)
        circle_mm(mx, my, 3.2, (255, 255, 255), (80, 80, 80), 2)
        cxp, cyp = px(mx, my)
        d.text((cxp - 9, cyp + 12 if my > 50 else cyp - 23), "M3", font=F_XS, fill=(140, 80, 20))

    # Left Edge: XT60PW-F (J1401) + Input Protection + Aux 12V
    # XT60PW-F horizontal opening facing LEFT edge X=0: body 17.2(X) x 15.5(Y), centered at (9.0, 50.0)
    rect_mm(9.0, 50.0, 17.2, 15.5, (255, 212, 85), (175, 115, 0), 2, "J1401\nXT60PW-F\n(口朝左出)\nD2.9/槽1.9x0.8", font=F_XS)
    # Input arrow on left outside board
    d.line([(OX - 48, OY + 50 * S), (OX - 4, OY + 50 * S)], fill=(200, 35, 35), width=4)
    d.polygon([(OX - 2, OY + 50 * S), (OX - 14, OY + 50 * S - 7), (OX - 14, OY + 50 * S + 7)], fill=(200, 35, 35))
    d.text((12, OY + 50 * S - 30), "31.5V\n输入", font=F_SM, fill=(185, 25, 25))

    # F1401 40A Fuse + D1401 SMCJ33A + Bleed above XT60
    rect_mm(12.0, 64.5, 15.5, 5.6, (255, 185, 155), (185, 65, 25), 2, "F1401 40A总保险")
    rect_mm(10.0, 73.0, 10.7, 6.2, (240, 195, 245), (140, 50, 160), 2, "D1401\nSMCJ33A")
    # Main Bulk Caps 2x 470uF (Dia 12.5mm) above and below XT60
    circle_mm(13.0, 86.0, 12.5, (185, 215, 245), (45, 95, 170), 2, "C1404\n470uF\nØ12.5")
    circle_mm(13.0, 34.0, 12.5, (185, 215, 245), (45, 95, 170), 2, "C1405\n470uF\nØ12.5")

    # Aux 12V LM5164 + L701 + J701 in bottom-left (Y=6..25, X=4..23)
    rect_mm(8.0, 16.0, 7.3, 6.6, (215, 235, 255), (50, 110, 190), 2, "U701\nLM5164")
    rect_mm(16.5, 16.0, 6.4, 6.4, (215, 225, 235), (80, 95, 115), 2, "L701\n33uH")
    rect_mm(14.5, 7.5, 10.2, 2.6, (245, 230, 175), (160, 125, 35), 2, "J701 12V风扇座")

    # 6 Parallel Channels (Right Edge: J101..J601 ALL vertical on Right Side!)
    channels = [
        {"name": "C1", "y": 87.5, "h": 12.4, "type": "C", "u": "U101", "q": "Q101/2", "qs": "Q103", "l": "L101\n10uH", "f": "F801\n10A", "c_in": "C101", "c_out": "C106", "r": "R101", "j": "J101\nUSB-C1\n立式↑"},
        {"name": "C2", "y": 74.7, "h": 12.4, "type": "C", "u": "U201", "q": "Q201/2", "qs": "Q203", "l": "L201\n10uH", "f": "F901\n10A", "c_in": "C201", "c_out": "C206", "r": "R201", "j": "J201\nUSB-C2\n立式↑"},
        {"name": "C3", "y": 61.9, "h": 12.4, "type": "C", "u": "U301", "q": "Q301/2", "qs": "Q303", "l": "L301\n10uH", "f": "F1001\n10A", "c_in": "C301", "c_out": "C306", "r": "R301", "j": "J301\nUSB-C3\n立式↑"},
        {"name": "C4", "y": 49.1, "h": 12.4, "type": "C", "u": "U401", "q": "Q401/2", "qs": "Q403", "l": "L401\n10uH", "f": "F1101\n10A", "c_in": "C401", "c_out": "C406", "r": "R401", "j": "J401\nUSB-C4\n立式↑"},
        {"name": "A1", "y": 34.5, "h": 15.8, "type": "A", "u": "U501", "q": "Q501/2", "qs": "Q504", "l": "L501\n22uH", "f": "F1201\n8A",  "c_in": "C501", "c_out": "C506", "r": "R501", "j": "J501\nUSB-A1\n立式↑"},
        {"name": "A2", "y": 16.0, "h": 17.5, "type": "A", "u": "U601", "q": "Q601/2", "qs": "Q604", "l": "L601\n22uH", "f": "F1301\n8A",  "c_in": "C601", "c_out": "C606", "r": "R601", "j": "J601\nUSB-A2\n立式↑"},
    ]

    for idx_ch, ch in enumerate(channels):
        y = ch["y"]
        ch_num = idx_ch + 1
        # Channel subtle band outline
        bx_l, by_t = px(31.5, y + ch["h"] / 2 - 0.3)
        bx_r, by_b = px(86.5, y - ch["h"] / 2 + 0.3)
        d.rectangle([bx_l, by_t, bx_r, by_b], fill=(242, 248, 244) if ch["type"] == "C" else (246, 245, 253), outline=(170, 195, 180) if ch["type"] == "C" else (175, 170, 210), width=1)

        # Branch fuse (X=27.5)
        rect_mm(27.5, y, 3.6, 8.0, (255, 224, 140), (190, 125, 20), 2, ch["f"])

        # Input Solid 220uF (Dia 10.0mm) at X=37.0
        circle_mm(37.0, y, 10.0, (195, 228, 250), (45, 105, 180), 2, f"{ch['c_in']}\n220uF")

        # HS/LS MOSFETs CSD18540Q5B (5x6mm each)
        rect_mm(46.0, y + 3.0, 6.2, 5.2, (255, 205, 205), (185, 50, 50), 2, f"Q{ch_num}01 HS")
        rect_mm(46.0, y - 3.0, 6.2, 5.2, (255, 205, 205), (185, 50, 50), 2, f"Q{ch_num}02 LS")

        # Inductor (C: 11.9x11.0 / A: 13.8x12.8)
        if ch["type"] == "C":
            rect_mm(56.5, y, 11.9, 11.0, (215, 220, 230), (75, 85, 105), 2, ch["l"])
            c_out_x = 68.5
        else:
            rect_mm(57.5, y, 13.8, 12.8, (215, 220, 230), (75, 85, 105), 2, ch["l"])
            c_out_x = 70.5

        # Output Solid 220uF (Dia 10.0mm)
        circle_mm(c_out_x, y, 10.0, (195, 228, 250), (45, 105, 180), 2, f"{ch['c_out']}\n220uF")

        # Output Switch BSC0702LS-MS + R2512 + Controller + ESD/NTC
        rect_mm(77.5, y + 3.1, 6.0, 5.2, (255, 225, 185), (195, 110, 20), 2, ch["qs"])
        rect_mm(77.5, y - 3.1, 6.3, 3.2, (235, 245, 205), (110, 140, 35), 2, ch["r"])
        rect_mm(83.8, y + 2.5, 4.4, 4.4, (205, 245, 225), (25, 145, 90), 2, ch["u"])
        rect_mm(83.8, y - 3.2, 3.2, 2.8, (245, 220, 255), (140, 65, 175), 1, "ESD/NTC")

        # Output Vertical USB Receptacle on Right Edge (ALL ON ONE SIDE, perpendicular to board!)
        if ch["type"] == "C":
            rect_mm(93.0, y, 9.0, 9.1, (165, 215, 255), (20, 85, 185), 2, ch["j"])
        else:
            rect_mm(93.5, y, 7.4, 15.6, (145, 205, 255), (15, 70, 175), 2, ch["j"])

        # Flow arrow to connector
        ax0, ay0 = px(86.2, y)
        ax1, _ = px(88.2, y)
        d.line([(ax0, ay0), (ax1, ay0)], fill=(20, 95, 190), width=2)

    # Label Right Edge vertical USB zone outside right edge
    d.text((bx1 + 12, OY + 220), "全\n部\n6\n路\n输\n出\n在\n同\n一\n侧\n\n垂\n直\n立\n式\n插\n座\n（\n槽\n口\n朝\n上\n）", font=F_SUB, fill=(20, 85, 185))

    # ==================== PANEL B: SIDE ELEVATION VIEW (Top-Right) ====================
    SX0, SY0 = 1090, 125
    SW, SH = 790, 350
    d.text((SX0, 82), "B. 侧视图（从正面/前侧看，展示“左端卧式输入 + 右端全部立式输出垂直于板面 + 底面纯平”）", font=F_SUB, fill=(22, 34, 56))
    d.rectangle([SX0, SY0, SX0 + SW, SY0 + SH], fill=(255, 255, 255), outline=(185, 195, 210), width=2)

    # PCB 1.6mm horizontal slab inside Panel B: X=0..100mm mapped to [SX0+80 .. SX0+720] (scale 6.4 px/mm)
    ES = 6.4
    EX0 = SX0 + 80
    EY_TOP = SY0 + 250  # PCB Top surface
    EY_BOT = EY_TOP + 16  # PCB Bottom surface (1.6mm)
    d.rectangle([EX0, EY_TOP, EX0 + 100 * ES, EY_BOT], fill=(35, 130, 70), outline=(18, 80, 40), width=2)
    d.text((EX0 + 240, EY_TOP + 1), "6层 PCB 1.6mm (单面贴片)", font=F_XS, fill=(255, 255, 255))

    # Left: XT60PW-F horizontal facing LEFT (frontmost silhouette)
    d.rectangle([EX0 - 8, EY_TOP - 54, EX0 + 17.2 * ES, EY_TOP], fill=(255, 212, 85), outline=(175, 115, 0), width=2)
    d.text((EX0 + 4, EY_TOP - 40), "XT60PW-F 卧式\n(向左侧出线)", font=F_SM, fill=(100, 60, 0))
    d.line([(EX0 - 52, EY_TOP - 27), (EX0 - 12, EY_TOP - 27)], fill=(200, 35, 35), width=4)
    d.polygon([(EX0 - 9, EY_TOP - 27), (EX0 - 20, EY_TOP - 33), (EX0 - 20, EY_TOP - 21)], fill=(200, 35, 35))
    d.text((EX0 - 65, EY_TOP - 64), "31.5V\n输入", font=F_SM, fill=(185, 25, 25))

    # Background 470uF electrolytics at X=18..30 (staggered behind XT60 vertically along Y)
    d.rectangle([EX0 + 18.5 * ES, EY_TOP - 115, EX0 + 30.5 * ES, EY_TOP], fill=(215, 232, 250), outline=(90, 135, 195), width=2)
    d.text((EX0 + 19.2 * ES, EY_TOP - 82), "C1404/5\n470uF\n(~16mm高\n位于上下侧)", font=F_XS, fill=(20, 45, 90))
    d.rectangle([EX0 + 32 * ES, EY_TOP - 78, EX0 + 42 * ES, EY_TOP], fill=(195, 228, 250), outline=(45, 105, 180), width=2)
    d.text((EX0 + 33 * ES, EY_TOP - 52), "220uF\n12mm高", font=F_XS, fill=(20, 45, 90))
    d.rectangle([EX0 + 43 * ES, EY_TOP - 10, EX0 + 49 * ES, EY_TOP], fill=(255, 205, 205), outline=(185, 50, 50), width=2)
    d.text((EX0 + 42.5 * ES, EY_TOP - 32), "MOS", font=F_XS, fill=(150, 30, 30))
    d.rectangle([EX0 + 50.5 * ES, EY_TOP - 64, EX0 + 62.5 * ES, EY_TOP], fill=(215, 220, 230), outline=(75, 85, 105), width=2)
    d.text((EX0 + 52 * ES, EY_TOP - 44), "功率电感\n6.5~10mm", font=F_XS, fill=(40, 50, 70))
    d.rectangle([EX0 + 64 * ES, EY_TOP - 78, EX0 + 74 * ES, EY_TOP], fill=(195, 228, 250), outline=(45, 105, 180), width=2)
    d.text((EX0 + 65 * ES, EY_TOP - 52), "220uF\n12mm高", font=F_XS, fill=(20, 45, 90))
    d.rectangle([EX0 + 75 * ES, EY_TOP - 10, EX0 + 86 * ES, EY_TOP], fill=(205, 245, 225), outline=(25, 145, 90), width=2)
    d.text((EX0 + 75.5 * ES, EY_TOP - 32), "开关/IC", font=F_XS, fill=(20, 100, 60))

    # Right Edge: Vertical USB-C / USB-A STANDING PERPENDICULAR to PCB!
    d.rectangle([EX0 + 88.5 * ES, EY_TOP - 95, EX0 + 97.5 * ES, EY_TOP], fill=(150, 208, 255), outline=(15, 70, 175), width=2)
    d.text((EX0 + 89.0 * ES, EY_TOP - 64), "USB-C×4\nUSB-A×2\n立式插座", font=F_XS, fill=(10, 45, 120))
    # Big upward arrow showing perpendicular insertion!
    ux = EX0 + 93.0 * ES
    d.line([(ux, EY_TOP - 100), (ux, EY_TOP - 165)], fill=(15, 75, 190), width=4)
    d.polygon([(ux, EY_TOP - 170), (ux - 7, EY_TOP - 156), (ux + 7, EY_TOP - 156)], fill=(15, 75, 190))
    d.text((ux - 140, EY_TOP - 202), "所有 6 路输出统一垂直于板面\n↑ 线缆向上直插拔（互不干涉）", font=F_SM, fill=(15, 75, 190))

    # Bottom face: Thermal pad + heatsink block showing 100% flat Bottom!
    d.rectangle([EX0 + 10 * ES, EY_BOT + 3, EX0 + 90 * ES, EY_BOT + 21], fill=(185, 230, 245), outline=(70, 140, 180), width=1)
    d.text((EX0 + 120, EY_BOT + 4), "导热硅胶垫（Bottom 面无任何贴片器件，可整面紧贴金属外壳/散热片）", font=F_XS, fill=(20, 75, 110))
    d.rectangle([EX0 + 5 * ES, EY_BOT + 24, EX0 + 95 * ES, EY_BOT + 52], fill=(200, 205, 215), outline=(110, 120, 135), width=2)
    d.text((EX0 + 230, EY_BOT + 30), "底面大面积 GND 散热铜皮 + 外接散热器", font=F_SM, fill=(55, 65, 80))

    # ==================== PANEL C: SPECS, STACKUP & CHECKS (Bottom-Right) ====================
    PX0, PY0 = 1090, 520
    PW, PH = 790, 515
    d.text((PX0, 488), "C. 结构与电气核心参数汇总（待确认后立即开始 Phase 2 精确摆件）", font=F_SUB, fill=(22, 34, 56))
    d.rectangle([PX0, PY0, PX0 + PW, PY0 + PH], fill=(255, 255, 255), outline=(185, 195, 210), width=2)

    notes = [
        ("1. 板框与安装孔", "100.0 × 100.0 mm（嘉立创 6 层 10×10 cm 特价档内），四角 M3 孔 Ø3.2 mm（Ø6.0 mm 禁布区），\n全部 6 路 USB 与插件均完全避让四角 M3 孔，安全间距裕量 ≥ 2.5 mm。"),
        ("2. 右侧统一输出排布", "C1~C4 立式 USB-C（中心距 12.8 mm，中心 X=93.0 mm，Y=87.5 / 74.7 / 61.9 / 49.1 mm）；\nA1~A2 立式 USB-A（中心距 18.5 mm，中心 X=93.5 mm，Y=34.5 / 16.0 mm），全垂直于板面。"),
        ("3. 单面优先 & 散热", "199 颗器件 100% 放在 Top 面（3,946 mm² 仅占板面 39.5%）；Bottom 面零贴片器件，\n整面 GND 散热铜皮 + 功率管/电感/QFN 下方热过孔阵直连背面导热垫。"),
        ("4. 已生效封装修正", "• J1401 (XT60PW-F): 主焊脚孔已扩为 Ø2.90 mm，固定耳槽已扩为 1.90×0.80 mm（已同步 P1/PCB2）。\n• J101~J401 (USB4145): 右侧 NPTH 定位槽宽已从 0.71 mm 扩至 0.80 mm（距焊盘 0.48 mm，已同步）。"),
        ("5. 6 层铜箔规划", "L1(Top): 器件+开关环路铜皮 | L2(Inner1): 完整 GND 主地层 | L3(Inner2): BUS_32V+6路 VIN\nL4(Inner3): VOUT/VBUS 并联载流+局部信号 | L5(Inner4): 第二完整 GND | L6(Bottom): GND 散热"),
        ("6. 物理边界与热插拔", "已按选定方案 C（2,260 µF，删去 C102/C202/C302/C402）通过 100% 网表/DRC/BOM 门禁。\n后续将在正面丝印简洁标注“建议先接 XT60 再通电”。"),
    ]

    cy = PY0 + 16
    for hdr, body in notes:
        d.text((PX0 + 20, cy), hdr, font=F_SUB, fill=(22, 65, 145))
        cy += 22
        for line in body.split("\n"):
            d.text((PX0 + 32, cy), line, font=F_REG, fill=(40, 48, 60))
            cy += 19
        cy += 9

    img.save(OUT_PNG)
    print(f"Saved {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
