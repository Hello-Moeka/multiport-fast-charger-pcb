import json,math
from pathlib import Path
from shapely.geometry import box,Point
from shapely import affinity,union_all
from copper_geometry import load
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
components=read('pcb_rotated_usb_verified_read.json')['result']['components'];env=read('electrical_geometry_audit.json')['footprint_envelopes'];objects,state=load('copper_before_sw_power.json')
def body(c,x=None,y=None):
 b=env[c['footprint']['uuid']]['bounds_mm'];x=c['x']*.0254 if x is None else x;y=c['y']*.0254 if y is None else y
 return affinity.translate(affinity.rotate(box(*b),c['rotation'],origin=(0,0)),x,y)
rows=[]
for i in range(1,5):
 c=next(c for c in components if c['des']==f'R{i*100+4}');x=c['x']*.0254;y=c['y']*.0254
 obstacles=union_all([body(z).buffer(.25) for z in components if z['layer']==2 and z['des']!=c['des']]+[o['shape'].buffer(.25) for o in objects if o['des']=='via' or (o.get('number') and len(o['layers'])>1) or (o.get('number') and o['des'].startswith(('Q','U')) and o['shape'].area>4)] +[o['shape'].buffer(.18) for o in objects if o['des']=='track' and 2 in o['layers']])
 candidates=[]
 for dx in [v*.5 for v in range(-12,17)]:
  for dy in [v*.5 for v in range(-16,9)]:
   xx=x+dx;yy=y+dy
   if -2<dx<3 and -2<dy<6:continue
   q=body(c,xx,yy)
   if q.bounds[0]<.5 or q.bounds[1]<.5 or q.bounds[2]>97.5 or q.bounds[3]>95.5:continue
   if not q.intersects(obstacles):candidates.append((math.hypot(xx-(x+6),yy-y),xx,yy))
 if not candidates:raise ValueError(c['des'])
 _,xx,yy=min(candidates);rows.append({'id':c['id'],'des':c['des'],'x_mm':xx,'y_mm':yy,'old_mm':[x,y],'rotation':c['rotation']})
print(json.dumps(rows,indent=2));(p/'sw_via_clearance_resistor_relocation.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(rows)+";const moved=[];for(const q of plan){let c=await eda.pcb_PrimitiveComponent.get(q.id);if(!c||c.getState_Designator()!==q.des)throw Error('Identity mismatch');c=c.toAsync();c.setState_X(q.x_mm/.0254);c.setState_Y(q.y_mm/.0254);await c.done();await new Promise(r=>setTimeout(r,220));moved.push(q.des);}await eda.pcb_Document.save();return {moved};"
(p/'apply_sw_via_resistor_clearance.js').write_text(code,encoding='utf-8')
