import json
from pathlib import Path
from shapely.geometry import Point,LineString,Polygon
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path('design');rows=json.loads((p/'kelvin_remaining_routes_proposal.json').read_text(encoding='utf-8'))['plans'];assert len(rows)==2
obs,state=load('copper_kelvin_first_cleaned.json','pcb_six_output_gates_current.json','pads_c_high_side_escape_shift.json');new=[];repairs=[]
for r in rows:
 target=next(o for o in obs if o['des']==r['target'] and o['net']==r['net']);r['pickup_pad']=target['number'];r['pickup_xy']=[target['shape'].bounds[0]+.05,target['center'][1]]
 for s in r['segments']:new.append({'net':r['net'],'layers':[s['layer']],'shape':LineString([s['a'],s['b']]).buffer(r['width_mm']/2),'pad':target})
 for xy in r['vias']:
  shape=Point(xy).buffer(r['via_diameter_mm']/2,quad_segs=64)
  assert all(shape.distance(o['shape'])>=.1 for o in obs if o.get('number') and o['net']==r['net'] and o['des'].startswith(('C','R')) and len(o['layers'])==1),(r['net'],'via on passive land')
  new.append({'net':r['net'],'layers':[1,15,16,17,18,2],'shape':shape,'pad':target})
for item in new:
 for o in obs:
  if o['net']==item['net'] or not any(l in o['layers'] for l in item['layers']) or (o['des']=='fill' and o['net'] in ('GND',item['net'].split('_')[0]+'_SW')):continue
  assert item['shape'].distance(o['shape'])>=(.254 if o['des']=='fill' else .18),(item['net'],'foreign clearance',o['des'],o['net'],item['shape'].distance(o['shape']))
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x;parts=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms);assert len(parts)>1;todo+=parts
 return out
for old in [o for o in obs if o['des']=='fill']:
 cuts=[n['shape'].buffer(.275,quad_segs=4).difference(n['pad']['shape'].buffer(.01)) if old['net']==n['net'] else n['shape'].buffer(.275,quad_segs=4) for n in new if old['layers'][0] in n['layers'] and old['net'] in (n['net'],'GND',n['net'].split('_')[0]+'_SW') and n['shape'].distance(old['shape'])<.275]
 if not cuts:continue
 region=old['shape'].difference(union_all(cuts));own=[o for o in obs if o['net']==old['net'] and old['layers'][0] in o['layers'] and (o.get('number') or o['des']=='via') and o['shape'].intersects(old['shape'])];combined=union_all([region]+[o['shape'] for o in own]);pieces=[combined] if combined.geom_type=='Polygon' else list(combined.geoms);targets=[o.get('center') or [o['shape'].centroid.x,o['shape'].centroid.y] for o in own]
 assert len([q for q in pieces if all(q.covers(Point(t)) for t in targets)])==1,(old['net'],old['id'],'power targets disconnected')
 pieces=[region] if region.geom_type=='Polygon' else list(region.geoms);repairs.append({'id':old['id'],'net':old['net'],'layer':old['layers'][0],'polygons':[[list(xy) for xy in q.exterior.coords] for piece in pieces for q in noholes(piece)]})
(p/'kelvin_c12_negative_fill_repairs.json').write_text(json.dumps(repairs,indent=2),encoding='utf-8');(p/'kelvin_c12_negative_applied_plan.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print('routes',[(r['net'],r['pickup_xy']) for r in rows],'fill repairs',len(repairs))
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const repairs="+json.dumps(repairs)+";const created=[];for(const r of repairs){const f=await eda.pcb_PrimitiveFill.get(r.id);if(!f||f.getState_Net()!==r.net||f.getState_Layer()!==r.layer)throw Error('fill changed');await eda.pcb_PrimitiveFill.delete(r.id);for(const q of r.polygons){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const n=await eda.pcb_PrimitiveFill.create(r.layer,eda.pcb_MathPolygon.createPolygon(s),r.net,0,0,false);if(!n)throw Error('fill');created.push(n.getState_PrimitiveId());}}const rows="+json.dumps(rows)+";for(const r of rows){for(const xy of r.vias){const v=await eda.pcb_PrimitiveVia.create(r.net,xy[0]/.0254,xy[1]/.0254,r.via_drill_mm/.0254,r.via_diameter_mm/.0254,undefined,null,{bottomSolderMask:-.3/.0254},false);if(!v)throw Error('via');created.push(v.getState_PrimitiveId());}for(const s of r.segments){const l=await eda.pcb_PrimitiveLine.create(r.net,s.layer,s.a[0]/.0254,s.a[1]/.0254,s.b[0]/.0254,s.b[1]/.0254,r.width_mm/.0254,false);if(!l)throw Error('line');created.push(l.getState_PrimitiveId());}}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_kelvin_c12_negative.js').write_text(code,encoding='utf-8')
