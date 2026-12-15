"""Merge all required shortages, deprecated PO replacements, recommended upgrades, and zero-spare backups
into FastCharger_V2_Supplemental_BOM.csv/.xlsx (3 sheets) and FastCharger_V2_LCSC_Order_15Items.csv/.xlsx,
and fix P2-2a (SW3516H Note copy-paste & fan current limit typo).
"""
from __future__ import annotations

import csv
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
OUT_DIR = ROOT / "outputs"
SUP_CSV = OUT_DIR / "FastCharger_V2_Supplemental_BOM.csv"
SUP_XLSX = OUT_DIR / "FastCharger_V2_Supplemental_BOM.xlsx"
ORD_CSV = OUT_DIR / "FastCharger_V2_LCSC_Order_15Items.csv"
ORD_XLSX = OUT_DIR / "FastCharger_V2_LCSC_Order_15Items.xlsx"

# 15 LCSC SKUs to order now (qty, status_label, po_qty, board_qty, stock_ref, price_ref, note)
ORDER_15_META = {
    "C46550451": {
        "order_qty": 8,
        "board_qty": 12,
        "po_qty": 6,
        "cat": "缺口补齐+弃用替换",
        "stock": "34,496 (MOQ=1)",
        "price_ref": "￥2.32/个 (共~￥18.56)",
        "alt": "与已购6颗输出C106..C606同料号，补6颗装C101..C601+2颗备品；替换原误购液态C383039",
    },
    "C49678": {
        "order_qty": 20,
        "board_qty": 24,
        "po_qty": 20,
        "cat": "缺口补齐",
        "stock": "2,005,400 (MOQ=20)",
        "price_ref": "￥0.0745/个 (共~￥1.49)",
        "alt": "因C113..C413改用100nF/50V全板需24颗，按1×MOQ=20补齐后共40颗(余16颗备品)",
    },
    "C98732": {
        "order_qty": 2,
        "board_qty": 1,
        "po_qty": 0,
        "cat": "弃用替换(性别纠正)",
        "stock": "82,616 (MOQ=1)",
        "price_ref": "~￥4.26/个 (共~￥8.5)",
        "alt": "AMASS原厂卧式公头XT60PW-M(1装板+1备品)，替换原单误购母头C428722",
    },
    "C2762530": {
        "order_qty": 2,
        "board_qty": 1,
        "po_qty": 0,
        "cat": "弃用替换(60A升级)",
        "stock": "1,885 (MOQ=1)",
        "price_ref": "~￥7.63/个 (共~￥15.3)",
        "alt": "60A/100VDC I2t=2887A2s(1装板+1备品)；高分断备选C2998198(TLC TE60)；替换原40A C720195",
    },
    "C5125699": {
        "order_qty": 2,
        "board_qty": 1,
        "po_qty": 0,
        "cat": "弃用替换(5kW升级)",
        "stock": "5,425 (MOQ=1)",
        "price_ref": "~￥3.29/个 (共~￥6.6)",
        "alt": "5kW 33V SMC TVS(1装板+1备品)；更低价现货平替: 长晶C3036234(库存679, MOQ=1, ~￥2.96)；替换原1.5kW C3039953",
    },
    "C380347": {
        "order_qty": 20,
        "board_qty": 4,
        "po_qty": 0,
        "cat": "弃用替换(16V X7R升级)",
        "stock": "708,180 (MOQ=20)",
        "price_ref": "~￥0.225/个 (共~￥4.5)",
        "alt": "10uF 16V X7R 0805(仅C111..C411共4颗)，按1×MOQ=20采购；替换原10V X5R C17024",
    },
    "C2918511": {
        "order_qty": 5,
        "board_qty": 2,
        "po_qty": 0,
        "cat": "弃用替换(25V X7R升级)",
        "stock": "93,635 (MOQ=5)",
        "price_ref": "~￥1.05/个 (共~￥5.2)",
        "alt": "22uF 25V X7R 1210(1×MOQ=5)，升级替换原仅2颗零备品25V X5R C52306",
    },
    "C543414": {
        "order_qty": 20,
        "board_qty": 8,
        "po_qty": 0,
        "cat": "未购新增必补(500mW)",
        "stock": "9,040 (MOQ=20)",
        "price_ref": "~￥0.217/个 (共~￥4.3)",
        "alt": "松下2.2Ω 500mW抗脉冲0805(实测功耗~223mW，严禁换125mW普通电阻！)",
    },
    "C282718": {
        "order_qty": 50,
        "board_qty": 6,
        "po_qty": 0,
        "cat": "未购新增必补",
        "stock": "3,900 (MOQ=50)",
        "price_ref": "~￥0.064/个 (共~￥3.2)",
        "alt": "1nF 100V X7R 0805；更省钱高耐压平替: CCTC C282723(1nF 500V X7R 0805, 库存3000, MOQ=5, 买10颗仅~￥0.77)",
    },
    "C2933369": {
        "order_qty": 100,
        "board_qty": 2,
        "po_qty": 0,
        "cat": "未购新增必补",
        "stock": "1,475,500 (MOQ=100)",
        "price_ref": "~￥0.019/个 (共~￥1.9)",
        "alt": "220Ω ±1% 125mW 0805(VBUSA检测)；备选厚声C17557(MOQ=100)",
    },
    "C51908845": {
        "order_qty": 3,
        "board_qty": 18,
        "po_qty": 18,
        "cat": "零备品手焊备损",
        "stock": "5,344 (MOQ=1)",
        "price_ref": "原单￥2.79/个 (共~￥8.4)",
        "alt": "Q101..Q604全板18颗已购齐但0余量，合并加购3颗防止热风枪损件停工",
    },
    "C5815189": {
        "order_qty": 1,
        "board_qty": 4,
        "po_qty": 4,
        "cat": "零备品手焊备损",
        "stock": "1,555 (MOQ=1)",
        "price_ref": "原单￥7.12/个 (共~￥7.1)",
        "alt": "Type-C立贴母座4颗已购齐但0余量，加购1颗备损",
    },
    "C497897": {
        "order_qty": 1,
        "board_qty": 4,
        "po_qty": 4,
        "cat": "零备品手焊备损",
        "stock": "1,082 (MOQ=1)",
        "price_ref": "原单￥2.59/个 (共~￥2.6)",
        "alt": "C口10uH功率电感4颗已购齐但0余量，加购1颗备损",
    },
    "C20415555": {
        "order_qty": 1,
        "board_qty": 2,
        "po_qty": 2,
        "cat": "零备品手焊备损",
        "stock": "1,271 (MOQ=1)",
        "price_ref": "原单￥2.62/个 (共~￥2.6)",
        "alt": "A口22uH功率电感2颗已购齐但0余量，加购1颗备损",
    },
    "C2873264": {
        "order_qty": 1,
        "board_qty": 1,
        "po_qty": 1,
        "cat": "零备品手焊备损",
        "stock": "2,952 (MOQ=1)",
        "price_ref": "原单￥12.09/个 (共~￥12.1)",
        "alt": "U701 12V辅助降压IC 1颗已购齐但0余量，加购1颗备损",
    },
}

