r"""Generate the 199-component cost-optimized, zero-PCB-change BOM
from Schematic2 (P1..P5) and verify 1:1 parity with PCB2 (pcb_placed_pins.json).

Preserves:
  - F801..F1301 (all 6 branch fuses)
  - U701 (12V fan buck circuit)
  - J101..J401 (48V/5A vertical Type-C sockets for strict 28V/5A EPR compliance)

Outputs:
  - e:\OpenCode\多口快充模块pcb设计\v2\bom_v2_cost_optimized.csv
"""
import collections
import csv
import glob
import json
import re
from pathlib import Path

SCH_GLOB = r"e:\OpenCode\多口快充模块pcb设计\v2\project\六口快充模块_v2\sch\Schematic2\*.esch2"
PINS_JSON = Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")
OUT_CSV = Path(r"e:\OpenCode\多口快充模块pcb设计\v2\bom_v2_cost_optimized.csv")


def nat_key(des: str):
    m = re.match(r"^([A-Za-z]+)(\d+)$", des)
    if m:
        return (m.group(1), int(m.group(2)), des)
    return (des, 0, des)


def infer_block(des: str) -> str:
    m = re.match(r"^[A-Za-z]+(\d+)$", des)
    if not m:
        return "OTHER"
    num = int(m.group(1))
    if 100 <= num < 200 or num in (801,):
        return "C1 (140W)"
    if 200 <= num < 300 or num in (901,):
        return "C2 (140W)"
    if 300 <= num < 400 or num in (1001,):
        return "C3 (140W)"
    if 400 <= num < 500 or num in (1101,):
        return "C4 (140W)"
    if 500 <= num < 600 or num in (1201,):
        return "USB-A1 (100W)"
    if 600 <= num < 700 or num in (1301,):
        return "USB-A2 (100W)"
    if 700 <= num < 800:
        return "AUX12V (Fan)"
    if num >= 1400:
        return "MAIN_BUS"
    return "OTHER"


def parse_schematic2():
    dev_meta = {}
    comps = {}
    for f in sorted(glob.glob(SCH_GLOB)):
        cur_dev = None
        with open(f, encoding="utf-8") as fp:
            for line in fp:
                if "||{" not in line:
                    continue
                h_str, b_str = line.split("||{", 1)
                h = json.loads(h_str)
                b = json.loads("{" + b_str.rstrip("|\r\n"))
                t = h.get("type")
                if t == "DOCHEAD":
                    cur_dev = b.get("uuid") if b.get("docType") == "DEVICE" else None
                elif t == "META" and cur_dev:
                    dev_meta[cur_dev] = b.get("attributes", {})
                elif t == "ATTR" and b.get("parentId"):
                    comps.setdefault((f, b["parentId"]), {})[b.get("key", "")] = b.get("value")

    real = {}
    for v in comps.values():
        des = v.get("Designator")
        if (
            isinstance(des, str)
            and des
            and not des.startswith(("GND", "VCC", "+", "NET", "P"))
            and "?" not in des
        ):
            assert des not in real, f"Duplicate designator in Schematic2: {des}"
            real[des] = v
    return real, dev_meta


