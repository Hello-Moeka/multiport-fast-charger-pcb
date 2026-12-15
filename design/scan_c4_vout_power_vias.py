import json,math
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');o,s=load('copper_pre_output_before.json','pcb_four_c_sense_complete.json','pads_four_c_sense_complete.json');net='C4_VOUT';rp=next(q for q in o if q['des']=='R401' and q.get('number')=='1');lp=next(q for q in o if q['des']=='L401' and q.get('number')=='2');center=rp['center'];foreign=[q for q in o if q['net']!=net and q['shape'].distance(Point(center))<7];blocked=union_all([q['shape'].buffer(.3+(.254 if q['des']=='fill' else .16)+.008) for q in foreign]);good=[]
for x,y in [(x*.05,y*.05) for x in range(925,1071) for y in range(1270,1431)]:
 xy=[x,y];pt=Point(xy)
 if blocked.covers(pt) or pt.buffer(.3).distance(rp['shape'])<.1 or pt.buffer(.3).distance(lp['shape'])<.1:continue
 if any(math.dist(xy,[v['x']*.0254,v['y']*.0254])<.61 for v in s['vias']):continue
 good.append(xy)
good.sort(key=lambda xy:math.dist(xy,center));print('Qualified',len(good),'nearest',good[:30],flush=True);(p/'c4_vout_via_candidates.json').write_text(json.dumps({'net':net,'pad':center,'points':good},indent=2),encoding='utf-8')
