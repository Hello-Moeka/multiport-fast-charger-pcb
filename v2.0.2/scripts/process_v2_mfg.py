"""Verify exported Gerber ZIP (6 copper layers + PTH/NPTH drills) and format clean UTF-8-SIG CPL CSV excluding DNP TP101..TP405."""
import csv
import pathlib
import zipfile

OUT_DIR = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2.0.2\outputs")
GERBER_ZIP = OUT_DIR / "FastCharger_V2_6L_Gerber.zip"
RAW_CPL = OUT_DIR / "FastCharger_V2_CPL_raw.tsv"
CLEAN_CPL = OUT_DIR / "FastCharger_V2_CPL.csv"


def main():
    assert GERBER_ZIP.exists() and GERBER_ZIP.stat().st_size > 1000, f"Missing or empty {GERBER_ZIP}"
    with zipfile.ZipFile(GERBER_ZIP, "r") as zf:
        names = sorted(zf.namelist())
        print(f"Gerber ZIP entries ({len(names)}):", names)
        copper = [n for n in names if any(k in n for k in ("GTL", "GBL", "G1", "G2", "G3", "G4", "TopLayer", "BottomLayer", "InnerLayer"))]
        drills = [n for n in names if n.lower().endswith(".drl") or "drill" in n.lower()]
        print(f"  Copper layers ({len(copper)}): {copper}")
        print(f"  Drill files ({len(drills)}): {drills}")
        assert len(copper) >= 6, f"Expected >=6 copper layer files, got {copper}"
        assert len(drills) >= 2, f"Expected PTH + NPTH drill files, got {drills}"
        # Check 1.00mm PTH drill tool for TP101..TP405
        pth_text = ""
        for dn in drills:
            if "npth" not in dn.lower():
                pth_text += zf.read(dn).decode("utf-8", errors="ignore")
        has_1mm = ("C1.0" in pth_text) or ("C0.99" in pth_text) or ("C1.00" in pth_text) or ("C0.039" in pth_text)
        print(f"  PTH drill has ~1.00mm tool for TP headers: {has_1mm}")

    if RAW_CPL.exists():
        raw_bytes = RAW_CPL.read_bytes()
    else:
        assert CLEAN_CPL.exists(), f"Missing both {RAW_CPL} and {CLEAN_CPL}"
        raw_bytes = CLEAN_CPL.read_bytes()
    if raw_bytes.startswith(b"\xff\xfe"):
        text = raw_bytes.decode("utf-16le").lstrip("\ufeff")
    elif raw_bytes.startswith(b"\xef\xbb\xbf"):
        text = raw_bytes.decode("utf-8-sig").lstrip("\ufeff")
    else:
        text = raw_bytes.decode("utf-8", errors="replace").lstrip("\ufeff")

    # Load authoritative Manufacturer Part from FastCharger_V2_BOM.csv
    bom_mpn = {}
    bom_csv = OUT_DIR / "FastCharger_V2_BOM.csv"
    if bom_csv.exists():
        with bom_csv.open("r", encoding="utf-8-sig") as bfp:
            for brow in csv.DictReader(bfp):
                mpn = (brow.get("Manufacturer Part") or brow.get("Manufacturer_Part") or "").strip()
                for d in (brow.get("Designator") or "").split(","):
                    if d.strip() and mpn:
                        bom_mpn[d.strip()] = mpn

    delim = "\t" if "\t" in text.splitlines()[0] else ","
    rows = list(csv.reader(text.splitlines(), delimiter=delim))
    assert len(rows) >= 2, "Empty CPL file"
    hdr = rows[0]
    des_idx = next((i for i, h in enumerate(hdr) if "Designator" in h or "位号" in h), 0)
    dev_idx = next((i for i, h in enumerate(hdr) if h.strip() == "Device"), -1)
    ds_idx = next((i for i, h in enumerate(hdr) if h.strip() == "Datasheet"), -1)
    kept = [hdr]
    tp_removed = 0
    mpn_synced = 0
    for r in rows[1:]:
        if not r or not any(c.strip() for c in r):
            continue
        des = r[des_idx].strip().strip('"')
        if des.startswith("TP"):
            tp_removed += 1
            continue
        if dev_idx >= 0 and des in bom_mpn and r[dev_idx].strip() != bom_mpn[des]:
            r[dev_idx] = bom_mpn[des]
            if ds_idx >= 0:
                r[ds_idx] = ""
            mpn_synced += 1
        kept.append(r)

    with CLEAN_CPL.open("w", encoding="utf-8-sig", newline="") as fp:
        csv.writer(fp).writerows(kept)
    RAW_CPL.unlink(missing_ok=True)
    print(f"Wrote clean CPL CSV -> {CLEAN_CPL} ({len(kept)-1} soldered parts, excluded {tp_removed} DNP TP* holes, synced {mpn_synced} Device MPNs)")

    # Also filter DNP TP* holes and sync Device MPNs in FastCharger_V2_CPL.xlsx so CSV, XLSX, and BOM match 100%
    xlsx_path = OUT_DIR / "FastCharger_V2_CPL.xlsx"
    if xlsx_path.exists():
        import openpyxl
        wb = openpyxl.load_workbook(xlsx_path)
        ws = wb.active
        rows_to_del = []
        for r_idx in range(2, ws.max_row + 1):
            val = ws.cell(row=r_idx, column=des_idx + 1).value
            d_str = str(val).strip() if val is not None else ""
            if d_str.startswith("TP"):
                rows_to_del.append(r_idx)
            elif dev_idx >= 0 and d_str in bom_mpn:
                cur_dev = str(ws.cell(row=r_idx, column=dev_idx + 1).value or "").strip()
                if cur_dev != bom_mpn[d_str]:
                    ws.cell(row=r_idx, column=dev_idx + 1).value = bom_mpn[d_str]
                    if ds_idx >= 0:
                        ws.cell(row=r_idx, column=ds_idx + 1).value = ""
        for r_idx in reversed(rows_to_del):
            ws.delete_rows(r_idx, 1)
        wb.save(xlsx_path)
        print(f"Cleaned CPL XLSX -> {xlsx_path} ({ws.max_row - 1} soldered parts, removed {len(rows_to_del)} DNP TP* rows)")


if __name__ == "__main__":
    main()
