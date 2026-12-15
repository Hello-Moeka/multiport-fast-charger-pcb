import json
import shutil
import uuid
from pathlib import Path

pcb_path = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2_1\project\高压功率板_850W_v2_2\pcb\PCB2.epcb2")
bak_path = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v2_2_1\revision\PCB2.epcb2.before_b2_attrs")
shutil.copy2(pcb_path, bak_path)

UPDATES = {
    "C704": {
        "Value": "10uF",
        "Supplier Part": "C13585",
        "Manufacturer Part": "CL31A106KBHNNNE",
        "Manufacturer": "SAMSUNG(三星)",
        "LCSC Part Name": "10uF ±10% 50V",
    },
    "D701": {
        "Value": "SS36",
        "Supplier Part": "C16015",
        "Manufacturer Part": "SS36",
        "Manufacturer": "MDD(辰达半导体)",
        "LCSC Part Name": "电压:60V 电流:3A",
    },
    "R210": {
        "Value": "82mΩ",
        "Supplier Part": "C2904253",
        "Manufacturer Part": "HoJLR2512-3W-82mR-1%",
        "Manufacturer": "Milliohm(毫欧)",
        "LCSC Part Name": "82mΩ ±1% 3W",
        "Name": "HoJLR2512-3W-82mR-1%",
    },
    "R211": {
        "Value": "82mΩ",
        "Supplier Part": "C2904253",
        "Manufacturer Part": "HoJLR2512-3W-82mR-1%",
        "Manufacturer": "Milliohm(毫欧)",
        "LCSC Part Name": "82mΩ ±1% 3W",
        "Name": "HoJLR2512-3W-82mR-1%",
    },
    "R212": {
        "Value": "82mΩ",
        "Supplier Part": "C2904253",
        "Manufacturer Part": "HoJLR2512-3W-82mR-1%",
        "Manufacturer": "Milliohm(毫欧)",
        "LCSC Part Name": "82mΩ ±1% 3W",
        "Name": "HoJLR2512-3W-82mR-1%",
    },
    "R522": {
        "Value": "33kΩ",
        "Supplier Part": "C17633",
        "Manufacturer Part": "0805W8F3302T5E",
        "Manufacturer": "UNI-ROYAL(厚声)",
        "LCSC Part Name": "厚膜电阻 33kΩ ±1%",
    },
    "R601": {
        "Value": "12Ω/3W",
        "Supplier Part": "C1771885",
        "Manufacturer Part": "NKN3WSJR-73-12R",
        "Manufacturer": "YAGEO(国巨)",
        "LCSC Part Name": "绕线电阻 12Ω ±5% 3W",
        "Name": "NKN3WSJR-73-12R-C1771885",
    },
    "R604": {
        "Value": "4.7kΩ",
        "Supplier Part": "C17673",
        "Manufacturer Part": "0805W8F4701T5E",
        "Manufacturer": "UNI-ROYAL(厚声)",
        "LCSC Part Name": "4.7kΩ ±1% 125mW 厚膜电阻",
    },
    "R709": {
        "Value": "68kΩ",
        "Supplier Part": "C17801",
        "Manufacturer Part": "0805W8F6802T5E",
        "Manufacturer": "UNI-ROYAL(厚声)",
        "LCSC Part Name": "厚膜电阻 68kΩ ±1% 125mW",
    },
    "R710": {
        "Value": "10kΩ",
        "Supplier Part": "C17414",
        "Manufacturer Part": "0805W8F1002T5E",
        "Manufacturer": "UNI-ROYAL(厚声)",
        "LCSC Part Name": "厚膜电阻 10kΩ ±1%",
    },
    "R713": {
        "Value": "10kΩ",
        "Supplier Part": "C17414",
        "Manufacturer Part": "0805W8F1002T5E",
        "Manufacturer": "UNI-ROYAL(厚声)",
        "LCSC Part Name": "厚膜电阻 10kΩ ±1%",
    },
    "R715": {
        "Value": "47kΩ",
        "Supplier Part": "C17713",
        "Manufacturer Part": "0805W8F4702T5E",
        "Manufacturer": "UNI-ROYAL(厚声)",
        "LCSC Part Name": "厚膜电阻 47kΩ ±1% 125mW",
    },
    "R716": {
        "Value": "5.1kΩ",
        "Supplier Part": "C27834",
        "Manufacturer Part": "0805W8F5101T5E",
        "Manufacturer": "UNI-ROYAL(厚声)",
        "LCSC Part Name": "厚膜电阻 5.1kΩ ±1% 125mW",
    },
}

lines = pcb_path.read_text(encoding="utf-8").splitlines()

# Locate max ticket and map component cid <-> designator (only inside active PCB section)
max_ticket = 1
in_pcb_doc = False
parent_des = {}
comp_indices = {}
existing_child_attrs = {}  # (parentId, key) -> line_idx

