import json,math
from pathlib import Path
from shapely import union_all
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design');objects,state=load('copper_c_output_ground_repaired.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json');errors=json.loads((p/'drc_sampling_resume.json').read_text(encoding='utf-8'))['result']['errors'];g=next(n['list'] for c in errors for n in c['list'] if n['name']=='GND');excluded={x for e in g for x in e['objs']};plans=[]
for e in g:
 if e['errorObjType']!='Via':continue
 start=[e['pos']['x']*.254,e['pos']['y']*.254];candidates=[]
 for layer in (18,15,17):
  foreign=union_all([o['shape'] for o in objects if o['net']!='GND' and layer in o['layers']])
  for v in state['vias']:
   if v['net']!='GND' or v['id'] in excluded:continue
   end=[v['x']*.0254,v['y']*.0254];length=math.dist(start,end)
   if not .5<length<15:continue
   gap=LineString([start,end]).buffer(.15).distance(foreign)
   if gap>=.254:candidates.append((length,layer,end,gap,v['id']))
 assert candidates,(e['obj1']['suffix'],'no bridge')
 length,layer,end,gap,target=min(candidates);plans.append({'source':e['obj1']['suffix'],'start':start,'end':end,'layer':layer,'width':.3,'clearance':gap,'target':target})
(p/'c_sampling_island_bridge_proposal.json').write_text(json.dumps(plans,indent=2),encoding='utf-8');print(plans)
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plans="+json.dumps(plans)+";const created=[];for(const r of plans){const l=await eda.pcb_PrimitiveLine.create('GND',r.layer,r.start[0]/.0254,r.start[1]/.0254,r.end[0]/.0254,r.end[1]/.0254,r.width/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_c_sampling_island_bridges.js').write_text(code,encoding='utf-8')
