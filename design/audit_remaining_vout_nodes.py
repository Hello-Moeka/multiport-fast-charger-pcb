import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');o,state=load('copper_four_c_vout_transition.json','pcb_four_c_vout_transition.json','pads_four_c_vout_transition.json');reports=[];missing=[]
src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
for port in ['C1','C2','C3','C4','A1','A2']:
 b=int(port[1])*100 if port[0]=='C' else (int(port[1])+4)*100
 for suffix in ['VOUT','CSN' if b<500 else 'CSNA']:
  net=port+'_'+suffix;root=f'R{b+1}.{1 if suffix=="VOUT" else 2}'
  names=sorted({q['des']+'.'+q['number'] for q in o if q['net']==net and q.get('number')})
  for name in names:
   try:check(net,[root,name])
   except AssertionError as e:missing.append({'net':net,'root':root,'pad':name,'error':str(e)})
(p/'remaining_vout_nodes.json').write_text(json.dumps({'connected':reports,'missing':missing},indent=2),encoding='utf-8');print('Missing',len(missing));print([(q['net'],q['pad']) for q in missing])