def map_optimized_part(des: str, orig_lcsc: str, orig_mpn: str, orig_fp: str, orig_val: str):
    """Return (Value, Manufacturer_Part, LCSC_Part, Footprint, Compliance_Notes)."""
    # 1. Main Fast-Charge ICs
    if des in ("U101", "U201", "U301", "U401"):
        return (
            "SW3566H",
            "SW3566H",
            "C5444674",
            "QFN-32_L4.0-W4.0-P0.40-BL-EP2.8",
            "[外部自购-请勿在立创下单] 保持原封装",
        )
    if des in ("U501", "U601"):
        return (
            "SW3516H",
            "SW3516H",
            "C406808",
            "QFN-28_L4.0-W4.0-P0.40-BL-EP",
            "[外部自购-请勿在立创下单] Pin26=GND 已确认",
        )

    # 2. 12V Fan Buck IC (preserved, Pin-to-Pin TI replacement)
    if des == "U701":
        return (
            "100V 0.5A 12V_Buck",
            "LM5163DDAR",
            "C2873264",
            "SO-8_L4.9-W3.9-P1.27-LS6.0-BL-EP",
            "TI官方100% Pin-to-Pin直代LM5164DDAR；12V风扇实际<0.25A(>=2x裕量)，零改板",
        )

    # 3. Unified 18x Power MOSFETs (12x Buck HS/LS + 6x Output Isolation)
    if re.match(r"^Q[1-6]0[1-4]$", des):
        return (
            "60V 84A 3.1mΩ@4.5V SGT",
            "BSC0702LS",
            "C501503",
            "PDFN5x6-8L (兼容VSON/TDSON-8)",
            "英飞凌原装5V逻辑驱动低Qg(30nC@4.5V)且IGSS<=±100nA现货(国产备选新洁能NCEP018N60AGU C7465333；静态隔离管Qx03/Qx04兼容美森科BSC0702LS-MS C51908845)",
        )

    # 0. Top-Margin 2.54mm Debug Header Holes (Add into BOM = no; optional 4x 1x5P header)
    if des.startswith("TP"):
        return None

    # 4. Inductors (Review-Fixed: AAPS1010M100F for C1..C4, FCH1365-220M for A1..A2, SMNR6045-470MT for Aux 12V)
    if des in ("L101", "L201", "L301", "L401"):
        return (
            "10uH 15.5A Irms / 17.5A Isat",
            "AAPS1010M100F",
            "C49261540",
            "IND-SMD_L11.9-W11.0_APS1060",
            "恢复原验证扁平线电感(15.5A温升/13.8mΩ)，100%匹配10.5mm底部电极跨距(替换不兼容YSPI1050)",
        )
    if des in ("L501", "L601"):
        return (
            "22uH 6.5A/10A",
            "FCH1365-220M",
            "C20415555",
            "IND-SMD_L13.8-W12.8",
            "保持高性价比现货(￥2.99/颗)",
        )
    if des == "L701":
        return (
            "47uH 1.5A Irms / 1.8A Isat",
            "SMNR6045-470MT",
            "C135307",
            "IND-SMD_L6.0-W6.0_SMNR6045",
            "升级47uH压低500kHz电感纹波峰值，配合12V 6010风扇(<=0.20A)留足LM5163峰值限流裕量",
        )

    # 5. Connectors (USB-C kept at 48V/5A for 28V/5A EPR safety!)
    if des in ("J101", "J201", "J301", "J401"):
        return (
            "USB-C 立贴 48V 5A",
            "USB4145-03-0070-C",
            "C5815189",
            "USB-C-SMD_USB4145-03-0070-C",
            "安全保留：低价国产16P立贴仅标20V/24V，不满足28V/5A 140W EPR规范；维持零改板",
        )
    if des in ("J501", "J601"):
        return (
            "USB-A 立插 30V 5A",
            "USB-125-W-CU-5A",
            "C22394177",
            "USB-A-TH_USB-125-W-CU-5A",
            "保持30V/5A现货(￥0.79/颗)",
        )
    if des == "J1401":
        return (
            "XT60PW-F 30A",
            "XT60PW-F",
            "C428722",
            "TH_2P-XT60PW-F",
            "保持原封装大电流输入座",
        )
    if des == "J701":
        return (
            "PH2.0-2P 风扇座",
            "B2B-PH-K-S(LF)(SN)",
            "C131337",
            "CONN-TH_B2B-PH-K-S",
            "保持原装2P防呆风扇座",
        )

    # 6. Fuses (ALL preserved per user requirement!)
    if des == "F1401":
        return (
            "40A 72VDC",
            "0456040.DR",
            "C720195",
            "FUSE-SMD_L12.1-W4.5",
            "力特40A 72VDC原装现货(蓝宝C5183817当前0库存)；保证40A主保护与零改板",
        )
    if des in ("F801", "F901", "F1001", "F1101"):
        return (
            "10A 125V/250V 2410",
            "JFC2410-2100FS",
            "C136374",
            "FUSE-SMD_L6.1-W2.7",
            "保留C口分保险；国产集电通2410 10A 125V DC/AC直代(C136374)",
        )
    if des in ("F1201", "F1301"):
        return (
            "8A 125V/250V 2410",
            "JFC2410-1800TS",
            "C136390",
            "FUSE-SMD_L6.1-W2.7",
            "保留A口分保险；国产集电通2410 8A 250V直代(C136390)",
        )

    # 7. Protection TVS / ESD
    if des == "D1401":
        return (
            "SMCJ33A 33V 1500W",
            "SMCJ33A",
            "C3039953",
            "SMC_L6.9-W5.9-LS8.0-RD",
            "扬杰/晶导微SMCJ33A现货(C3039953)，配31.5V软启动+34.8V硬件OVP前级",
        )
    if des in ("D101", "D201", "D301", "D401", "D501", "D601"):
        return (
            "5V 超低容 USB ESD",
            "USBLC6-2SC6",
            "C2687116",
            "SOT-23-6",
            "保持高性价比现货(￥0.29/颗)",
        )
    if des in ("D102", "D202", "D302", "D402"):
        return (
            "36V 双路 CC ESD",
            "PESD36VS2UT,215",
            "C85381",
            "SOT-23",
            "保持36V防护裕量(28V EPR必须>=36V)",
        )

    # 8. Current Sense Shunts
    if des in ("R101", "R201", "R301", "R401"):
        return (
            "3mΩ 1% 2W 合金",
            "CUM2512-24FR003",
            "C323766",
            "R2512",
            "保持1% 2W高精度合金采样电阻",
        )
    if des in ("R501", "R601"):
        return (
            "5mΩ 1% 2W 合金",
            "GX2512-2W-5mR-1%",
            "C500617",
            "R2512",
            "毫欧5mΩ±1% 2W现货直代(备选华德C475779/普罗森美C2838948)",
        )

    # 9. Bulk & Power Capacitors (All 12x 220uF unified to 50V Solid Polymer!)
    if des in ("C101", "C201", "C301", "C401", "C501", "C601", "C106", "C206", "C306", "C406", "C506", "C606"):
        return (
            "220uF 50V 固态",
            "PA50V220M10x12",
            "C46550451",
            "CAP-TH_BD10.0-P5.00-D0.6-FD_2",
            "输入/输出12颗全部统一采用50V 220uF固态电容(>2.2A_rms耐纹波，消除输入液态电解发热超载)",
        )
    if des in ("C1404", "C1405"):
        return (
            "470uF 63V 高频低阻电解",
            "63YXJ470MG412.5X25",
            "C437638",
            "CAP-TH_BD12.5-P5.00-D0.6-FD",
            "红宝石63V高频低阻电解现货(外壳内顶已抬高至27.5mm完全兼容25mm高度；亦可选50V 12.5x20mm C111386)",
        )
    if re.match(r"^C[1-6](03|04|07|08|19|22)$", des):
        return (
            "10uF 50V X7R",
            "TCC1210X7R106K500MT",
            "C50767259",
            "C1210",
            "三环1210 10uF 50V X7R高性价比直代(备选风华C116808)",
        )
    if des in ("C1402", "C1403", "C701", "C702"):
        return (
            "2.2uF 100V X7R",
            "TCC1210X7R225K101MTM",
            "C48986181",
            "C1210",
            "三环1210 2.2uF 100V X7R现货替换(备选三星CL32B225KCJZW6E C3899020)",
        )
    if des in ("C703", "C704"):
        return (
            "22uF 25V X7R",
            "CC1210X7R25V226KN",
            "C54157512",
            "C1210",
            "升级125°C耐温25V 22uF X7R(替换原85°C X5R C52306)",
        )
    if des in ("C111", "C211", "C311", "C411", "C113", "C213", "C313", "C413"):
        return (
            "10uF 16V X7R",
            "CL21B106KOQNNNE",
            "C95841",
            "C0805",
            "升级125°C耐温16V 10uF X7R(用于5V VDD5与15mV CSP/CSN差分滤波，>3.2x耐压裕量，修正原误填C15850)",
        )
    if des in ("C123", "C223", "C323", "C423", "C523", "C623"):
        return (
            "1nF 100V X7R",
            "CC0805KRX7R0BB102",
            "C106244",
            "C0805",
            "[新增] 6路半桥SW节点100V高频RC尖峰吸收电容(配500mW吸收电阻损耗179mW安全裕量>2.1x；亦可选470pF 100V X7R C107138进一步降耗)",
        )
    if des in ("R105", "R205", "R305", "R405", "R505", "R605", "R506", "R606"):
        return (
            "2.2Ω 1% 500mW 0805",
            "CRCW08052R20FKEAHP",
            "C2078808",
            "R0805",
            "[终审升额必换] 6路SW吸收电阻(R105..R605，实耗179mW)+A口自举阻尼(R506,R606)，升额至威世500mW高功率耐浪涌0805(原125mW C17521满载超功率禁焊；备选松下500mW ERJP06J2R2V C543414 / 罗姆400mW ESR10EZPF2R20 C3965063 / 厚声333mW HP05W3F220KT5E C2759317)",
        )
    if des in ("R507", "R607"):
        return (
            "220Ω 1% 0805",
            "0805W8F2200T5E",
            "C17557",
            "R0805",
            "[新增] A口SW3516H VBUSA引脚220Ω限流浪涌保护电阻",
        )
    if des in ("R504", "R604"):
        return (
            "2kΩ 1% 0805",
            "RC0805FR-072KL",
            "C114572",
            "R0805",
            "[修正] 串联补偿RT501/RT601过温保护阈值",
        )
    if des in ("RT101", "RT201", "RT301", "RT401"):
        return (
            "NTC 68kΩ 1% 4100K 0805",
            "NTCS0805E3683FXT",
            "C17669500",
            "R0805",
            "威世68kΩ±1% B25/85=4100K玻璃保护型0805现货(补偿SW3566H默认B=4665K及距MOS空间温差，本地105.5°C达3.65kΩ触发保护；国产备选顺络50kΩ 4150K C361626)",
        )

    # 10. 0805 MLCC, Resistors & NTC (keep exact specs, merge duplicates, note JLCPCB Basic/Sample Book)
    if orig_lcsc == "C107146":
        return (
            "2.2nF 50V X7R",
            "CC0805KRX7R9BB222",
            "C107146",
            "C0805",
            "已合并C115..C615与C705重复行；建议用嘉立创SMT基础库或0805样品册避免MOQ=100浪费",
        )

    if orig_fp == "C0805" or orig_fp == "R0805":
        note = "保持原规格；建议用嘉立创SMT基础库或0805样品册采购避免MOQ=100浪费"
        if des.startswith("RT"):
            note = "保持板载0805精密NTC测温阻值与B值精度(±1%)"
        return (orig_val or orig_mpn, orig_mpn, orig_lcsc, orig_fp, note)

    raise ValueError(f"Unhandled component: {des} ({orig_lcsc}, {orig_mpn}, {orig_fp}, {orig_val})")


