import json,math
from pathlib import Path
from shapely import union_all
from shapely.geometry import LineString,Point,Polygon
from shapely.ops import split
from copper_geometry import load
p=Path('design');obs,state=load('copper_c_high_side_escape_shift.json','pcb_c_output_mos_current.json','pads_c_high_side_escape_shift.json');rows=[]
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x;parts=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms);assert len(parts)>1;todo+=parts
 return out
for i in range(1,5):
 net=f'C{i}_HG';dx=32.3 if i in (2,4) else 0;dy=34.25 if i in (3,4) else 0;a=next(o['center'] for o in obs if o['des']==f'U{i}01' and o['net']==net);v=min([v for v in state['vias'] if v['net']==net],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],a));end=[v['x']*.0254,v['y']*.0254]
 oldlines=[l['id'] for l in state['lines'] if l['net']==net and l['layer']==1 and max(l['y1'],l['y2'])*.0254<a[1]+.1 and min(l['x1'],l['x2'])*.0254>10.5+dx];assert len(oldlines)==3,(i,oldlines)
 path=[a,[10.55+dx,28.94+dy],[10.55+dx,end[1]],end];stroke=LineString(path).buffer(.09);normal=union_all([o['shape'] for o in obs if o['net']!=net and 1 in o['layers'] and o['des']!='fill']);assert stroke.distance(normal)>=.18,(i,'normal clearance',stroke.distance(normal))
 repairs=[]
 for old in [o for o in obs if o['des']=='fill' and o['net']!=net and o['layers']==[1] and stroke.distance(o['shape'])<.254]:
  region=old['shape'].difference(stroke.buffer(.275,quad_segs=4));own=[o for o in obs if o['net']==old['net'] and 1 in o['layers'] and (o.get('number') or o['des']=='via') and o['shape'].intersects(old['shape'])];combined=union_all([region]+[o['shape'] for o in own]);pieces=[combined] if combined.geom_type=='Polygon' else list(combined.geoms);targets=[o.get('center') or [o['shape'].centroid.x,o['shape'].centroid.y] for o in own]
  assert len([q for q in pieces if all(q.covers(Point(t)) for t in targets)])==1,(i,old['id'],'fill target disconnected')
  pieces=[region] if region.geom_type=='Polygon' else list(region.geoms);repairs.append({'id':old['id'],'net':old['net'],'polygons':[[list(xy) for xy in q.exterior.coords] for piece in pieces for q in noholes(piece)]})
 rows.append({'net':net,'oldlines':oldlines,'path':path,'repairs':repairs})
(p/'c_hg_escape_detour_proposal.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print([(r['net'],len(r['repairs'])) for r in rows])
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const rows="+json.dumps(rows)+";const created=[];for(const r of rows){for(const id of r.oldlines){const l=await eda.pcb_PrimitiveLine.get(id);if(!l||l.getState_Net()!==r.net||l.getState_Layer()!==1)throw Error('old line changed');await eda.pcb_PrimitiveLine.delete(id);}for(const t of r.repairs){const f=await eda.pcb_PrimitiveFill.get(t.id);if(!f||f.getState_Net()!==t.net||f.getState_Layer()!==1)throw Error('fill changed');await eda.pcb_PrimitiveFill.delete(t.id);for(const q of t.polygons){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const n=await eda.pcb_PrimitiveFill.create(1,eda.pcb_MathPolygon.createPolygon(s),t.net,0,0,false);if(!n)throw Error('fill');created.push(n.getState_PrimitiveId());}}for(let i=1;i<r.path.length;i++){const a=r.path[i-1],b=r.path[i];const l=await eda.pcb_PrimitiveLine.create(r.net,1,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,.18/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_c_hg_escape_detour.js').write_text(code,encoding='utf-8')
