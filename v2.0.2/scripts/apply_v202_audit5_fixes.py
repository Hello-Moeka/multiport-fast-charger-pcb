"""Apply v2.0.2 Fifth-Audit fixes to PCB2.epcb2:
1. [P1-1] Align VSON-CLIP-8_L5.0-W6.0-P1.27-BL (Q101..Q602) TopPasteMask (layerId=7) FILL e29 bottom Y from -73.228 to -49.213 mil to match shrunk Drain PAD 8.
2. [P2-1] Add 5 rectilinear (0/90 deg) L1_TOP GND balance copper pours anchored to existing tented GND vias with >=0.65mm clearance from all GTS pads and non-via GTL copper.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2")
PCB_PATH = ROOT / "project" / "六口快充模块_v2" / "pcb" / "PCB2.epcb2"
SUMMARY_OUT = ROOT / "scripts" / "apply_v202_audit5_fixes_summary.json"

POUR_SPECS = [
    (
        "v202a5_l1bal_bot",
        "L1_GND_BAL_BOT",
        [[3562.992, 157.48, "L", 3562.992, 19.689, 807.087, 19.689, 807.087, 157.48, 2118.11, 157.48, 2118.11, 326.772, 2736.22, 326.772, 2736.22, 157.48, 3000.0, 157.48, 3000.0, 228.346, 3385.827, 228.346, 3385.827, 157.48, 3562.992, 157.48]],
    ),
    (
        "v202a5_l1bal_topr",
        "L1_GND_BAL_TOPR",
        [[3602.362, 3763.78, "L", 3602.362, 3917.319, 2964.567, 3917.319, 2964.567, 3763.78, 3602.362, 3763.78]],
    ),
    (
        "v202a5_l1bal_topl",
        "L1_GND_BAL_TOPL",
        [[740.157, 3799.213, "L", 740.157, 3917.319, 346.457, 3917.319, 346.457, 3799.213, 740.157, 3799.213]],
    ),
    (
        "v202a5_l1bal_lftu",
        "L1_GND_BAL_LFTU",
        [[236.22, 2893.701, "L", 236.22, 3590.551, 19.689, 3590.551, 19.689, 2893.701, 236.22, 2893.701]],
    ),
    (
        "v202a5_l1bal_lftl",
        "L1_GND_BAL_LFTL",
        [[283.465, 1102.362, "L", 283.465, 1594.488, 19.689, 1594.488, 19.689, 1102.362, 283.465, 1102.362]],
    ),
]


def make_pour_rec(ticket: int, pid: str, pname: str, ppath: list) -> str:
    meta = {"type": "POUR", "ticket": ticket, "id": pid}
    body = {
        "partitionId": "",
        "groupId": 0,
        "netName": "GND",
        "layerId": 1,
        "width": 0.2,
        "name": pname,
        "order": 2,
        "path": ppath,
        "pourType": {"pourType": "SOLID", "fineness": 8},
        "keepIsland": False,
        "locked": False,
        "zIndex": -1,
    }
    return json.dumps(meta, ensure_ascii=False, separators=(",", ":")) + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|\n"


def main() -> None:
    raw_lines = PCB_PATH.read_text(encoding="utf-8").splitlines(keepends=True)
    last_dh = max(i for i, l in enumerate(raw_lines) if '"DOCHEAD"' in l)

    max_ticket = 0
    existing_ids = set()
    for idx in range(last_dh, len(raw_lines)):
        s = raw_lines[idx].strip()
        if not s.startswith("{") or "||" not in s:
            continue
        ms, _ = s.split("||", 1)
        m = json.loads(ms)
        max_ticket = max(max_ticket, int(m.get("ticket", 0)))
        if m.get("id"):
            existing_ids.add(m["id"])

    cur_dt = None
    cur_title = None
    vson_paste_fixed = 0
    out_lines: list[str] = []
    inserted = False

    for idx, raw in enumerate(raw_lines):
        s = raw.strip()
        if not s.startswith("{") or "||" not in s:
            out_lines.append(raw)
            continue
        ms, bs = s.split("||", 1)
        bs_clean = bs.rstrip("|")
        m = json.loads(ms)
        t = m.get("type")
        mid = m.get("id")

        if not bs_clean:
            out_lines.append(raw)
            continue
        b = json.loads(bs_clean)

        if t == "DOCHEAD":
            cur_dt = b.get("docType")
            cur_title = None
            out_lines.append(raw)
            continue

        if t == "META" and cur_dt == "FOOTPRINT":
            cur_title = b.get("title")
            out_lines.append(raw)
            continue

        if idx < last_dh and cur_dt == "FOOTPRINT" and cur_title == "VSON-CLIP-8_L5.0-W6.0-P1.27-BL":
            if t == "FILL" and mid == "e29" and b.get("layerId") == 7:
                path0 = b["path"][0]
                replaced_cnt = 0
                new_path0 = []
                for v in path0:
                    if isinstance(v, (int, float)) and abs(v - (-73.228)) < 1e-3:
                        new_path0.append(-49.213)
                        replaced_cnt += 1
                    else:
                        new_path0.append(v)
                assert replaced_cnt == 2, f"Expected 2 occurrences of -73.228 in e29, got {replaced_cnt}"
                b["path"][0] = new_path0
                vson_paste_fixed += 1
                out_lines.append(ms + "||" + json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "|\n")
                continue

        out_lines.append(raw)

        if idx >= last_dh and t == "POUR" and mid == "v202f3_pour_0109" and not inserted:
            for offset, (pid, pname, ppath) in enumerate(POUR_SPECS, start=1):
                if pid in existing_ids:
                    raise RuntimeError(f"POUR id {pid} already exists!")
                out_lines.append(make_pour_rec(max_ticket + offset, pid, pname, ppath))
            inserted = True

    assert vson_paste_fixed == 1, f"Expected vson_paste_fixed==1, got {vson_paste_fixed}"
    assert inserted, "Could not find insertion anchor v202f3_pour_0109!"

    PCB_PATH.write_text("".join(out_lines), encoding="utf-8")
    summary = {
        "vson_clip8_paste_fill_e29_fixed": vson_paste_fixed,
        "l1_gnd_balance_pours_added": len(POUR_SPECS),
        "added_pour_ids": [p[0] for p in POUR_SPECS],
        "ticket_start": max_ticket + 1,
        "ticket_end": max_ticket + len(POUR_SPECS),
    }
    SUMMARY_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
