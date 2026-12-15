import json,math
from pathlib import Path
from shapely import affinity
from shapely.geometry import Point,LineString
from copper_geometry import load
p=Path('design');o,s=load('copper_vin_joint_before.json','pcb_a_vbus_controller.json','pads_a_vbus_controller.json');cs={c['des']:c for c in json.loads((p/'pcb_a_vbus_controller.json').read_text(encoding='utf-8'))['result']['components']};out=[]
for b in [500,600]:
 net=f'A{b//100-4}_VIN';port=net.split('_')[0];cap=f'C{b+12}';c=cs[cap];old=[c['x']*.0254,c['y']*.0254];delta=40.69842 if b==600 else 0
 oldswvia=min([v for v in s['vias'] if v['net']==port+'_SW'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],[73.725,39.6+delta]));assert math.dist([oldswvia['x']*.0254,oldswvia['y']*.0254],[73.725,39.6+delta])<.01
 rem=[oldswvia['id']]
 for l in s['lines']:
  xy=[[l['x1']*.0254,l['y1']*.0254],[l['x2']*.0254,l['y2']*.0254]]
  if l['net']==port+'_SW' and any(math.dist(pt,[oldswvia['x']*.0254,oldswvia['y']*.0254])<.01 for pt in xy):rem.append(l['id'])
  if l['net']==port+'_BST' and l['layer']==2 and any(math.dist(pt,[old[0],old[1]+.99949])<.02 for pt in xy):rem.append(l['id'])
 base=[q for q in o if q['des']!=cap and q.get('id') not in rem];pin=next(q for q in o if q['des']==f'U{b+1}' and q.get('number')=='19');vinxy=[73.55,39.6+delta];path=[pin['center'],[74.05,40.29964+delta],vinxy]
 bad=[]
 for g,layers,kind in [(Point(vinxy).buffer(.25),[1,2,15,16,17,18],'VINvia'),(LineString(path).buffer(.08),[1],'VINstub')]:
  for q in base:
   if q['net']!=net and set(q['layers'])&set(layers) and g.distance(q['shape'])<(.254 if q['des']=='fill' else .18)-1e-5:bad.append([kind,q['des'],q.get('id',q.get('number')),q['net'],g.distance(q['shape'])])
 print(port,'VIN conflicts',bad);rank=[]
 nearby=[t for t in base if 2 in t['layers'] and t['shape'].distance(Point(old))<9]
 for angle in [0,90,180,270]:
  for x,y in [(x*.25,y*.25) for x in range(280,307) for y in range(142,177)]:
   new=[x,y+delta];caps=[dict(q,shape=affinity.translate(affinity.rotate(q['shape'],angle-c['rotation'],origin=old),xoff=new[0]-old[0],yoff=new[1]-old[1])) for q in o if q['des']==cap];fail=[]
   for q in caps:
    if q['net']!=net and q['shape'].distance(Point(vinxy).buffer(.25))<.18:fail.append('VINvia')
    for t in nearby:
     if q['net']!=t['net'] and set(q['layers'])&set(t['layers']) and q['shape'].distance(t['shape'])<(.254 if t['des']=='fill' else .1524)-1e-5:fail.append([t['des'],t.get('id',t.get('number'))])
   if not fail:rank.append({'xy':new,'rotation':angle,'move_mm':math.dist(new,old)})
 rank.sort(key=lambda v:v['move_mm'])
 out.append({'port':port,'cap':cap,'cap_id':c['id'],'old_xy':old,'remove':rem,'vin_via':vinxy,'vin_path':path,'vin_conflicts':bad,'cap_candidates':rank});print(port,'cap candidates',rank[:12])
(p/'a_bootstrap_vin_joint_candidates.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
