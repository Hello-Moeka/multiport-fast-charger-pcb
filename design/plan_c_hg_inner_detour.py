import json
from pathlib import Path
from shapely.geometry import LineString
from shapely import union_all
from copper_geometry import load
p=Path('design');obs,state=load('copper_c_hg_escape_detour.json','pcb_c_output_mos_current.json','pads_c_high_side_escape_shift.json');rows=[]
for i in range(1,5):
 net=f'C{i}_HG';dx=32.3 if i in (2,4) else 0;dy=34.25 if i in (3,4) else 0;old=[l for l in state['lines'] if l['net']==net and l['layer']==17];assert len(old)==2
 vias=sorted([v for v in state['vias'] if v['net']==net],key=lambda v:v['y']);a=[vias[0]['x']*.0254,vias[0]['y']*.0254];b=[vias[-1]['x']*.0254,vias[-1]['y']*.0254];path=[a,[11.8+dx,a[1]],[11.8+dx,29.2+dy],[b[0],29.2+dy],b];shape=LineString(path).buffer(.09);foreign=union_all([o['shape'] for o in obs if o['net']!=net and 17 in o['layers']]);gap=shape.distance(foreign);assert gap>=.18,(i,gap)
 rows.append({'net':net,'ids':[l['id'] for l in old],'path':path,'clearance':gap})
(p/'c_hg_inner_detour_proposal.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print([(r['net'],r['clearance']) for r in rows])
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(rows)+";const created=[];for(const r of rows){for(const id of r.ids){const l=await eda.pcb_PrimitiveLine.get(id);if(!l||l.getState_Net()!==r.net||l.getState_Layer()!==17)throw Error('old line changed');await eda.pcb_PrimitiveLine.delete(id);}for(let i=1;i<r.path.length;i++){const a=r.path[i-1],b=r.path[i];const l=await eda.pcb_PrimitiveLine.create(r.net,17,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,.18/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_c_hg_inner_detour.js').write_text(code,encoding='utf-8')
