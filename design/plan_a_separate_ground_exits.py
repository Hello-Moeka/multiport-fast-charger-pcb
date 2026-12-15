import json,math,itertools
from pathlib import Path
from shapely.geometry import LineString,Point,Polygon
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path('design');obs,state=load('copper_six_output_mos_current.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json');plans=[]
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
 for x1,y1,x2,y2 in itertools.product((82.95,83.3,82.6),(32.5,32.,31.5),(86.8,87.2,86.4),(36.9,37.4,36.4)):
  ends=[[x1,y1+(i-5)*40.7],[x2,y2+(i-5)*40.7]];circles=[Point(xy).buffer(.3,quad_segs=64) for xy in ends];paths=[[a,ends[0]],[b,ends[1]]];stroke=union_all([LineString(q).buffer(.15) for q in paths]);vias=union_all(circles)
  if vias.distance(allobs)<.18 or vias.distance(fillobs)<.254 or stroke.distance(back)<.18:continue
  if any(math.dist(xy,[v['x']*.0254,v['y']*.0254])<.65 for xy in ends for v in state['vias']):continue
  fills=[]
  for net in nets:
   region=union_all([o['shape'] for o in old if o['net']==net]).difference(union_all([stroke,vias]).buffer(.275,quad_segs=4));pieces=[region] if region.geom_type=='Polygon' else list(region.geoms);selected=[q for q in pieces if all(q.covers(Point(t)) for t in targetmaps[net])]
   if len(selected)!=1:break
   fills.append({'net':net,'polygons':[[list(xy) for xy in q.exterior.coords] for q in noholes(selected[0])]})
  if len(fills)==2:found={'port':port,'ids':sorted(ids),'nets':nets,'paths':paths,'vias':ends,'fills':fills};break
 assert found,(port,'no connected ground corridor');plans.append(found)
(p/'a_separate_ground_exits_proposal.json').write_text(json.dumps(plans,indent=2),encoding='utf-8');print([(r['port'],r['vias']) for r in plans])
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(plans)+";const created=[];for(const r of rows){for(const id of r.ids){const f=await eda.pcb_PrimitiveFill.get(id);if(!f||!r.nets.includes(f.getState_Net())||f.getState_Layer()!==2)throw Error('old fill changed');await eda.pcb_PrimitiveFill.delete(id);}for(const t of r.fills)for(const q of t.polygons){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const f=await eda.pcb_PrimitiveFill.create(2,eda.pcb_MathPolygon.createPolygon(s),t.net,0,0,false);if(!f)throw Error('fill');created.push(f.getState_PrimitiveId());}for(const xy of r.vias){const v=await eda.pcb_PrimitiveVia.create('GND',xy[0]/.0254,xy[1]/.0254,.3/.0254,.6/.0254,undefined,null,{bottomSolderMask:-.35/.0254},false);if(!v)throw Error('via');created.push(v.getState_PrimitiveId());}for(const path of r.paths)for(let i=1;i<path.length;i++){const a=path[i-1],b=path[i];const l=await eda.pcb_PrimitiveLine.create('GND',2,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,.3/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_a_separate_ground_exits.js').write_text(code,encoding='utf-8')
