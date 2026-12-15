import csv
import json
import math
import urllib.request
from pathlib import Path

BASE = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2_1")
PROD_BOM = BASE / r"outputs\BOM_PSU_V2_2_1_850W_Production.csv"
PROC_BOM = BASE / r"outputs\BOM_PSU_V2_2_1_LCSC_Procurement.csv"

USD_TO_RMB = 7.25

# Verified in-stock LCSC replacements & low-cost optimizations (identical to previous audit + 2026-12-13 fixes)
REPLACEMENTS = {
    "C2969779": {
        "new_lcsc": "C61742",
        "mpn": "L6599ADTR",
        "mfg": "ST(意法半导体)",
        "val": "L6599AD",
        "desc": "618V 8.85V~16V SO-16 编带",
        "note": "【现货替换原C2969779】L6599ADTR(同硅片A版编带)，降本约77%",
    },
    "C2976783": {
        "new_lcsc": "C1564126",
        "mpn": "G2RL-1A-E DC12",
        "mfg": "OMRON(欧姆龙)",
        "val": "G2RL-1A-E DC12",
        "desc": "功率继电器 12VDC 16A SPST-NO 5mm",
        "note": "【二审现货替换】OMRON原厂12V 16A继电器替换缺货C2976884/C2976783",
    },
    "C79882": {
        "new_lcsc": "C695834",
        "mpn": "EL1018",
        "mfg": "UMW(友台半导体)",
        "val": "EL1018(TA)-VG",
        "desc": "DC输入 LSOP-4 隔离电压5000Vrms CTR=130-260%",
        "note": "【现货替换原C79882】LSOP-4 5kVrms CTR=130-260%",
    },
    "C35220": {
        "new_lcsc": "C77511",
        "mpn": "1206B222K102CT",
        "mfg": "Walsin(华新科)",
        "val": "2.2nF",
        "desc": "2.2nF ±10% 1kV X7R 1206",
        "note": "【现货升级替换原C35220】耐压从500V升级至1kV X7R 1206",
    },
    "C17521": {
        "new_lcsc": "C2933402",
        "mpn": "FRC0805F2R20TS",
        "mfg": "FOJAN(富捷)",
        "val": "2.2Ω",
        "desc": "2.2Ω ±1% 125mW 厚膜电阻 0805",
        "note": "【现货替换原C17521】2.2Ω ±1% 125mW 0805",
    },
    "C720917": {
        "new_lcsc": "C386166",
        "mpn": "UMK325AB7106KMHP",
        "mfg": "Taiyo Yuden(太阳诱电)",
        "val": "10uF",
        "desc": "10uF ±10% 50V 1210 X7R",
        "note": "【二审现货替换】太阳诱电10uF/50V 1210 X7R替换缺货C116808/原误标C720917",
    },
    "C44589": {
        "new_lcsc": "C2858129",
        "mpn": "ELJ1E101M061100Y",
        "mfg": "TOPAZ(广东拓朴)",
        "val": "100uF",
        "desc": "100uF 25V Ø6.3x11mm P=2.5mm",
        "note": "【现货替换原错误C编号C44589】100uF 25V Ø6.3x11mm P=2.5mm",
    },
    "C2848130": {
        "new_lcsc": "C36138",
        "mpn": "1N5408",
        "mfg": "MDD(辰达半导体)",
        "val": "1N5408",
        "desc": "1kV 3A DO-201AD",
        "note": "【现货替换原错误C编号C2848130】1kV 3A DO-201AD",
    },
    "C36414": {
        "new_lcsc": "C5339752",
        "mpn": "XRNR6045-47uH/M",
        "mfg": "XR(祥如)",
        "val": "47uH",
        "desc": "47uH ±20% 1.2A/Isat 1.4A 6x6mm",
        "note": "【现货替换原错误C编号C36414】47uH ±20% 1.2A/Isat 1.4A 6x6mm；备选C497841(MOQ=5)",
    },
    "C479760": {
        "new_lcsc": "C394021",
        "mpn": "MF52B 103F3950-100",
        "mfg": "时恒",
        "val": "MF5210KF3950-B1",
        "desc": "10kΩ ±1% B=3950K 珠状NTC",
        "note": "【现货替换原错误C编号C479760】10kΩ ±1% B=3950K 珠状NTC",
    },
    "C341726": {
        "new_lcsc": "C3018880",
        "mpn": "CRST073N15N",
        "mfg": "CRMICRO(华润微)",
        "val": "CRST073N15N",
        "desc": "N-Channel 150V 160A 7.3mΩ@10V Qg=79nC TO-220",
        "note": "【低价优选替换原C341726(NCEP15T14)】4颗省约$3.90(单颗降39%)，150V/7.3mΩ/Qg=79nC兼容性优；备选原C341726",
    },
}

