from pathlib import Path
from shapely import union_all
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');o,state=load('copper_pre_c_filter_joint.json','pcb_a_front_filter.json','pads_a_front_filter.json');reports=[];src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
for net in ['C1_COMP_RC','C2_COMP_RC','C3_COMP_RC','C4_COMP_RC','A1_COMP_RC','A2_COMP_RC','MAIN_BLEED_MID']:
 names=[q['des']+'.'+q['number'] for q in o if q['net']==net and q.get('number')]
 try:check(net,names);print(net,'pre-existing connected')
 except AssertionError as e:print(net,'previous state failed:',str(e))
