from pathlib import Path
p=Path('design');s=(p/'plan_joint_sw_gate_return.py').read_text(encoding='utf-8');start=s.index('standard_vias=True')
head='''import json,math,heapq,sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString,Point
from shapely import union_all,contains_xy
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
positions=read('pads_after_sampling_cap_placement.json')['result']
obstacles,state=load('copper_a_separate_ground_exits.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json')
repair_mode=False;rotated=True
'''
s=head+s[start:];s=s.replace("['SW_REF','SW_BST','HG','BST','LG']","['GATE']").replace("suffix='SW' if kind.startswith('SW_') else kind","suffix='GATE'")
start=s.index("  if kind=='SW_REF':");end=s.index('  (ic,start),(cap,end)=terminals',start)
s=s[:start]+"  terminals=[terminal(f'U{channel_index*100+1}',net),terminal(f'Q{channel_index*100+(3 if channel_index<=4 else 4)}',net,4)]\n"+s[end:]
s=s.replace("geom=union_all([o['shape'] for o in foreign if layer in o['layers']]).buffer(clearance+width/2)","geom=union_all([o['shape'].buffer((.254 if o['des']=='fill' else clearance)+width/2+.005) for o in foreign if layer in o['layers']])")
s=s.replace("via_geom=union_all([o['shape'] for o in foreign]).buffer(clearance+via_d/2)","via_geom=union_all([o['shape'].buffer((.254 if o['des']=='fill' else clearance)+via_d/2+.005) for o in foreign])")
s=s.replace("name='joint_sw_gate_'+('_'.join(order))+'.json'","name='six_output_gate_routes_proposal.json'")
(p/'plan_output_gate_routes.py').write_text(s,encoding='utf-8')