SPECIAL_NOTES = {
    "C13585": "【P1-2 升级】C704 由 22uF/25V 升级为 10uF/50V 1206 X5R，适配 U702 改接 VOUT_31V5(31.5V)",
    "C16015": "【P1-2 升级】D701 由 SS34(40V) 升级为 SS36(60V/3A SMA)，适配 VOUT_31V5(31.5V) 留足89%余量",
    "C2904253": "【P1-5 修订】R210-R212 由 62mΩ 改 82mΩ/3W(3并=27.33mΩ)，PFC PCL 降至 14.63A < L201 17A",
    "C17633": "【P0-2 修订】R522 由 330Ω 改 33kΩ，OVP/OTP 触发时将 L6599AD DIS 钳位至 3.45V < 5.0V",
    "C17414": "【P0-3+P1-2 修订】R713 由 4.7kΩ 改 10kΩ(功耗降至87mW<125mW)；R710 由 4.7kΩ 改 10kΩ",
    "C17673": "【二审P0-NEW-1+P1-2】含新增R526(Q502集电极4.7kΩ限流防损R514)及R604(假负载降额48.5mW)",
    "C17798": "【二审P0阻值纠偏】R506由C17796(68.1Ω误标)改为C17798(680Ω 0805W8F6800T5E)，ngspice验证截止余量I_KA>=1.299mA",
    "C28323": "【二审容值纠偏】C304由100nF改为1uF/50V 0805 X7R(CL21B105KBFNNNE)，满足L6599AD CSS软起动规范",
    "C1564126": "【二审现货替换】K101由缺货C2976884替换为OMRON G2RL-1A-E DC12(C1564126)",
    "C386166": "【二审现货替换】C406-C411由缺货C116808替换为Taiyo Yuden UMK325AB7106KMHP(C386166)",
    "C17801": "【P1-2 温控校准】R709=68kΩ 配合 R710=10k/R715=47k/R716=5.1k，VOUT_31V5供电下46~95℃调速6.74~10.32V、断线11.26V/短路11.62V",
    "C17713": "【P1-2 温控校准】R715=47kΩ 抬升 RT701 断线电压至 10.10V(高于 U701B 8.16V 门槛 +1.94V)",
    "C27834": "【P1-2 断线钳位】R716=5.1kΩ 防止 RT701 断线时风扇电压飙高，开关仿真稳态 11.26V",
}

def fetch_lcsc(code: str) -> dict:
    url = f"https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={code}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        d = json.loads(resp.read().decode("utf-8")).get("result") or {}
    plist = d.get("productPriceList") or []
    # Find lowest qty tier <= 100 or first tier
    unit_usd = None
    moq = d.get("minBuyNumber") or 1
    if plist:
        unit_usd = float(plist[0].get("productPrice") or 0.0)
        moq = int(plist[0].get("ladder") or moq or 1)
    return {
        "stock": int(d.get("stockNumber") or 0),
        "moq": moq,
        "unit_usd": unit_usd,
        "mpn": d.get("productModel") or "",
        "brand": d.get("brandNameEn") or d.get("brandName") or "",
    }

