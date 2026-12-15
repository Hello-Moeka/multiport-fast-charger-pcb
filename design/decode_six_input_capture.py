import json,base64
from pathlib import Path
p=Path('design');r=json.loads((p/'six_input_native_capture.json').read_text(encoding='utf-8'));assert r['success'];(p/'six_input_native_board.png').write_bytes(base64.b64decode(r['result']['base64']));print('Saved native PCB image')
