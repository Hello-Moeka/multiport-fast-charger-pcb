from pathlib import Path
import json
from copper_geometry import load
from shapely import union_all
from shapely.geometry import Point
o,state=load('copper_four_c_sense_complete.json','pcb_four_c_sense_complete.json','pads_four_c_sense_complete.json');reports=[];s=Path('design/verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(s[s.index('def check('):s.index("check('MAIN_IN_RAW'")]);check('A1_GATE',['U501.23','Q504.4']);check('A2_GATE',['U601.23','Q604.4']);Path('design/a_output_gates_native_verified.json').write_text(json.dumps({'native_copper':'copper_four_c_sense_complete.json','verified':reports},indent=2),encoding='utf-8');print('Both A output MOS gates verified connected')