rows_out = []
fieldnames = [
    "Designators", "Qty", "Procurement_Source", "LCSC_ID", "PartNumber", "Manufacturer",
    "Value", "Package", "MountSide", "MountType", "Description", "LCSC_Stock", "MOQ",
    "Unit_USD", "Unit_RMB_Est", "Buy_Qty_MinMOQ", "Subtotal_MOQ_USD", "Subtotal_MOQ_RMB_Est", "Notes"
]

with open(PROD_BOM, "r", encoding="utf-8-sig") as f:
    prod_rows = list(csv.DictReader(f))

cache = {}
total_board_usd = 0.0
total_moq_usd = 0.0
oos_items = []
low_stock = []

for r in prod_rows:
    des = r["Designators"]
    qty = int(r["Qty"])
    orig_lcsc = r["LCSC_ID"].strip()
    mpn = r["PartNumber"].strip()
    mfg = r["Manufacturer"].strip()
    val = r["Value"].strip()
    pkg = r["Package"].strip()
    side = r["MountSide"].strip()
    mtype = r["MountType"].strip()
    desc = r["Description"].strip()
    note = r["Notes"].strip()

    if orig_lcsc == "DNP":
        rows_out.append({
            "Designators": des, "Qty": 0, "Procurement_Source": "DNP_不采购", "LCSC_ID": "DNP",
            "PartNumber": mpn, "Manufacturer": mfg, "Value": val, "Package": pkg,
            "MountSide": side, "MountType": mtype, "Description": desc,
            "LCSC_Stock": "外部采购/DNP", "MOQ": "-", "Unit_USD": "-", "Unit_RMB_Est": "-",
            "Buy_Qty_MinMOQ": 0, "Subtotal_MOQ_USD": "-", "Subtotal_MOQ_RMB_Est": "-", "Notes": note,
        })
        continue

    if orig_lcsc in ("TAOBAO_XGY_157125", "TAOBAO_XGY_PQ2620_22UH", "CUSTOM_MAG", "C911412"):
        if orig_lcsc == "TAOBAO_XGY_157125":
            src = "用户自行外采(淘宝现货)"
            n_txt = "【提醒:勿漏外采!】PFC 470uH/17A 铁硅铝磁环电感(44.5x19.4mm P=19mm)，立创无此料需同步淘宝外采"
        elif orig_lcsc == "TAOBAO_XGY_PQ2620_22UH":
            src = "用户自行外采(淘宝现货)"
            n_txt = "【外采标准件】即您确认的PQ2620 22uH/15A 3脚扁铜谐振电感(兴广域淘宝现货)"
        elif orig_lcsc == "CUSTOM_MAG":
            src = "用户自行外采(手工定制)"
            n_txt = "【外采定制】LLC主变压器 PQ3535 6+6P 19:3:3 Lm=140uH 3750VAC，见T301制作规格书"
        else:
            src = "用户自行外采(辅助电源模块)"
            n_txt = "【外采澄清】仅使用1颗LD05-23B12R2(12V/417mA)，本功率板不使用LD05-23B05R2；2024-05后UL认证失效边界"
        rows_out.append({
            "Designators": des, "Qty": qty, "Procurement_Source": src, "LCSC_ID": orig_lcsc,
            "PartNumber": mpn, "Manufacturer": mfg, "Value": val, "Package": pkg,
            "MountSide": side, "MountType": mtype, "Description": desc,
            "LCSC_Stock": "外部采购/DNP", "MOQ": "-", "Unit_USD": "-", "Unit_RMB_Est": "-",
            "Buy_Qty_MinMOQ": qty, "Subtotal_MOQ_USD": "-", "Subtotal_MOQ_RMB_Est": "-", "Notes": n_txt,
        })
        continue

    # LCSC item (possibly replaced)
    rep = REPLACEMENTS.get(orig_lcsc)
    lcsc_id = rep["new_lcsc"] if rep else orig_lcsc
    if rep:
        mpn = rep["mpn"]
        mfg = rep["mfg"]
        val = rep["val"]
        desc = rep["desc"]
        note = rep["note"] + (f" | {note}" if note else "")

    if lcsc_id in SPECIAL_NOTES:
        sn = SPECIAL_NOTES[lcsc_id]
        if sn not in note:
            note = (sn + (" | " + note if note else ""))

    if lcsc_id not in cache:
        cache[lcsc_id] = fetch_lcsc(lcsc_id)
    info = cache[lcsc_id]
    stock = info["stock"]
    moq = info["moq"]
    u_usd = info["unit_usd"] or 0.0
    if stock == 0:
        oos_items.append((des, lcsc_id, mpn))
    elif stock < max(20, qty * 5) and stock < 100:
        low_stock.append((des, lcsc_id, mpn, stock))
        note = f"【低库存预警】实测立创库存约{stock}pcs，下单前核实 | {note}".rstrip(" |")

    buy_qty = max(qty, moq)
    sub_usd = buy_qty * u_usd
    total_board_usd += qty * u_usd
    total_moq_usd += sub_usd

    rows_out.append({
        "Designators": des,
        "Qty": qty,
        "Procurement_Source": "立创商城现货采购",
        "LCSC_ID": lcsc_id,
        "PartNumber": mpn,
        "Manufacturer": mfg,
        "Value": val,
        "Package": pkg,
        "MountSide": side,
        "MountType": mtype,
        "Description": desc,
        "LCSC_Stock": stock,
        "MOQ": moq,
        "Unit_USD": f"{u_usd:.4f}",
        "Unit_RMB_Est": f"{u_usd * USD_TO_RMB:.3f}",
        "Buy_Qty_MinMOQ": buy_qty,
        "Subtotal_MOQ_USD": f"{sub_usd:.2f}",
        "Subtotal_MOQ_RMB_Est": f"{sub_usd * USD_TO_RMB:.2f}",
        "Notes": note,
    })

