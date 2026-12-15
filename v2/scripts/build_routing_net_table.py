import collections
import json
import pathlib

IN_PINS = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")
OUT_NETS = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_routing_nets.json")


def classify_net(net: str) -> str:
    if net == "GND":
        return "GND"
    if net in ("MAIN_IN_RAW", "BUS_32V_FUSED", "FAN_12V") or net.endswith(("_VIN", "_VOUT", "_VBUS", "_CSN", "_CSNA")):
        return "Power_Bus"
    if net == "AUX_SW" or net.endswith(("_SW", "_BST", "_AUX_BST", "_HG1", "_HG2", "_LG1", "_LG2", "_HG", "_LG", "_GATE")):
        return "SW_Gate_Bootstrap"
    if net.endswith(("_DP", "_DM", "_DP1", "_DP2", "_DM1", "_DM2", "_DN1", "_DN2", "_CC1", "_CC2", "_CONN_DP", "_CONN_DM", "_USB_DP", "_USB_DM")):
        return "USB_Diff_CC"
    return "Control_Analog"


def main():
    pins_by_comp = json.loads(IN_PINS.read_text(encoding="utf-8"))
    nets = collections.defaultdict(list)
    for des, cinfo in sorted(pins_by_comp.items()):
        for p in cinfo["pins"]:
            net = p.get("net", "")
            if not net:
                continue
            nets[net].append({
                "des": des,
                "pin": p["num"],
                "x_mm": p["x_mm"],
                "y_mm": p["y_mm"],
                "layer": p["layer"],
            })

    out = {}
    cat_stats = collections.defaultdict(lambda: {"nets": 0, "pins": 0})
    for net, plist in sorted(nets.items()):
        cat = classify_net(net)
        xs = [pt["x_mm"] for pt in plist]
        ys = [pt["y_mm"] for pt in plist]
        out[net] = {
            "category": cat,
            "pin_count": len(plist),
            "bbox_mm": [round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3)],
            "pins": plist,
        }
        cat_stats[cat]["nets"] += 1
        cat_stats[cat]["pins"] += len(plist)

    OUT_NETS.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "total_named_nets": len(out),
        "total_connected_pins": sum(v["pin_count"] for v in out.values()),
        "categories": dict(cat_stats),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
