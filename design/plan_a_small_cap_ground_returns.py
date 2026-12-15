import json
from pathlib import Path
from shapely.geometry import LineString,Point,Polygon
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path('design');obs,state=load('copper_output_signal_ground.json','pcb_a_output_corrected_verified.json','pads_a_output_corrected_verified.json')
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x
  sub=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms)
  assert len(sub)>1;todo+=sub
 return out
plans=[]
for i in (5,6):
 port=f'A{i-4}';net=port+'_VOUT'
 start=next(o['center'] for o in obs if o['des']==f'C{i}09' and o.get('number')=='2');end=[80.6,51.182459509461005+(i-5)*40.7]
 old=[o for o in obs if o['des']=='fill' and o['net']==net and o['layers']==[2]];ids={o['id'] for o in old}
 path=LineString([start,end]).buffer(.3,quad_segs=8)
 foreign=union_all([o['shape'] for o in obs if o['net']!='GND' and 2 in o['layers'] and o.get('id') not in ids])
 assert path.distance(foreign)>=.18,(port,'pad conflict',path.distance(foreign))
 region=union_all([o['shape'] for o in old]).difference(path.buffer(.27,quad_segs=8))
 pieces=[region] if region.geom_type=='Polygon' else list(region.geoms)
 targets=[o['center'] for o in obs if o['net']==net and o.get('number') and 2 in o['layers'] and o['des'] in [f'C{i}06',f'C{i}07',f'C{i}08',f'R{i}01']]
 vids=json.loads((p/f'vout_filter_{port}_response.json').read_text())['result']['created'][:9]
 targets += [[v['x']*.0254,v['y']*.0254] for v in state['vias'] if v['id'] in vids]
 selected=[q for q in pieces if all(q.covers(Point(t)) for t in targets)]
 assert len(selected)==1,(port,'filter connectivity')
 plans.append({'port':port,'ids':sorted(ids),'start':start,'end':end,'net':net,'polygons':[[list(xy) for xy in q.exterior.coords] for q in noholes(selected[0])]})
(p/'a_small_cap_ground_returns_proposal.json').write_text(json.dumps(plans,indent=2))
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(plans)+";const created=[];for(const r of plan){for(const id of r.ids){const f=await eda.pcb_PrimitiveFill.get(id);if(!f||f.getState_Net()!==r.net||f.getState_Layer()!==2)throw Error('fill changed');await eda.pcb_PrimitiveFill.delete(id);}for(const q of r.polygons){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const f=await eda.pcb_PrimitiveFill.create(2,eda.pcb_MathPolygon.createPolygon(s),r.net,0,0,false);if(!f)throw Error('fill');created.push(f.getState_PrimitiveId());}const l=await eda.pcb_PrimitiveLine.create('GND',2,r.start[0]/.0254,r.start[1]/.0254,r.end[0]/.0254,r.end[1]/.0254,.6/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_a_small_cap_ground_returns.js').write_text(code)
print([(r['port'],len(r['ids']),len(r['polygons'])) for r in plans])