# Append 8 mandatory assembly accessories
ACCESSORIES = [
    ("ACC_INS_TO247", 1, "外采/立创辅材", "TO-247-SIL-PAD+BUSHING", "TO-247-SIL-PAD+BUSHING", "通用辅材", "0.3mm导热硅胶垫+绝缘粒", "TO-247绝缘套件", "Q201锁HS1B", "Accessory", "TO-247导热绝缘垫片+M3绝缘粒", "外采/自备", "-", "-", "-", 1, "-", "-", "【B9必配】Q201漏极400V高频开关节点与接地散热器HS1B之间必须绝缘"),
    ("ACC_INS_TO220", 5, "外采/立创辅材", "TO-220-SIL-PAD+BUSHING", "TO-220-SIL-PAD+BUSHING", "通用辅材", "0.3mm导热硅胶垫+绝缘粒", "TO-220绝缘套件", "D201/Q401-404", "Accessory", "TO-220导热绝缘垫片+M3绝缘粒(5套)", "外采/自备", "-", "-", "-", 5, "-", "-", "【B9必配】D201(400V)及Q401-Q404(SR_DRAIN)金属背板均带高压/脉冲，必须绝缘锁散热器"),
    ("ACC_THERMAL_PASTE", 1, "外采/立创辅材", "THERMAL-GREASE-5G", "THERMAL-GREASE-5G", "通用辅材", "高导热硅脂(非导电)", "针筒装", "全功率管+RT", "Accessory", "非导电高导热硅脂", "外采/自备", "-", "-", "-", 1, "-", "-", "用于BD101、Q301/Q302直接涂覆，以及绝缘片双面/RT201/RT301测温点"),
    ("ACC_M3_HS_SCREW", 9, "外采/立创辅材", "M3x10-SCREW-NUT-WASHER", "M3x10-SCREW-NUT-WASHER", "通用辅材", "M3x10不锈钢螺丝+螺母+弹垫", "M3标准件", "功率管锁散热器", "Accessory", "M3x10机丝螺丝+防松螺母+弹垫(9套)", "外采/自备", "-", "-", "-", 9, "-", "-", "BD101(1)+Q201(1)+D201(1)+Q301/302(2)+Q401-404(4)"),
    ("ACC_M3_NYLON_STANDOFF", 4, "外采/立创辅材", "M3-NYLON-STANDOFF-KIT", "M3-NYLON-STANDOFF-KIT", "通用辅材", "M3尼龙绝缘隔离柱+尼龙螺丝", "M3尼龙绝缘件", "四角NPTH安装孔", "Accessory", "M3尼龙隔离柱+尼龙螺丝(4套)", "外采/自备", "-", "-", "-", 4, "-", "-", "【推荐绝缘】改板后四角M3孔边铜退让已增至3.08-3.98mm(中心>=4.68mm)，仍强烈推荐配M3尼龙柱/尼龙螺丝"),
    ("ACC_PTFE_SLEEVE", 1, "外采/立创辅材", "PTFE-SLEEVE-ID0.8mm", "PTFE-SLEEVE-ID0.8mm", "通用辅材", "PTFE铁氟龙绝缘套管(内径0.8mm)", "套管", "RT201/RT301引脚", "Accessory", "铁氟龙耐高温绝缘套管(1m)", "外采/自备", "-", "-", "-", 1, "-", "-", "套于RT201/RT301测温热敏电阻引脚，防止与HS1B/HS2B金属散热片碰触"),
    ("ACC_DC_WIRE_27A", 1, "外采/立创辅材", "UL3135-14AWG-SILICONE", "UL3135-14AWG-SILICONE", "通用辅材", "200℃特软硅胶线 14AWG(红/黑各1m)", "硅胶线", "J401 27A输出", "Accessory", "14AWG特软硅胶线(每极双股并联)+铜带/2.5mm2裸铜线", "外采/自备", "-", "-", "-", 1, "-", "-", "J401正负极各穿2股14AWG直焊对接XT60PW-F；L6底层6处开窗建议加焊铜带/镀锡铜线补强"),
    ("ACC_FAN_12V", 1, "外采/立创辅材", "FAN-12V-UNDER-0.5A", "FAN-12V-UNDER-0.5A", "通用辅材", "12VDC散热风扇(推荐<=0.35A)", "标准风扇", "接J701", "Accessory", "12V直流风冷风扇(由VOUT_31V5经U702 Buck降压供电)", "外采/自备", "-", "-", "-", 1, "-", "-", "【P1-2 已卸荷PS601】V2.2.1已将风扇Buck输入改接VOUT_31V5，不再消耗PS601 417mA额度，最高钳位<=11.62V"),
]
for acc in ACCESSORIES:
    rows_out.append(dict(zip(fieldnames, acc)))

with open(PROC_BOM, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fieldnames)
    w.writeheader()
    w.writerows(rows_out)

pcb_comp_count = sum(len([x for x in r["Designators"].split(",") if x.strip()]) for r in prod_rows)
print(f"Generated {PROC_BOM} ({len(rows_out)} rows: {len(prod_rows)} PCB BOM lines / {pcb_comp_count} PCB designators + {len(ACCESSORIES)} accessories)")
print(f"LCSC live SKUs queried: {len(cache)}, OOS={len(oos_items)} {oos_items}, LowStock={low_stock}")
print(f"Per-board LCSC BOM cost: ${total_board_usd:.2f} (RMB {total_board_usd*USD_TO_RMB:.2f}) | MOQ 1st-order total: ${total_moq_usd:.2f} (RMB {total_moq_usd*USD_TO_RMB:.2f})")
