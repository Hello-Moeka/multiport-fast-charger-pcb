import json
import pathlib

SRC = pathlib.Path(r"C:\Users\Moeka\.gemini\antigravity\brain\c2290183-06e2-4423-97ee-f3321bfd0151\.system_generated\steps\1435\output.txt")
OUT = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\pcb_placed_pins.json")

obj = json.loads(SRC.read_text(encoding="utf-8"))
data = obj["data"]
OUT.write_text(json.dumps(data["placedPins"], ensure_ascii=False, indent=2), encoding="utf-8")

summary = {k: v for k, v in data.items() if k != "placedPins"}
print(json.dumps(summary, ensure_ascii=False, indent=2))
print("Saved pcb_placed_pins.json with", len(data["placedPins"]), "components")
