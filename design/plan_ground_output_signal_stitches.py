import json,math
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely import union_all
from copper_geometry import load
p=Path('design');objects,state=load('copper_output_ground_explicit_links.json','pcb_a_output_corrected_verified.json','pads_a_output_corrected_verified.json')
errors=json.loads((p/'drc_output_ground_fresh.json').read_text(encoding='utf-8'))['result']['errors']
g=next(n['list'] for c in errors for n in c['list'] if n['name']=='GND')
plans=[]
for e in g:
 if any(f'C{i}07_2' in e['obj1']['suffix'] for i in range(1,5)):continue
 target=[e['pos']['x']*.254,e['pos']['y']*.254];isvia=e['errorObjType']=='Via';layer=17 if isvia else e['explanation']['errData']['layerIds'][0]
 foreign=[o for o in objects if o['net']!='GND']
 obs=union_all([o['shape'] for o in foreign if layer in o['layers']]);allobs=union_all([o['shape'] for o in foreign]);fillobs=union_all([o['shape'] for o in foreign if o['des']=='fill']);own_smd=union_all([o['shape'] for o in objects if o['net']=='GND' and o.get('number') and len(o['layers'])==1 and o['des'].startswith(('C','R'))])
 candidates=[]
 for v in state['vias']:
  if v['net']!='GND' or v['id'] in e['objs']:continue
  dest=[v['x']*.0254,v['y']*.0254];dist=math.dist(target,dest)
  if .1<dist<5:candidates.append((dist,dest,False))
 if not isvia:
  for radius in [.5,.65,.8,1.,1.2,1.5,2.,2.5,3.,3.5,4.,4.5]:
   for a in range(0,360,10):
    dest=[target[0]+radius*math.cos(math.radians(a)),target[1]+radius*math.sin(math.radians(a))]
    shape=Point(dest).buffer(.3,quad_segs=64)
    if shape.distance(allobs)>=.18 and shape.distance(fillobs)>=.254 and shape.distance(own_smd)>=.1 and all(math.dist(dest,[v['x']*.0254,v['y']*.0254])>=.65 for v in state['vias']):candidates.append((radius+.3,dest,True))
 for _,dest,new in sorted(candidates,key=lambda x:x[0]):
  shape=LineString([target,dest]).buffer(.09)
  gap=shape.distance(obs)
  if gap<.18-1e-6:continue
  plans.append({'source':e['obj1']['suffix'],'layer':layer,'start':target,'end':dest,'newVia':new,'clearance':gap})
  if new:state['vias'].append({'id':f'planned-ground-{len(plans)}','net':'GND','x':dest[0]/.0254,'y':dest[1]/.0254})
  break
 else:print('NO PATH',e['obj1']['suffix'])
(p/'ground_output_signal_stitch_proposal.json').write_text(json.dumps(plans,indent=2),encoding='utf-8')
print(json.dumps(plans,indent=2))
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const created=[];\n"
for q in plans:
 x,y=q['end'];sx,sy=q['start']
 if q['newVia']:code+=f"{{const v=await eda.pcb_PrimitiveVia.create('GND',{x/.0254},{y/.0254},{.3/.0254},{.6/.0254},undefined,null,{{bottomSolderMask:{-.35/.0254}}},false);if(!v)throw Error('via');created.push(v.getState_PrimitiveId());}}\n"
 code+=f"{{const l=await eda.pcb_PrimitiveLine.create('GND',{q['layer']},{sx/.0254},{sy/.0254},{x/.0254},{y/.0254},{.18/.0254},false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}\n"
code+="for(const pour of await eda.pcb_PrimitivePour.getAll()){await pour.rebuildCopperRegion();}await eda.pcb_Document.save();return {created};"
(p/'apply_ground_output_signal_stitches.js').write_text(code,encoding='utf-8')

