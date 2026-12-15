import json,math
from pathlib import Path
from shapely.geometry import Point,LineString,box
from shapely import union_all
from shapely.prepared import prep
from copper_geometry import load
p=Path('design');o,state=load('copper_four_c_vout_transition.json','pcb_four_c_vout_transition.json','pads_four_c_vout_transition.json');rows=[]
for b in [100,200,300,400]:
 net=f'C{b//100}_VOUT';top=next(q for q in o if q['des']==f'C{b+9}' and q.get('number')=='1');back=next(q for q in o if q['des']==f'C{b+14}' and q.get('number')=='1');a=back['center'];candidates=[];window=box(a[0]-4,a[1]-4,a[0]+4,a[1]+4);near=[q for q in o if q['shape'].intersects(window)]
 forbidden=prep(union_all([q['shape'].buffer(.25) for q in near if q.get('number') and len(q['layers'])==1]+[q['shape'].buffer(.25+(.264 if q['des']=='fill' else .18)) for q in near if q['net']!=net]+[Point(v['x']*.0254,v['y']*.0254).buffer(.61) for v in state['vias']]))
 lineblocks={l:prep(union_all([q['shape'].buffer(.125+(.264 if q['des']=='fill' else .18)) for q in near if q['net']!=net and l in q['layers']])) for l in [1,2]}
 for ix in range(-30,31):
  for iy in range(-30,31):
   xy=[round(a[0]+ix*.1,5),round(a[1]+iy*.1,5)];via=Point(xy).buffer(.25);drill=Point(xy).buffer(.15)
   if forbidden.intersects(Point(xy)):continue
   shapes=[(via,[1,2,15,16,17,18],'via'),(LineString([top['center'],xy]).buffer(.125),[1],'trace'),(LineString([back['center'],xy]).buffer(.125),[2],'trace')]
   if lineblocks[1].intersects(LineString([top['center'],xy])) or lineblocks[2].intersects(LineString([back['center'],xy])):continue
   candidates.append({'net':net,'xy':xy,'top_points':[top['center'],xy],'back_points':[back['center'],xy],'cost_mm':math.dist(top['center'],xy)+math.dist(back['center'],xy)})
 candidates.sort(key=lambda q:q['cost_mm']);rows.append({'net':net,'candidates':candidates[:5]})
(p/'c_output_cap_via_candidates.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print([(q['net'],q['candidates'][:1]) for q in rows])
