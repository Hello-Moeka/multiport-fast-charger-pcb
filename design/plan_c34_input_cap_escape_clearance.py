import json
from pathlib import Path
from shapely.geometry import box
from shapely import affinity,union_all
from copper_geometry import load
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
parts=read('pcb_after_width_compaction.json')['result']['components'];env=read('electrical_geometry_audit.json')['footprint_envelopes'];obs,state=load('copper_after_c34_gate_reroute.json','pcb_after_width_compaction.json','pads_after_width_compaction.json')
bodies={}
for c in parts:
 q=box(*env[c['footprint']['uuid']]['bounds_mm'])
 if c['layer']==2:q=affinity.scale(q,1,-1,origin=(0,0))
 bodies[c['des']]=affinity.translate(affinity.rotate(q,c['rotation'],origin=(0,0)),c['x']*.0254,c['y']*.0254)
plans=[];repairs={}
for des in ['C304','C404']:
 c=next(c for c in parts if c['des']==des);body=affinity.translate(bodies[des],0,-.15)
 gaps=[(body.distance(bodies[o['des']]),o['des']) for o in parts if o['des']!=des and o['layer']==1]
 assert min(gaps)[0]>=.25,(des,sorted(gaps)[:3])
 pads=[o for o in obs if o['des']==des]
 for q in pads:
  moved=affinity.translate(q['shape'],0,-.15)
  foreign=[o for o in obs if o['des']!=des and o['net']!=q['net'] and 1 in o['layers']]
  for o in foreign:
   gap=moved.distance(o['shape']);required=.254 if o['des']=='fill' else .18
   if gap>=required:continue
   assert o['des']=='fill',(des,q['net'],o['des'],gap)
   original=next(f for f in state['fills'] if f['id']==o['id'])
   region=repairs.get(o['id'],{}).get('shape',o['shape']).difference(moved.buffer(.275))
   assert region.geom_type=='Polygon' and not region.interiors
   for target in obs:
    if target['net']==o['net'] and (target.get('number') or target['des']=='via') and set(target['layers'])&set(o['layers']) and target['shape'].intersects(o['shape']):
     assert region.intersects(target['shape']),(des,'lost SW contact',target['des'])
   repairs[o['id']]={'id':o['id'],'net':o['net'],'layer':o['layers'][0],'shape':region,'width':original['width']}
  own=union_all([o['shape'] for o in obs if o['des'] in ['fill','via','track'] and o['net']==q['net'] and 1 in o['layers']])
  # C304/C404 have not yet been joined to the VIN hot-loop copper. Preserve
  # any existing modeled contact; a future VIN connection remains required.
  if q['net']!='GND' and q['shape'].intersection(own).area>.03:assert moved.intersection(own).area>.03,(des,q['net'],'lost power contact')
 plans.append({'id':c['id'],'des':des,'x':c['x'],'old_y':c['y'],'new_y':c['y']-.15/.0254,'minimum_body_gap_mm':min(gaps)[0]})
fillplans=[{'id':r['id'],'net':r['net'],'layer':r['layer'],'polygon_mm':list(r['shape'].buffer(-r['width']*.0254/2).exterior.coords)} for r in repairs.values()]
(p/'c34_input_cap_escape_proposal.json').write_text(json.dumps({'parts':plans,'fills':fillplans},indent=2),encoding='utf-8');print(plans,'fills',len(fillplans))
guard="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');"
code=guard+'const repairs='+json.dumps(fillplans)+";for(const r of repairs){let f=await eda.pcb_PrimitiveFill.get(r.id);if(!f||f.getState_Net()!==r.net)throw Error('Fill changed');const q=r.polygon_mm;f=f.toAsync();f.setState_ComplexPolygon(eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]));await f.done();}const rows="+json.dumps(plans)+";const updated=[];for(const r of rows){let c=await eda.pcb_PrimitiveComponent.get(r.id);if(!c||c.getState_Designator()!==r.des||Math.abs(c.getState_Y()-r.old_y)>.01)throw Error('Part changed');c=c.toAsync();c.setState_Y(r.new_y);await c.done();updated.push(r.des);}for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('pour');await eda.pcb_Document.save();return {updated};"
(p/'apply_c34_input_cap_escape.js').write_text(code,encoding='utf-8')