for idx, line in enumerate(lines):
    if "||" not in line:
        continue
    last = line.split("|||")[-1]
    if "||" not in last:
        continue
    h_s, b_s = last.split("||", 1)
    bs = b_s.rstrip("|").strip()
    h = json.loads(h_s)
    t = h.get("type")
    if "ticket" in h and isinstance(h["ticket"], int):
        max_ticket = max(max_ticket, h["ticket"])
    if t == "DOCHEAD":
        if bs and bs != "null":
            doc_b = json.loads(bs)
            in_pcb_doc = (doc_b.get("docType") == "PCB")
        continue
    if not in_pcb_doc or not bs or bs == "null":
        continue
    b = json.loads(bs)
    if t == "COMPONENT":
        comp_indices[h["id"]] = idx
    elif t == "ATTR":
        pid = b.get("parentId")
        key = b.get("key")
        if pid:
            existing_child_attrs[(pid, key)] = idx
            if key == "Designator":
                parent_des[pid] = b.get("value")

des_to_cid = {des: cid for cid, des in parent_des.items() if des in UPDATES}
assert set(des_to_cid.keys()) == set(UPDATES.keys()), f"Missing designators: {set(UPDATES) - set(des_to_cid)}"

# 1. Update COMPONENT.attrs and any existing child ATTR lines
extra_inserts = {}  # after_line_idx -> list[str]
for des, upd in sorted(UPDATES.items()):
    cid = des_to_cid[des]
    cidx = comp_indices[cid]
    # Update COMPONENT line
    c_line = lines[cidx]
    h_s, b_s = c_line.split("||", 1)
    ch = json.loads(h_s)
    cb = json.loads(b_s.rstrip("|").strip())
    cattrs = cb.setdefault("attrs", {})
    for k, v in upd.items():
        if k == "Name" and cattrs.get("Name") == "={Value}":
            # Keep Name='={Value}' if schematic/component uses Value binding, unless explicitly overriding old hardcoded Name
            pass
        cattrs[k] = v
    max_ticket += 1
    ch["ticket"] = max_ticket
    lines[cidx] = f"{json.dumps(ch, ensure_ascii=False, separators=(',', ':'))}||{json.dumps(cb, ensure_ascii=False, separators=(',', ':'))}|"

    # Update or create child ATTR lines for Value, Supplier Part, Manufacturer Part, Manufacturer, LCSC Part Name (and Name if in upd)
    insert_anchor = existing_child_attrs.get((cid, "Device"), existing_child_attrs.get((cid, "Designator"), cidx))
    comp_angle = cb.get("angle", 0)
    for k, v in upd.items():
        if k == "Name" and (cid, "Name") in existing_child_attrs:
            # Keep existing Name ATTR if it is '={Value}'
            aidx = existing_child_attrs[(cid, "Name")]
            ah_s, ab_s = lines[aidx].split("||", 1)
            ab = json.loads(ab_s.rstrip("|").strip())
            if ab.get("value") == "={Value}":
                continue
        if (cid, k) in existing_child_attrs:
            aidx = existing_child_attrs[(cid, k)]
            ah_s, ab_s = lines[aidx].split("||", 1)
            ah = json.loads(ah_s)
            ab = json.loads(ab_s.rstrip("|").strip())
            ab["value"] = v
            max_ticket += 1
            ah["ticket"] = max_ticket
            lines[aidx] = f"{json.dumps(ah, ensure_ascii=False, separators=(',', ':'))}||{json.dumps(ab, ensure_ascii=False, separators=(',', ':'))}|"
        else:
            max_ticket += 1
            new_id = cid + "b2" + uuid.uuid4().hex[:6]
            ah = {"type": "ATTR", "ticket": max_ticket, "id": new_id}
            ab = {
                "partitionId": "",
                "groupID": 0,
                "parentId": cid,
                "layerId": 4,
                "x": None,
                "y": None,
                "key": k,
                "value": v,
                "keyVisible": False,
                "valueVisible": False,
                "fontFamily": "default",
                "fontSize": 45,
                "strokeWidth": 6,
                "bold": 0,
                "italic": 0,
                "origin": "LEFT_BOTTOM",
                "angle": comp_angle,
                "reverse": False,
                "expansion": 0,
                "mirror": False,
                "locked": False,
                "zIndex": -1,
                "specialColor": None,
            }
            new_line = f"{json.dumps(ah, ensure_ascii=False, separators=(',', ':'))}||{json.dumps(ab, ensure_ascii=False, separators=(',', ':'))}|"
            extra_inserts.setdefault(insert_anchor, []).append(new_line)

# Reassemble preserving original order + inserted ATTR lines
out_lines = []
for idx, line in enumerate(lines):
    out_lines.append(line)
    if idx in extra_inserts:
        out_lines.extend(extra_inserts[idx])

pcb_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
print(f"Updated {len(UPDATES)} components, inserted {sum(len(v) for v in extra_inserts.values())} hidden ATTR lines.")
