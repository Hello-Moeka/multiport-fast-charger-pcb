#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Compact/slim JLCEDA Pro .esch2 files by replaying CRDT records per section:
- Keeps only the latest active record for each (type, id)
- Drops all dead '|||' tombstone records and superseded historical edits
- In SCH_PAGE sections, drops orphan ATTRs whose parentId is dead (if non-empty)
- Preserves all SYMBOL / DEVICE / FOOTPRINT / DOCHEAD sections intact
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def parse_line(ln: str):
    if "||" not in ln:
        return None, None, False
    hs, bs = ln.split("||", 1)
    has_bar = bs.endswith("|")
    body = bs[:-1] if has_bar else bs
    if not body.strip():
        return json.loads(hs), None, has_bar
    return json.loads(hs), json.loads(body), has_bar


def split_sections(lines: list[str]) -> list[list[str]]:
    secs, cur = [], []
    for ln in lines:
        if "||" in ln and '"type":"DOCHEAD"' in ln.split("||", 1)[0]:
            if cur:
                secs.append(cur)
            cur = [ln]
        else:
            cur.append(ln)
    if cur:
        secs.append(cur)
    return secs


def slim_esch2(src: Path, dst: Path | None = None, clear_sch_page: bool = False) -> dict:
    raw = src.read_text(encoding="utf-8")
    lines = raw.splitlines()
    secs = split_sections(lines)
    out_lines: list[str] = []
    stats = {"src_bytes": len(raw.encode("utf-8")), "src_lines": len(lines), "sections": len(secs)}

    for sec in secs:
        dochead_ln = sec[0]
        is_sch_page = '"docType":"SCH_PAGE"' in dochead_ln
        out_lines.append(dochead_ln)

        # Replay records preserving latest active order
        active_order: list[tuple[str, str]] = []
        active_map: dict[tuple[str, str], tuple[str, dict, dict]] = {}
        raw_pass: list[str] = []

        for ln in sec[1:]:
            if not ln.strip():
                continue
            hdr, pay, _ = parse_line(ln)
            if hdr is None:
                raw_pass.append(ln)
                continue
            k = (hdr.get("type", ""), hdr.get("id", ""))
            if pay is None:
                active_map.pop(k, None)
            else:
                if k not in active_map:
                    active_order.append(k)
                active_map[k] = (ln, hdr, pay)

        if is_sch_page:
            # Determine active primitive IDs for parentId integrity
            active_ids = {rid for (_, rid) in active_map.keys()}
            kept = []
            for k in active_order:
                if k not in active_map:
                    continue
                ln, hdr, pay = active_map[k]
                t = hdr.get("type", "")
                if clear_sch_page and t not in ("META", "CANVAS", "HEAD"):
                    continue
                if t == "ATTR":
                    pid = pay.get("parentId", "")
                    if pid and pid not in active_ids:
                        continue
                kept.append(ln)
            out_lines.extend(raw_pass)
            out_lines.extend(kept)
            stats["sch_page_before"] = len(sec)
            stats["sch_page_after"] = len(kept) + 1
        else:
            out_lines.extend(raw_pass)
            for k in active_order:
                if k in active_map:
                    out_lines.append(active_map[k][0])

    out_text = "\n".join(out_lines) + "\n"
    target = dst or src
    target.write_text(out_text, encoding="utf-8", newline="\n")
    stats["dst_bytes"] = len(out_text.encode("utf-8"))
    stats["dst_lines"] = len(out_lines)
    return stats


if __name__ == "__main__":
    clear_flag = "--clear-page" in sys.argv
    paths = [Path(a) for a in sys.argv[1:] if not a.startswith("--")]
    for p in paths:
        res = slim_esch2(p, p, clear_sch_page=clear_flag)
        print(p.name, json.dumps(res))
