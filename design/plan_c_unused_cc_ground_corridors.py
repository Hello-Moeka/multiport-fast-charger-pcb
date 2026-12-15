import json
from pathlib import Path
from shapely.geometry import LineString,Point,Polygon
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path('design');objects,state=load('copper_c_output_ground_repaired.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json');plans=[]
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x;parts=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms);assert len(parts)>1;todo+=parts
 return out
for i in range(1,5):
 net=f'C{i}_CSN';vnet=f'C{i}_VOUT';old=[o for o in objects if o['des']=='fill' and o['net'] in (net,vnet) and o['layers']==[2]];ids={o['id'] for o in old}
 a=next(o['center'] for o in objects if o['des']==f'C{i}18' and o.get('number')=='2');b=next(o['center'] for o in objects if o['des']==f'C{i}19' and o.get('number')=='2')
 x=20.002+(32.3 if i in (2,4) else 0);path=[a,[x,a[1]],[x,b[1]],b];stroke=LineString(path).buffer(.09)
 foreign=union_all([o['shape'] for o in objects if o['net']!='GND' and 2 in o['layers'] and o.get('id') not in ids]);gap=stroke.distance(foreign);assert gap>=.18,(i,'foreign path conflict',gap)
 region=union_all([o['shape'] for o in old if o['net']==net]).difference(stroke.buffer(.275,quad_segs=4))
 targets=[o['center'] for o in objects if o['net']==net and o.get('number') and (o['des']==f'R{i}01' or o['des']==f'C{i}13')]
 vids=json.loads((p/f'output_mos_drain_C{i}_response.json').read_text(encoding='utf-8'))['result']['created'][:9]
 targets += [[v['x']*.0254,v['y']*.0254] for v in state['vias'] if v['id'] in vids]
 pieces=[region] if region.geom_type=='Polygon' else list(region.geoms);selected=[q for q in pieces if all(q.covers(Point(t)) for t in targets)];assert len(selected)==1,(i,'CSN interrupted')
 vregion=union_all([o['shape'] for o in old if o['net']==vnet]).difference(stroke.buffer(.275,quad_segs=4))
 vtargets=[o['center'] for o in objects if o['net']==vnet and o.get('number') and 2 in o['layers'] and o['des'] in (f'R{i}01',f'C{i}06',f'C{i}07',f'C{i}08')]
 vvids=json.loads((p/f'vout_filter_C{i}_response.json').read_text(encoding='utf-8'))['result']['created'][:9];vtargets += [[v['x']*.0254,v['y']*.0254] for v in state['vias'] if v['id'] in vvids]
 vpieces=[vregion] if vregion.geom_type=='Polygon' else list(vregion.geoms);vselected=[q for q in vpieces if all(q.covers(Point(t)) for t in vtargets)];assert len(vselected)==1,(i,'VOUT interrupted')
 plans.append({'net':net,'ids':sorted(ids),'allowed_nets':[net,vnet],'path':path,'gap':gap,'fills':[{'net':n,'polygons':[[list(xy) for xy in q.exterior.coords] for q in noholes(region)]} for n,region in [(net,selected[0]),(vnet,vselected[0])]]})
(p/'c_unused_cc_ground_corridor_proposal.json').write_text(json.dumps(plans,indent=2),encoding='utf-8');print([(r['net'],r['gap']) for r in plans])
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(plans)+";const created=[];for(const r of rows){for(const id of r.ids){const f=await eda.pcb_PrimitiveFill.get(id);if(!f||!r.allowed_nets.includes(f.getState_Net())||f.getState_Layer()!==2)throw Error('old fill changed');await eda.pcb_PrimitiveFill.delete(id);}for(const t of r.fills)for(const q of t.polygons){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const f=await eda.pcb_PrimitiveFill.create(2,eda.pcb_MathPolygon.createPolygon(s),t.net,0,0,false);if(!f)throw Error('fill');created.push(f.getState_PrimitiveId());}for(let i=1;i<r.path.length;i++){const a=r.path[i-1],b=r.path[i];const l=await eda.pcb_PrimitiveLine.create('GND',2,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,.18/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_c_unused_cc_ground_corridors.js').write_text(code,encoding='utf-8')
