import json
from pathlib import Path
from shapely.geometry import LineString
from shapely import union_all
from copper_geometry import load
p=Path('design');objs,state=load('copper_four_c_output_mos.json','pcb_a_output_corrected_verified.json','pads_after_sampling_cap_placement.json');rows=[]
for i in range(1,5):
 net=f'C{i}_VOUT';start=next(o['center'] for o in objs if o['des']==f'C{i}13' and o.get('number')=='1');end=next(o['center'] for o in objs if o['des']==f'R{i}01' and o.get('number')=='1')
 foreign=union_all([o['shape'] for o in objs if o['net']!=net and 2 in o['layers']]);found=[]
 dx=32.3 if i in (2,4) else 0;dy=34.25 if i in (3,4) else 0
 for x in (23.5,24.,24.5,25.,25.5):
  for y in (35.7,35.9,36.1):
   path=[start,[x+dx,start[1]],[x+dx,y+dy],[end[0],y+dy],end];shape=LineString(path).buffer(.15)
   gap=shape.distance(foreign)
   if gap>=.254:found.append((LineString(path).length,path,gap))
 assert found,(i,'no safe path')
 length,path,gap=min(found);rows.append({'port':f'C{i}','net':net,'path':path,'width':.3,'clearance':gap})
(p/'c_sampling_cap_positive_links_proposal.json').write_text(json.dumps(rows,indent=2))
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(rows)+";const created=[];for(const r of rows)for(let i=1;i<r.path.length;i++){const a=r.path[i-1],b=r.path[i];const l=await eda.pcb_PrimitiveLine.create(r.net,2,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,r.width/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_c_sampling_cap_positive_links.js').write_text(code);print([(r['port'],r['clearance']) for r in rows])
