import base64
import json
import os
import sys

if len(sys.argv) < 3:
    print("Usage: decode_sch_png.py <json_output_path> <out_png_path>")
    sys.exit(1)

src_path = sys.argv[1]
out_path = sys.argv[2]

with open(src_path, "r", encoding="utf-8") as f:
    payload = json.load(f)

data = payload.get("data", payload)
b64 = data["base64"]
raw = base64.b64decode(b64)

os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, "wb") as f:
    f.write(raw)

print(f"Wrote {out_path} ({len(raw)} bytes, page={data.get('pageName')})")
