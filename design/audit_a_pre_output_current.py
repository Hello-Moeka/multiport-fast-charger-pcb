import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');o,state=load('copper_four_c_vout_transition.json','pcb_four_c_vout_transition.json','pads_four_c_vout_transition.json');reports=[]
src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
for b in [500,600]:
 for net,names in [(f'A{b//100-4}_CSNA',[f'R{b+1}.2',f'Q{b+4}.8',f'C{b+22}.1']),(f'A{b//100-4}_VOUT',[f'L{b+1}.2',f'R{b+1}.1',f'C{b+6}.1',f'C{b+7}.1',f'C{b+8}.1'])]:
  try:check(net,names);print(net,'main current pads connected')
  except AssertionError as e:print(net,str(e))
(p/'a_pre_output_current_audit.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
