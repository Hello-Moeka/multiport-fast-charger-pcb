import json,math
from pathlib import Path
from shapely.geometry import LineString,Point
from shapely import union_all
from copper_geometry import load
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
proposal=read('local_completion_routes_proposal.json');assert not proposal['exact_geometry_clearance_failures']
rows=[r for r in proposal['plans'] if (r['kind']=='VOUT_REDUNDANT' and r['net'] in ['C1_VOUT','C2_VOUT']) or (r['kind']=='VOUT_BYPASS' and r['net'] in ['C3_VOUT','C4_VOUT','A1_VOUT','A2_VOUT'])]
assert len(rows)==6
obs,state=load('copper_before_local_completion.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');new=[];count=0
for r in rows:
 vias=[]
 for xy in r['vias']:
  existing=[v for v in state['vias'] if v['net']==r['net'] and math.dist(xy,[v['x']*.0254,v['y']*.0254])<.001]
  if not existing:vias.append(xy)
 r['vias']=vias
 segments=[]
 for s in r['segments']:
  if math.dist(s['a'],s['b'])<.00001:continue
  geom=LineString([s['a'],s['b']]).buffer(r['width_mm']/2)
  own=union_all([o['shape'] for o in obs if o['net']==r['net'] and s['layer'] in o['layers'] and o['des'] in ['track','via']]).buffer(.00001)
  if geom.difference(own).area<1e-6:continue
  segments.append(s);new.append({'net':r['net'],'layers':[s['layer']],'shape':geom})
 r['segments']=segments
 for xy in r['vias']:new.append({'net':r['net'],'layers':[1,2,15,16,17,18],'shape':Point(xy).buffer(.25,quad_segs=64)})
for n in new:
 for o in obs:
  if o['net']==n['net'] or not set(o['layers'])&set(n['layers']):continue
  assert n['shape'].distance(o['shape'])>=(.254 if o['des']=='fill' else .18)-.000001,(n['net'],o['net'],o['des'])
(p/'short_local_connections_applied_plan.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
guard="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');"
code=guard+'const rows='+json.dumps(rows)+";const created=[];for(const r of rows){for(const xy of r.vias){const v=await eda.pcb_PrimitiveVia.create(r.net,xy[0]/.0254,xy[1]/.0254,.3/.0254,.5/.0254,0,null,{bottomSolderMask:-.3/.0254},false);if(!v)throw Error('via');created.push({net:r.net,id:v.getState_PrimitiveId(),type:'via'});}for(const s of r.segments){const l=await eda.pcb_PrimitiveLine.create(r.net,s.layer,s.a[0]/.0254,s.a[1]/.0254,s.b[0]/.0254,s.b[1]/.0254,r.width_mm/.0254,false);if(!l)throw Error('line');created.push({net:r.net,id:l.getState_PrimitiveId(),type:'line'});}}for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('pour');await eda.pcb_Document.save();return {created};"
(p/'apply_short_local_connections.js').write_text(code,encoding='utf-8');print('selected',[(r['net'],r['kind'],len(r['segments']),len(r['vias'])) for r in rows])
