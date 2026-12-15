import json,math
from pathlib import Path
from shapely.geometry import LineString,Point,Polygon
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path('design');obs,state=load('copper_six_output_mos.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json');plans=[]
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x;parts=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms);assert len(parts)>1;todo+=parts
 return out
for i in (5,6):
 port=f'A{i-4}';nets=[port+'_CSNA',port+'_VOUT'];old=[o for o in obs if o['des']=='fill' and o['net'] in nets and o['layers']==[2]];ids={o['id'] for o in old};foreign=[o for o in obs if o['net']!='GND' and o.get('id') not in ids];back=union_all([o['shape'] for o in foreign if 2 in o['layers']]);allobs=union_all([o['shape'] for o in foreign]);fillobs=union_all([o['shape'] for o in foreign if o['des']=='fill']);a=next(o['center'] for o in obs if o['des']==f'C{i}17' and o.get('number')=='2');b=next(o['center'] for o in obs if o['des']==f'C{i}21' and o.get('number')=='2');targetmaps={}
 for net in nets:
  targetmaps[net]=[o['center'] for o in obs if o['net']==net and o.get('number') and 2 in o['layers'] and o['des'] in [f'R{i}01',f'C{i}22',f'C{i}06',f'C{i}07',f'C{i}08']]
  targetmaps[net] += [[v['x']*.0254,v['y']*.0254] for v in state['vias'] if v['net']==net]
 found=None
 for x in (87,86.7,86.4,87.3,87.6):
  for y0 in (38,38.5,39,39.5,40):
   end=[x,y0+(i-5)*40.7];via=Point(end).buffer(.3,quad_segs=64);path=[a,b,end];stroke=LineString(path).buffer(.15)
   if via.distance(allobs)<.18 or via.distance(fillobs)<.254 or stroke.distance(back)<.18:continue
   if any(math.dist(end,[v['x']*.0254,v['y']*.0254])<.65 for v in state['vias']):continue
   fills=[]
   for net in nets:
    region=union_all([o['shape'] for o in old if o['net']==net]).difference(union_all([stroke,via]).buffer(.275,quad_segs=4));pieces=[region] if region.geom_type=='Polygon' else list(region.geoms);selected=[q for q in pieces if all(q.covers(Point(t)) for t in targetmaps[net])]
    if len(selected)!=1:break
    fills.append({'net':net,'polygons':[[list(xy) for xy in q.exterior.coords] for q in noholes(selected[0])]})
   if len(fills)==2:found={'port':port,'ids':sorted(ids),'nets':nets,'path':path,'via':end,'fills':fills};break
  if found:break
 assert found,(port,'no connected ground corridor');plans.append(found)
(p/'a_detect_ground_corridor_proposal.json').write_text(json.dumps(plans,indent=2),encoding='utf-8');print([(r['port'],r['via']) for r in plans])
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(plans)+";const created=[];for(const r of rows){for(const id of r.ids){const f=await eda.pcb_PrimitiveFill.get(id);if(!f||!r.nets.includes(f.getState_Net())||f.getState_Layer()!==2)throw Error('old fill changed');await eda.pcb_PrimitiveFill.delete(id);}for(const t of r.fills)for(const q of t.polygons){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const f=await eda.pcb_PrimitiveFill.create(2,eda.pcb_MathPolygon.createPolygon(s),t.net,0,0,false);if(!f)throw Error('fill');created.push(f.getState_PrimitiveId());}const v=await eda.pcb_PrimitiveVia.create('GND',r.via[0]/.0254,r.via[1]/.0254,.3/.0254,.6/.0254,undefined,null,{bottomSolderMask:-.35/.0254},false);if(!v)throw Error('via');created.push(v.getState_PrimitiveId());for(let i=1;i<r.path.length;i++){const a=r.path[i-1],b=r.path[i];const l=await eda.pcb_PrimitiveLine.create('GND',2,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,.3/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_a_detect_ground_corridors.js').write_text(code,encoding='utf-8')
