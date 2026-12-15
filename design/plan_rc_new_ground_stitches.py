import json,math,heapq
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Point,LineString
from shapely.prepared import prep
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_passive_rc_links.json','pcb_passive_rc_links.json','pads_passive_rc_links.json');src=(p/'plan_filter_cap_quiet_links.py').read_text(encoding='utf-8');fn=src[src.index('def path('):src.index('for item in candidates:')].replace('def path(a,z,net,objects):','def path(a,z,net,objects,w=.25):').replace(' w=.18;foreign=',' foreign=');exec(fn);rows=[];failures=[]
for b in [100,200,300,400]:
 source=next(q for q in o if q['des']==f'C{b+20}' and q.get('number')=='2');a=source['center'];forbid=prep(union_all([q['shape'].buffer(.25+(.264 if q['des']=='fill' else .185)) for q in o if q['net']!='GND']+[q['shape'].buffer(.25) for q in o if q.get('number') and len(q['layers'])==1]+[Point(v['x']*.0254,v['y']*.0254).buffer(.61) for v in state['vias']]));candidates=[]
 for ix in range(-30,31):
  for iy in range(-20,21):
   xy=[round(a[0]+ix*.2,5),round(a[1]+iy*.2,5)]
   if forbid.intersects(Point(xy)):continue
   candidates.append(xy)
 candidates.sort(key=lambda q:math.dist(a,q));r=None
 for xy in candidates[:60]:
  r=path(a,xy,'GND',o)
  if r is not None:break
 if r is None:failures.append(b);print(source['des'],'no stitch plan',len(candidates),flush=True);continue
 r['source_pad']=source['des']+'.2';r['xy']=xy;r['polygon_mm']=list(LineString(r['points']).buffer(.125,quad_segs=16).exterior.coords);rows.append(r);o+=[{'net':'GND','layers':[1,2,15,16,17,18],'des':'via','id':'proposed','shape':Point(xy).buffer(.25)},{'net':'GND','layers':[2],'des':'fill','id':'proposed','shape':LineString(r['points']).buffer(.12754)}];state['vias'].append({'id':'proposed','x':xy[0]/.0254,'y':xy[1]/.0254});print(source['des'],'stitch',xy,'path',round(r['length_mm'],2),'mm',flush=True)
(p/'rc_new_ground_stitch_proposal.json').write_text(json.dumps({'rows':rows,'failures':failures,'status':'OFFLINE_NOT_APPLIED'},indent=2),encoding='utf-8')
