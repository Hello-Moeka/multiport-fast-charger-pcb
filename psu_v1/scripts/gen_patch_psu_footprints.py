#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Monotonic CRDT Footprint & Attribute Patcher for PCB2.epcb2:
Uses strictly higher CRDT tickets and explicit `|||` tombstones (never deleting historical CRDT
log lines) so JLCEDA Pro's live two-way `.eprj3` watcher merges every footprint & attribute update
directly into active editor memory and preserves them across `eda.pcb_Document.save()`.
"""
import copy
import json
import time
from pathlib import Path

EPCB = Path(r"e:\OpenCode\多口快充模块pcb设计\psu_v1\project\高压功率板_850W_v1\pcb\PCB2.epcb2")
MM_TO_MIL = 1.0 / 0.0254
PATCH_TICKET_BASE = 400000


def m(mm: float) -> float:
    return round(mm * MM_TO_MIL, 3)


def rect_path(hx_mm: float, hy_mm: float, cx_mm: float = 0.0, cy_mm: float = 0.0) -> list:
    x0, y0 = m(cx_mm - hx_mm), m(cy_mm - hy_mm)
    x1, y1 = m(cx_mm + hx_mm), m(cy_mm + hy_mm)
    return [x0, y0, "L", x1, y0, x1, y1, x0, y1, x0, y0]


def parse_line(ln: str):
    if "||" not in ln:
        return None, None, False
    hs, bs = ln.split("||", 1)
    has_bar = bs.endswith("|")
    body = bs[:-1] if has_bar else bs
    if not body.strip():
        return json.loads(hs), None, has_bar
    return json.loads(hs), json.loads(body), has_bar


def fmt_line(hdr: dict, pay: dict | None, has_bar: bool = True) -> str:
    h_s = json.dumps(hdr, ensure_ascii=False, separators=(",", ":"))
    if pay is None:
        return h_s + "|||"
    return h_s + "||" + json.dumps(pay, ensure_ascii=False, separators=(",", ":")) + ("|" if has_bar else "")


class TicketGen:
    def __init__(self, start: int = PATCH_TICKET_BASE):
        self.cur = start

    def next(self) -> int:
        self.cur += 1
        return self.cur


def touch_dochead(hdr: dict, pay: dict) -> str:
    pay = copy.deepcopy(pay)
    pay["updateTime"] = int(time.time() * 1000)
    return fmt_line(hdr, pay, True)


def tombstone(hdr: dict, tg: TicketGen) -> str:
    h = {"type": hdr["type"], "ticket": tg.next(), "id": hdr["id"]}
    return fmt_line(h, None, True)


def update_rec(hdr: dict, pay: dict, bar: bool, tg: TicketGen) -> str:
    h = copy.deepcopy(hdr)
    if "ticket" in h:
        h["ticket"] = tg.next()
    return fmt_line(h, pay, bar)


def split_sections(lines: list[str]) -> list[list[str]]:
    sections = []
    cur = []
    for ln in lines:
        if "||" in ln and '"type":"DOCHEAD"' in ln.split("||", 1)[0]:
            if cur:
                sections.append(cur)
            cur = [ln]
        else:
            cur.append(ln)
    if cur:
        sections.append(cur)
    return sections


def patch_j101(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 10.85, 2.45
    p_map = {"1": -8.40, "2": 0.0, "3": 8.40}
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "WIRE-SOLDER-AC-3P-P8.40-D2.2-P4.80"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and pay.get("layerId") in (3, 4):
            out.append(tombstone(hdr, tg))
        elif t == "POLY" and rid == "e1":
            pay["layerId"] = 3
            pay["width"] = 6
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e12":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4, 48):
            out.append(tombstone(hdr, tg))
        elif t == "PAD":
            num = str(pay.get("num", ""))
            if num in p_map:
                pay["centerX"] = m(p_map[num])
                pay["centerY"] = 0
            pay["hole"] = {"holeType": "ROUND", "width": m(2.2), "height": m(2.2)}
            pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(4.80), "height": m(4.80)}
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "ATTR" and pay.get("key") == "Footprint":
            pay["value"] = "WIRE-SOLDER-AC-3P-P8.40-D2.2-P4.80"
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    return out


def patch_j401(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 12.75, 2.85
    p_map = {"1": -9.90, "2": -3.70, "3": 3.70, "4": 9.90}
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "WIRE-SOLDER-DC-4P-P6.20-D3.0-P5.60"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and pay.get("layerId") in (3, 4):
            out.append(tombstone(hdr, tg))
        elif t == "POLY" and rid == "e6":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e7":
            pay["layerId"] = 3
            pay["width"] = 6
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4, 48):
            out.append(tombstone(hdr, tg))
        elif t == "PAD":
            num = str(pay.get("num", ""))
            if num in p_map:
                pay["centerX"] = m(p_map[num])
                pay["centerY"] = 0
            pay["hole"] = {"holeType": "ROUND", "width": m(3.0), "height": m(3.0)}
            pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(5.60), "height": m(5.60)}
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "ATTR" and pay.get("key") == "Footprint":
            pay["value"] = "WIRE-SOLDER-DC-4P-P6.20-D3.0-P5.60"
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    return out


def patch_l201_toroid(sec: list[str], tg: TicketGen) -> list[str]:
    """Patch L201 dedicated footprint (0352ba8ec3bb52a7) to TOROID-V-33.0x15.2mm (P=25.0mm, drill 2.0 / pad 3.8mm)."""
    out = []
    hx, hy = 16.50, 7.60
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "TOROID-V-33.0x15.2mm"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e1":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e7":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4, 48):
            out.append(tombstone(hdr, tg))
        elif t == "PAD":
            num = str(pay.get("num", ""))
            pay["centerX"] = m(-12.50 if num == "1" else 12.50)
            pay["centerY"] = 0
            pay["hole"] = {"holeType": "ROUND", "width": m(2.0), "height": m(2.0)}
            pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(3.80), "height": m(3.80)}
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and pay.get("layerId") in (49, 50):
            out.append(tombstone(hdr, tg))
        elif t == "ATTR" and pay.get("key") == "Footprint":
            pay["value"] = "TOROID-V-33.0x15.2mm"
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    return out


def patch_lf101(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 15.55, 13.05
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "POLY" and rid == "e6":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e31":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    return out


def patch_f101(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 11.8, 4.5
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "FILL" and pay.get("layerId") == 48:
            pay["path"] = [rect_path(hx, hy)]
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e8":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") in (3, 4):
            out.append(tombstone(hdr, tg))
        else:
            out.append(ln)
    return out


def patch_c201(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    r_mil = m(12.74)
    has_l48 = False
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "POLY" and rid == "e_c254_l48":
            continue
        if t == "POLY" and pay.get("layerId") == 48:
            pay["path"] = ["CIRCLE", 0, 0, r_mil]
            has_l48 = True
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and pay.get("layerId") == 3 and isinstance(pay.get("path"), list) and pay["path"][0] == "CIRCLE":
            if float(pay["path"][3]) > m(10.0):
                pay["path"] = ["CIRCLE", 0, 0, r_mil]
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    if not has_l48:
        out.append(
            fmt_line(
                {"type": "POLY", "ticket": tg.next(), "id": "e_c254_l48"},
                {"groupId": 0, "layerId": 48, "width": 2, "locked": False, "zIndex": 0, "netName": "", "polyType": "", "path": ["CIRCLE", 0, 0, r_mil]},
                True,
            )
        )
    return out


def patch_t601(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 10.05, 8.55
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "POLY" and rid == "e12":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e13":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid in ("e14", "e15"):
            out.append(tombstone(hdr, tg))
        elif t == "POLY" and rid == "e16":
            pay["path"] = ["CIRCLE", m(-7.5), m(-6.8), 6.0]
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    return out


def patch_t301(sec: list[str], tg: TicketGen) -> list[str]:
    out = []
    hx, hy = 17.55, 16.30
    power_pins = {"1", "5", "7", "9", "10", "12"}
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if t == "META":
            pay["title"] = "PQ3535-6+6-THT"
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e3":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e4":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid in ("e5", "e6"):
            out.append(tombstone(hdr, tg))
        elif t == "POLY" and rid == "e7":
            pay["path"] = ["CIRCLE", m(14.8), m(-13.9), 6.0]
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "PAD":
            num = str(pay.get("num", ""))
            sign = 1.0 if float(pay.get("centerX", 0)) > 0 else -1.0
            pay["centerX"] = m(13.75 * sign)
            if num in power_pins:
                pay["hole"] = {"holeType": "ROUND", "width": m(1.5), "height": m(1.5)}
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(2.7), "height": m(2.7)}
            elif num == "6":
                pay["hole"] = {"holeType": "ROUND", "width": m(1.1), "height": m(1.1)}
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(2.0), "height": m(2.0)}
            else:
                pay["hole"] = {"holeType": "ROUND", "width": m(0.9), "height": m(0.9)}
                pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(1.5), "height": m(1.5)}
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(ln)
    return out


def make_ind_section(base_sec: list[str], new_uid: str, title: str, hx: float, hy: float, pin_dx: float, drill_mm: float, pad_mm: float, tg: TicketGen) -> list[str]:
    out = []
    for ln in base_sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        hdr = copy.deepcopy(hdr)
        t, rid = hdr.get("type"), hdr.get("id")
        if t == "DOCHEAD":
            pay = copy.deepcopy(pay)
            pay["uuid"] = new_uid
            pay["updateTime"] = int(time.time() * 1000)
            out.append(fmt_line(hdr, pay, True))
            continue
        if pay is None:
            continue
        pay = copy.deepcopy(pay)
        if t == "META":
            pay["title"] = title
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and rid == "e1":
            pay["path"] = [["CIRCLE", m(-hx), m(-hy), 2.362]]
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and rid == "e2":
            pay["path"] = [["CIRCLE", m(pin_dx), 0, m(drill_mm * 0.5)]]
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "FILL" and rid == "e3":
            pay["path"] = [["CIRCLE", m(-pin_dx), 0, m(drill_mm * 0.5)]]
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e4":
            pay["layerId"] = 48
            pay["width"] = 2
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "POLY" and rid == "e5":
            pay["layerId"] = 3
            pay["width"] = 8
            pay["path"] = rect_path(hx, hy)
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "PAD" and rid in ("ie6", "ie7"):
            sign = -1.0 if rid == "ie6" else 1.0
            pay["centerX"] = m(pin_dx * sign)
            pay["centerY"] = 0
            pay["hole"] = {"holeType": "ROUND", "width": m(drill_mm), "height": m(drill_mm)}
            pay["defaultPad"] = {"padType": "ELLIPSE", "width": m(pad_mm), "height": m(pad_mm)}
            out.append(update_rec(hdr, pay, bar, tg))
        elif t == "ATTR" and pay.get("key") == "Footprint":
            pay["value"] = title
            out.append(update_rec(hdr, pay, bar, tg))
        else:
            out.append(fmt_line(hdr, pay, bar))
    return out


def ensure_smd_pad_envelope_l48(sec: list[str], tg: TicketGen) -> list[str]:
    has_tht = False
    has_smd = False
    title = ""
    pad_xs, pad_ys = [], []
    for ln in sec:
        hdr, pay, _ = parse_line(ln)
        if not pay:
            continue
        t = hdr.get("type")
        if t == "META":
            title = str(pay.get("title", ""))
        elif t == "PAD":
            flay = int(pay.get("layerId", 1))
            hole = pay.get("hole") or {}
            hw = float(hole.get("width", pay.get("holeDiameter", 0.0)) or 0.0)
            if flay == 12 or hw > 0.4:
                has_tht = True
            else:
                has_smd = True
                cx = float(pay.get("centerX", 0.0)) * 0.0254
                cy = float(pay.get("centerY", 0.0)) * 0.0254
                dp = pay.get("defaultPad") or {}
                pw = float(dp.get("width", 40.0)) * 0.0254 * 0.5
                ph = float(dp.get("height", 40.0)) * 0.0254 * 0.5
                ang = float(pay.get("padAngle", 0.0))
                if int(round(ang)) % 180 == 90:
                    pw, ph = ph, pw
                pad_xs.extend([cx - pw, cx + pw])
                pad_ys.extend([cy - ph, cy + ph])
    if has_tht or not has_smd or "SOP-4" in title or not pad_xs:
        return sec

    hx = max(abs(min(pad_xs)), abs(max(pad_xs))) + 0.08
    hy = max(abs(min(pad_ys)), abs(max(pad_ys))) + 0.08
    out = []
    patched = False
    for ln in sec:
        hdr, pay, bar = parse_line(ln)
        if hdr is None:
            out.append(ln)
            continue
        if hdr.get("type") == "DOCHEAD":
            out.append(touch_dochead(hdr, pay))
            continue
        if pay is None:
            out.append(ln)
            continue
        if hdr.get("type") == "POLY" and hdr.get("id") == "e_ipc_l48":
            continue
        if hdr.get("type") == "POLY" and pay.get("layerId") == 48 and not patched:
            pay["path"] = rect_path(hx, hy)
            patched = True
            out.append(update_rec(hdr, pay, bar, tg))
            continue
        out.append(fmt_line(hdr, pay, bar))
    if not patched:
        out.append(
            fmt_line(
                {"type": "POLY", "ticket": tg.next(), "id": "e_ipc_l48"},
                {"groupId": 0, "layerId": 48, "width": 2, "locked": False, "zIndex": 0, "netName": "", "polyType": "", "path": rect_path(hx, hy)},
                True,
            )
        )
    return out


def main():
    raw_text = EPCB.read_text(encoding="utf-8")
    had_nl = raw_text.endswith("\n")
    sections = split_sections(raw_text.splitlines())

    max_t = PATCH_TICKET_BASE
    for sec in sections:
        for ln in sec:
            hdr, _, _ = parse_line(ln)
            if hdr and isinstance(hdr.get("ticket"), int):
                max_t = max(max_t, hdr["ticket"])
    tg = TicketGen(max_t + 100)

    l201_uid = "459f185ee27eb370"
    pcb_idx = next(i for i, sec in enumerate(sections) if (parse_line(sec[0])[1] or {}).get("docType") == "PCB")
    des_by_parent = {}
    for ln in sections[pcb_idx]:
        hdr, pay, _ = parse_line(ln)
        if pay and hdr.get("type") == "ATTR" and pay.get("key") == "Designator":
            des_by_parent[pay.get("parentId")] = str(pay.get("value", "")).strip()

    l201_cid = next((cid for cid, d in des_by_parent.items() if d == "L201"), None)
    u601_cid = next((cid for cid, d in des_by_parent.items() if d == "U601"), None)
    assert l201_cid and u601_cid

    clean_sections = []
    for sec in sections:
        _, pay, _ = parse_line(sec[0])
        if pay and pay.get("docType") == "FOOTPRINT" and pay.get("uuid") == l201_uid:
            continue
        clean_sections.append(sec)

    new_sections = []
    for sec in clean_sections:
        _, pay, _ = parse_line(sec[0])
        if pay and pay.get("docType") == "FOOTPRINT":
            uid = pay.get("uuid")
            if uid == "c5acde5770896b53":
                new_sections.append(sec)
            elif uid == "a0e9ee73c6403391":
                new_sections.append(patch_j101(sec, tg))
            elif uid == "59288ccb9c6e236f":
                new_sections.append(patch_j401(sec, tg))
            elif uid == "630af065c53c3f47":
                new_sections.append(patch_lf101(sec, tg))
            elif uid == "8c78da35d69d4f3a":
                new_sections.append(patch_f101(sec, tg))
            elif uid == "ec0703e4c8fb8458":
                new_sections.append(patch_c201(sec, tg))
            elif uid == "32760a80e069b98d":
                new_sections.append(patch_t601(sec, tg))
            elif uid == "8955feeb5cd135ff":
                new_sections.append(patch_t301(sec, tg))
            elif uid == "0352ba8ec3bb52a7":
                new_sections.append(patch_l201_toroid(sec, tg))
            elif uid == "459f185ee27eb36f":
                new_sections.append(make_ind_section(sec, "459f185ee27eb36f", "PQ2620-V-25.5x18.2mm", 12.75, 9.10, 10.0, 1.8, 3.4, tg))
            else:
                new_sections.append(ensure_smd_pad_envelope_l48(sec, tg))
        elif pay and pay.get("docType") == "PCB":
            patched_pcb = []
            for ln in sec:
                h2, p2, bar2 = parse_line(ln)
                if h2 and h2.get("type") == "DOCHEAD":
                    patched_pcb.append(touch_dochead(h2, p2))
                elif p2 and h2.get("type") == "COMPONENT" and h2.get("id") == u601_cid:
                    p2["layerId"] = 2
                    patched_pcb.append(update_rec(h2, p2, bar2, tg))
                else:
                    patched_pcb.append(ln)
            new_sections.append(patched_pcb)
        else:
            new_sections.append(sec)

    dedup_sections = []
    for sec in new_sections:
        seen_tomb = set()
        dsec = []
        for ln in sec:
            hdr, pay, _ = parse_line(ln)
            if hdr and pay is None:
                tk = (hdr.get("type"), hdr.get("id"))
                if tk in seen_tomb:
                    continue
                seen_tomb.add(tk)
            dsec.append(ln)
        dedup_sections.append(dsec)

    flat = [ln for sec in dedup_sections for ln in sec]
    with open(EPCB, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(flat) + ("\n" if had_nl else ""))
    non_tomb_bytes = sum(len(ln.encode("utf-8")) + 1 for ln in flat if not ln.endswith("|||"))
    print(f"Patched PCB2.epcb2 with monotonic CRDT updates (tickets up to {tg.cur}), active non-tombstone={non_tomb_bytes/(1024*1024):.3f} MB")


if __name__ == "__main__":
    main()
