import json,math
from pathlib import Path
from shapely import union_all
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design')
obs,state=load('copper_output_signal_ground.json','pcb_a_output_corrected_verified.json','pads_a_output_corrected_verified.json')
plans=[]
for i in (5,6):
 source=next(o['center'] for o in obs if o['des']==f'C{i}09' and o.get('number')=='2')
 start=[80.6,51.182459509461005+(i-5)*40.7]
 foreign=union_all([o['shape'] for o in obs if o['net']!='GND' and 18 in o['layers']])
 candidates=[]
 for v in state['vias']:
  if v['net']!='GND':continue
  end=[v['x']*.0254,v['y']*.0254];dist=math.dist(start,end)
  if dist<.5:continue
  path=LineString([start,end]).buffer(.3)
  if path.distance(foreign)>=.254:candidates.append((dist,end,v['id']))
 assert candidates
 dist,end,vid=min(candidates)
 plans.append({'port':f'A{i-4}','start':start,'end':end,'targetVia':vid,'width':.6,'layer':18})
(p/'a_output_ground_bridge_proposal.json').write_text(json.dumps(plans,indent=2))
print(plans)
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const created=[];"
for r in plans:
 code+=f"{{const l=await eda.pcb_PrimitiveLine.create('GND',18,{r['start'][0]/.0254},{r['start'][1]/.0254},{r['end'][0]/.0254},{r['end'][1]/.0254},{.6/.0254},false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}"
code+="for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_a_output_ground_bridges.js').write_text(code)