def main():
    real, dev_meta = parse_schematic2()
    pins_keys = set(json.loads(PINS_JSON.read_text(encoding="utf-8")).keys())

    assert len(real) == 235, f"Expected 235 parts (215 soldered + 20 TP holes), got {len(real)}"
    assert set(real.keys()) == pins_keys, (
        f"Mismatch vs PCB2: only_sch={set(real)-pins_keys}, only_pcb={pins_keys-set(real)}"
    )

    groups = collections.defaultdict(list)
    blocks = collections.defaultdict(set)
    notes_map = {}

    for des in sorted(real.keys(), key=nat_key):
        v = real[des]
        da = dev_meta.get(v.get("Device", ""), {})
        fp = ""
        try:
            fp = json.loads(da.get("FootprintName", "{}")).get("name", "")
        except Exception:
            pass
        orig_lcsc = da.get("Supplier Part") or ""
        orig_mpn = da.get("Manufacturer Part") or da.get("LCSC Part Name") or ""
        orig_val = da.get("Value") or ""

        mapped = map_optimized_part(des, orig_lcsc, orig_mpn, fp, orig_val)
        if mapped is None:
            continue
        val, mpn, lcsc, out_fp, note = mapped
        key = (val, mpn, lcsc, out_fp)
        groups[key].append(des)
        blocks[key].add(infer_block(des))
        notes_map[key] = note

    # Sort nicely by category / first designator
    rows = []
    for key, des_list in sorted(groups.items(), key=lambda kv: (-len(kv[1]), nat_key(kv[1][0]))):
        val, mpn, lcsc, out_fp = key
        blk_str = ", ".join(sorted(blocks[key]))
        rows.append(
            {
                "Designator": ",".join(des_list),
                "Qty": len(des_list),
                "Value": val,
                "Manufacturer_Part": mpn,
                "LCSC_Part": lcsc,
                "Footprint": out_fp,
                "Block": blk_str,
                "Compliance_Notes": notes_map[key],
            }
        )

    total_qty = sum(r["Qty"] for r in rows)
    assert total_qty == 215, f"Expected sum(Qty)==215 soldered parts, got {total_qty}"

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(
            fp,
            fieldnames=[
                "Designator",
                "Qty",
                "Value",
                "Manufacturer_Part",
                "LCSC_Part",
                "Footprint",
                "Block",
                "Compliance_Notes",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Verified 235/235 designators match PCB2 (215 soldered + 20 TP header holes).")
    print(f"Merged BOM lines: {len(rows)}, Total Qty: {total_qty}")
    print(f"Wrote: {OUT_CSV}")


if __name__ == "__main__":
    main()
