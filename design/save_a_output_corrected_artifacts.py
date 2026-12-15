import json,base64
from pathlib import Path
p=Path('design');r=json.loads((p/'a_output_corrected_checkpoint_export.json').read_text(encoding='utf-8'))['result'];b=base64.b64decode(r['base64']);(p/'six_port_98x96_a_output_corrected.epro2').write_bytes(b);print('checkpoint bytes',len(b));r=json.loads((p/'a_output_corrected_native_capture.json').read_text(encoding='utf-8'))['result'];(p/'a_output_corrected_native_board.png').write_bytes(base64.b64decode(r['base64']))
