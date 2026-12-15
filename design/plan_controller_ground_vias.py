import json,sys
import numpy as np
from shapely.geometry import Point
from shapely import union_all
from copper_geometry import load,p
objects,state=load('copper_after_six_hot_loop_regions.json');foreign=union_all([o['shape'] for o in objects if o['net']!='GND'])
if '--expanded-ground' in sys.argv:
 from shapely.geometry import Polygon
 proposal=json.loads((p/'hot_loop_copper_expanded_ground_proposal.json').read_text(encoding='utf-8'))
 assert not proposal['failures']
 objects=[o for o in objects if not (o['des']=='fill' and o['net']=='GND')]
 for r in proposal['plans']:
  if r['kind']=='GND':objects.append({'net':'GND','layers':[1],'shape':union_all([Polygon(v) for v in r['polygons_mm']]),'des':'fill'})
plans=[];fail=[]
for idx in range(1,7):
 port=('C'+str(idx)) if idx<5 else ('A'+str(idx-4))
 ep=next(o for o in objects if o['des']==f'U{idx*100+1}' and o.get('number')==('33' if idx<5 else '29'))
 cx,cy=ep['center'];thermal=[]
 for dx in [-.8,0,.8]:
  for dy in [-.8,0,.8]:
   x,y=cx+dx,cy+dy;via=Point(x,y).buffer(.3,quad_segs=64)
   if not ep['shape'].covers(via) or via.distance(foreign)<.18:fail.append([port,'thermal clearance',x,y]);continue
   thermal.append([x,y])
 input_gnd=next(o for o in objects if o['des']==f'C{idx*100+3}' and o['net']=='GND')
 qlow=[o for o in objects if o['des']==f'Q{idx*100+2}' and o['net']=='GND']
 local=union_all([o['shape'] for o in objects if o['des']=='fill' and o['net']=='GND' and o['shape'].distance(input_gnd['shape'])<.01])
 sx,sy=qlow[0]['center'];sites=[]
 for x in np.arange(local.bounds[0]+.3,local.bounds[2]-.299,.65):
  for y in np.arange(local.bounds[1]+.3,local.bounds[3]-.299,.65):
   via=Point(x,y).buffer(.3,quad_segs=64)
   if local.covers(via) and via.distance(foreign)>=.18:
    # Avoid drilling through exposed SMD terminal lands for nonthermal vias.
    own_terminals=union_all([o['shape'] for o in objects if o['net']=='GND' and o['des'].startswith(('C','Q','RT')) and any(layer in o['layers'] for layer in [1,2])])
    if via.distance(own_terminals)<.05:continue
    sites.append([float(x),float(y)])
 sites.sort(key=lambda xy:Point(xy).distance(Point(sx,sy)))
 selected=sites[:8]
 if len(selected)<8:fail.append([port,'only',len(selected),'power ground via sites'])
 plans.append({'port':port,'thermal':thermal,'power_ground':selected,'diameter_mm':.6,'drill_mm':.3,'bottom_mask_expansion_mm':-.35})
out={'status':'offline ground-via proposal, native DRC required','plans':plans,'failures':fail,'limitations':['Thermal vias beneath QFN are bottom-tented, not resin filled; inspect solder wicking after hotplate assembly','Via quantity and copper temperature still need actual load/thermal qualification']}
(p/'controller_ground_via_proposal.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('Ground vias',sum(len(r['thermal'])+len(r['power_ground']) for r in plans),'failures',fail)
for r in plans:
 code="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const plan=PAYLOAD;const created=[];const existing=await eda.pcb_PrimitiveVia.getAll('GND');
for(const [x,y] of [...plan.thermal,...plan.power_ground]){if(existing.some(v=>Math.hypot(v.getState_X()*.0254-x,v.getState_Y()*.0254-y)<.003))continue;const v=await eda.pcb_PrimitiveVia.create('GND',x/.0254,y/.0254,plan.drill_mm/.0254,plan.diameter_mm/.0254,undefined,null,{bottomSolderMask:plan.bottom_mask_expansion_mm/.0254},false);if(!v)throw Error('Ground via failed');created.push({id:v.getState_PrimitiveId(),x,y,mask:v.getState_SolderMaskExpansion()});}await eda.pcb_Document.save();return {created};""".replace('PAYLOAD',json.dumps(r))
 (p/f'apply_controller_ground_vias_{r["port"]}.js').write_text(code,encoding='utf-8')