DEPRECATED_PO_ROWS = [
    ["1", "#13", "C428722", "AMASS(艾迈斯)", "XT60PW-F (母头)", "1", "￥3.49", "C98732 (XT60PW-M 公头)", "性别相反！PCB焊盘与电源线对应公头，拆包后挑出封存勿混用"],
    ["2", "#10", "C720195", "Littelfuse(力特)", "0456040.DR (40A/60V)", "1", "￥13.24", "C2762530 (R1245.60 60A/100V)", "620W满载高温降额及10A支路选择性不足，封存留作他用"],
    ["3", "#12", "C3039953", "Yint(音特)", "SMCJ33A (1.5kW)", "5", "￥4.55", "C5125699 或 C3036234 (5.0SMDJ33A 5kW)", "浪涌能量裕量偏低，同封装升级为5kW版本，原5颗留作他用"],
    ["4", "#32", "C383039", "AISHI(艾华)", "ERS1HM221G13OT (220uF 50V液态)", "10", "￥3.04", "C46550451 (PA50V220M10x12 固态)", "液态电解纹波耐受不足，严禁焊入C101..C601输入位置！"],
    ["5", "#19", "C17024", "SAMSUNG(三星)", "CL21A106KPFNNNE (10uF 10V X5R)", "20", "￥2.49", "C380347 (10uF 16V X7R)", "5V偏压下容值衰减严重且仅85°C，请挑出勿用于C111..C411"],
    ["6", "#15", "C52306", "SAMSUNG(三星)", "CL32A226KAJNNNE (22uF 25V X5R)", "2", "￥1.96", "C2918511 (22uF 25V X7R)", "无备品且仅85°C，本次已并入补采X7R升级料C2918511，原2颗备用"],
]


