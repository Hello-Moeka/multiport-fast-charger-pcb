import json
from pathlib import Path
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design');o,s=load('copper_pre_output_before.json','pcb_four_c_sense_complete.json','pads_four_c_sense_complete.json');rows=[]
for b in [100,200,300,400]:
 net=f'C{b//100}_VOUT';rp=next(q for q in o if q['des']==f'R{b+1}' and q.get('number')=='1');dx=31.30042 if b in [200,400] else 0;dy=34.24936 if b>=300 else 0;pts=[rp['center'],[20.4+dx,39.6+dy]];g=LineString(pts).buffer(1.25,quad_segs=32);bad=[]
 for q in o:
  if q['net']!=net and 2 in q['layers'] and g.buffer(.00254).distance(q['shape'])<.254:bad.append([q['net'],q['des'],q.get('id',q.get('number')),g.distance(q['shape'])])
 rows.append({'net':net,'start_pad':f'R{b+1}.1','points':pts,'polygon_mm':list(g.exterior.coords),'width_mm':2.5,'conflicts':bad});print(net,'back current link conflicts',bad)
(p/'c_vout_power_link_probe.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
