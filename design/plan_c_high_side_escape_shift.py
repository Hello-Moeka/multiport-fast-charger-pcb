import json
from pathlib import Path
from shapely import affinity,union_all
from shapely.geometry import box,Point,Polygon,LineString
from shapely.ops import split
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));obs,state=load('copper_a_output_gate_connected.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json');pos=read('pads_after_sampling_cap_placement.json')['result'];comp={c['des']:c for c in read('pcb_c_output_mos_current.json')['result']['components']};env=read('electrical_geometry_audit.json')['footprint_envelopes'];rows=[]
for i in range(1,5):
 des=f'RT{i}01';c=next(c for c in pos if c['des']==des)
 for pad in [o for o in obs if o['des']==des]:
  shape=affinity.translate(pad['shape'],-.35,0);foreign=union_all([o['shape'] for o in obs if o['des'] not in (des,f'Q{i}01') and o['net']!=pad['net'] and 1 in o['layers']]);assert shape.distance(foreign)>=.18
  pad['shape']=shape
 c['x']-=.35/.0254;rows.append({'des':des,'id':comp[des]['id'],'x_mm':c['x']*.0254,'y_mm':c['y']*.0254})
def body(c):
 q=box(*env[comp[c['des']]['footprint']['uuid']]['bounds_mm'])
 if c['layer']==2:q=affinity.scale(q,xfact=1,yfact=-1,origin=(0,0))
 return affinity.translate(affinity.rotate(q,c['rotation'],origin=(0,0)),c['x']*.0254,c['y']*.0254)
for i in range(1,5):
 des=f'Q{i}01';c=next(c for c in pos if c['des']==des);proposed=affinity.translate(body(c),-.6,0);gap=proposed.distance(union_all([body(z) for z in pos if z['des']!=des and z['layer']==1]));assert gap>=.15,(des,'body conflict',gap,[(z['des'],body(z).bounds) for z in pos if z['des']!=des and z['layer']==1 and body(z).intersects(proposed)])
 pads=[o for o in obs if o['des']==des];checks=[]
 for pad in pads:
  shape=affinity.translate(pad['shape'],-.6,0);foreign=union_all([o['shape'] for o in obs if o['des'] not in (des,'fill') and o['net']!=pad['net'] and 1 in o['layers']]);gap=shape.distance(foreign)
  assert gap>=.152,(des,pad['number'],'foreign copper',gap)
  own=union_all([o['shape'] for o in obs if o['des']!=des and o['net']==pad['net'] and 1 in o['layers']]);overlap=shape.intersection(own).area
  assert overlap>0,(des,pad['number'],'loses existing connection')
  checks.append({'pad':pad['number'],'net':pad['net'],'gap':gap,'connected_overlap':overlap})
 rows.append({'des':des,'id':comp[des]['id'],'x_mm':c['x']*.0254-.6,'y_mm':c['y']*.0254,'checks':checks})
 for pad in pads:
  pad['shape']=affinity.translate(pad['shape'],-.6,0);pad['center'][0]-=.6
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x;parts=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms);assert len(parts)>1;todo+=parts
 return out
repairs=[]
for old in [o for o in obs if o['des']=='fill' and o['layers']==[1]]:
 moved=[o for o in obs if o['des'] in [r['des'] for r in rows] and o['net']!=old['net'] and old['shape'].distance(o['shape'])<.254]
 if not moved:continue
 region=old['shape'].difference(union_all([o['shape'].buffer(.275,quad_segs=4) for o in moved]))
 ownpads=[o for o in obs if o.get('number') and o['net']==old['net'] and 1 in o['layers'] and o['shape'].intersects(old['shape'])]
 ownvias=[o for o in obs if o['des']=='via' and o['net']==old['net'] and o['shape'].intersects(old['shape'])]
 combined=union_all([region]+[o['shape'] for o in ownpads+ownvias]);pieces=[combined] if combined.geom_type=='Polygon' else list(combined.geoms);targets=[o.get('center') or [o['shape'].centroid.x,o['shape'].centroid.y] for o in ownpads+ownvias]
 assert len([q for q in pieces if all(q.covers(Point(t)) for t in targets)])==1,(old['id'],'power fill connection interrupted')
 pieces=[region] if region.geom_type=='Polygon' else list(region.geoms);polys=[q for piece in pieces for q in noholes(piece)]
 repairs.append({'id':old['id'],'net':old['net'],'polygons':[[list(xy) for xy in q.exterior.coords] for q in polys]})
(p/'c_high_side_escape_shift_proposal.json').write_text(json.dumps(rows,indent=2),encoding='utf-8');print([(r['des'],r['x_mm']) for r in rows])
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const repairs="+json.dumps(repairs)+";for(const r of repairs){const f=await eda.pcb_PrimitiveFill.get(r.id);if(!f||f.getState_Net()!==r.net||f.getState_Layer()!==1)throw Error('fill changed');await eda.pcb_PrimitiveFill.delete(r.id);for(const q of r.polygons){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const n=await eda.pcb_PrimitiveFill.create(1,eda.pcb_MathPolygon.createPolygon(s),r.net,0,0,false);if(!n)throw Error('fill create');}}const rows="+json.dumps(rows)+";const done=[];for(const r of rows){const c=await eda.pcb_PrimitiveComponent.get(r.id);if(!c||c.getState_Designator()!==r.des||c.getState_Layer()!==1)throw Error('part changed');const a=c.toAsync();a.setState_X(r.x_mm/.0254);a.setState_Y(r.y_mm/.0254);await a.done();done.push(r.des);}await new Promise(r=>setTimeout(r,250));for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {done};"
(p/'apply_c_high_side_escape_shift.js').write_text(code,encoding='utf-8')