def style_sheet(ws, col_widths: dict[int, int], header_fill="1E3A8A"):
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor=header_fill)
    hdr_font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Microsoft YaHei", size=10, color="0F172A")
    for cell in ws[1]:
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[1].height = 28
    for r in range(2, ws.max_row + 1):
        ws.row_dimensions[r].height = 26
        for c in range(1, ws.max_column + 1):
            cell = ws.cell(r, c)
            cell.font = body_font
            cell.alignment = Alignment(horizontal="center" if c in (1, 2, 7, 8, 9) else "left", vertical="center", wrap_text=True)
            cell.border = border
    for col_idx, w in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = w
    ws.freeze_panes = "A2"


def main() -> None:
    with SUP_CSV.open("r", encoding="utf-8-sig") as f:
        old_rows = list(csv.DictReader(f))

    new_sup_rows = []
    order_items_rows = []
    seen_order_skus = set()

    for row in old_rows:
        sku = row["Supplier Part"].strip()
        des = row["Designator"].strip()
        no_str = row["No."].strip()
        qty = int(row["Quantity"])
        fp = row["Footprint"].strip()
        mpn = row["Manufacturer Part"].strip()
        brand = row["Manufacturer"].strip()
        status = row["Procurement Status"].strip()
        note = row["Note"].strip()
        order_now = 0

        # P2-2a fixes on U101..U401 and U501,U601
        if sku == "C5444674":
            note = "外购预烧协议芯片（务必确认已烧单口独立140W PD3.1公版固件且NTC绑定Pin9；自备12V风扇连续<=0.30A）"
        elif sku == "C406808":
            note = "外购/自备双口快充芯片（内置固定协议无需烧140W固件，本板仅引出Type-A口30W；自备12V小电流风扇连续<=0.30A）"

        if sku in ORDER_15_META:
            meta = ORDER_15_META[sku]
            if sku == "C46550451" and "C106" in des:
                # Output C106..C606 already covered by PO (6 pcs)
                order_now = 0
                status = "已购6颗用于本行(零备品)"
                note = "订单 SO2612033529 已锁料6颗供输出 C106..C606（缺口与2颗备品已合并至第1行 C101..C601 补采8颗）"
            elif sku == "C51908845" and "Q103" in des:
                # Merge backup order into Q101..Q602 row so SKU isn't double-counted
                order_now = 0
                status = "已购足额(备品合并至第29行)"
                note = "订单 SO2612033529 共锁料18颗对应12+6颗全板用量（3颗手焊备损已合并至第29行 Q101..Q602 统一补采，防重复下单）"
            else:
                order_now = meta["order_qty"]
                if meta["po_qty"] == 0:
                    status = "本次需补采"
                    note = meta["alt"]
                elif meta["po_qty"] < meta["board_qty"]:
                    status = f"已购{meta['po_qty']}颗+本次补采{order_now}颗"
                    note = meta["alt"]
                else:
                    status = f"已购足额+本次补备品{order_now}颗"
                    note = meta["alt"]

                if sku not in seen_order_skus:
                    seen_order_skus.add(sku)
                    # Collect all designators sharing this SKU across BOM
                    all_des = ",".join(r["Designator"].strip() for r in old_rows if r["Supplier Part"].strip() == sku)
                    order_items_rows.append({
                        "seq": len(order_items_rows) + 1,
                        "sku": sku,
                        "order_qty": order_now,
                        "brand": brand,
                        "mpn": mpn,
                        "fp": fp,
                        "des": all_des,
                        "board_qty": meta["board_qty"],
                        "po_qty": meta["po_qty"],
                        "cat": meta["cat"],
                        "stock": meta["stock"],
                        "price_ref": meta["price_ref"],
                        "note": meta["alt"],
                    })

        new_sup_rows.append({
            "No.": no_str,
            "Quantity": qty,
            "Designator": des,
            "Footprint": fp,
            "Manufacturer Part": mpn,
            "Manufacturer": brand,
            "Supplier Part": sku,
            "Procurement Status": status,
            "Order_Now_Qty": order_now,
            "Note": note,
        })

    assert len(order_items_rows) == 15, f"Expected 15 unique order SKUs, got {len(order_items_rows)}"

    # 1. Write FastCharger_V2_Supplemental_BOM.csv
    sup_fields = ["No.", "Quantity", "Designator", "Footprint", "Manufacturer Part", "Manufacturer", "Supplier Part", "Procurement Status", "Order_Now_Qty", "Note"]
    with SUP_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sup_fields)
        w.writeheader()
        w.writerows(new_sup_rows)

    # 2. Write FastCharger_V2_LCSC_Order_15Items.csv (LCSC BOM upload friendly)
    ord_fields = ["商品编号", "采购数量", "厂家型号", "封装", "品牌", "位号", "补采性质", "立创实时库存", "参考花费", "选型与替代说明"]
    with ORD_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(ord_fields)
        for it in order_items_rows:
            w.writerow([it["sku"], it["order_qty"], it["mpn"], it["fp"], it["brand"], it["des"], it["cat"], it["stock"], it["price_ref"], it["note"]])

    # 3. Write FastCharger_V2_LCSC_Order_15Items.xlsx
    wb_ord = openpyxl.Workbook()
    ws_o = wb_ord.active
    ws_o.title = "LCSC_Order_15Items"
    ws_o.append(ord_fields)
    for it in order_items_rows:
        ws_o.append([it["sku"], it["order_qty"], it["mpn"], it["fp"], it["brand"], it["des"], it["cat"], it["stock"], it["price_ref"], it["note"]])
    style_sheet(ws_o, {1: 13, 2: 11, 3: 24, 4: 24, 5: 18, 6: 36, 7: 22, 8: 20, 9: 22, 10: 54}, header_fill="0F766E")
    wb_ord.save(ORD_XLSX)

    # 4. Write multi-sheet FastCharger_V2_Supplemental_BOM.xlsx
    wb_sup = openpyxl.Workbook()
    ws1 = wb_sup.active
    ws1.title = "立创商城本次补采清单_15项"
    ws1_hdr = ["序号", "立创商品编号", "本次采购数量", "品牌", "厂家型号", "封装", "对应位号", "整板用量", "订单已购", "补采性质", "实时库存(MOQ)", "参考单价/小计", "低价平替与防坑说明"]
    ws1.append(ws1_hdr)
    for it in order_items_rows:
        ws1.append([it["seq"], it["sku"], it["order_qty"], it["brand"], it["mpn"], it["fp"], it["des"], it["board_qty"], it["po_qty"], it["cat"], it["stock"], it["price_ref"], it["note"]])
    style_sheet(ws1, {1: 7, 2: 14, 3: 13, 4: 18, 5: 24, 6: 24, 7: 36, 8: 10, 9: 10, 10: 22, 11: 20, 12: 22, 13: 54}, header_fill="0F766E")

    ws2 = wb_sup.create_sheet("BOM_Supplemental")
    ws2.append(sup_fields)
    for r in new_sup_rows:
        ws2.append([r[k] for k in sup_fields])
    style_sheet(ws2, {1: 6, 2: 10, 3: 36, 4: 26, 5: 24, 6: 18, 7: 14, 8: 26, 9: 14, 10: 56}, header_fill="1E3A8A")

    ws3 = wb_sup.create_sheet("已购订单弃用防混对照_6项")
    ws3_hdr = ["序号", "原订单序号", "弃用立创编号", "品牌", "弃用型号与规格", "原购数量", "原单实付", "V2.0.2 正式替代编号", "拆包防混封存提醒"]
    ws3.append(ws3_hdr)
    for dr in DEPRECATED_PO_ROWS:
        ws3.append(dr)
    style_sheet(ws3, {1: 7, 2: 12, 3: 14, 4: 18, 5: 32, 6: 10, 7: 11, 8: 32, 9: 54}, header_fill="991B1B")

    wb_sup.save(SUP_XLSX)
    print(f"Updated {SUP_CSV} (47 rows), {SUP_XLSX} (3 sheets), {ORD_CSV} & {ORD_XLSX} (15 SKUs).")


if __name__ == "__main__":
    main()
