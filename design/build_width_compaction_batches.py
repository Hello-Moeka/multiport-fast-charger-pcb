import json
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
plan=read('rigid_width_compaction_proposal.json')
for k in ['anchor_conflicts','lost_existing_contacts','foreign_gap_regressions','body_gap_regressions','thermal_window_regressions','edge_regressions']:assert not plan[k],k
old={c['des']:c for c in read('pcb_six_output_gates_current.json')['result']['components']}
fresh=read('pcb_before_width_compaction.json')['result'];assert len(fresh['components'])==235
for c in fresh['components']:
 a=old[c['des']];assert a['uniqueId']==c['uniqueId'] and a['footprint']==c['footprint'] and a['layer']==c['layer'] and abs(a['x']-c['x'])<.01 and abs(a['y']-c['y'])<.01
print('outline',fresh['outlines'])
guard="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');\n"
names=[]
for i in range(0,len(plan['component_translations']),10):
 rows=plan['component_translations'][i:i+10]
 code=guard+'const rows='+json.dumps(rows)+''';const updated=[];
for(const r of rows){let c=await eda.pcb_PrimitiveComponent.get(r.id);if(!c||c.getState_UniqueId()!==r.uniqueId||c.getState_Footprint()?.uuid!==r.footprint||c.getState_Layer()!==r.layer)throw Error('Part identity '+r.des);const x=r.old_x+r.dx_mm/.0254;if(Math.abs(c.getState_X()-x)<.01)continue;if(Math.abs(c.getState_X()-r.old_x)>.01||Math.abs(c.getState_Y()-r.old_y)>.01)throw Error('Unexpected part position '+r.des);c=c.toAsync();c.setState_X(x);await c.done();await new Promise(res=>setTimeout(res,100));c=await eda.pcb_PrimitiveComponent.get(r.id);if(Math.abs(c.getState_X()-x)>.01)throw Error('Position not committed '+r.des);updated.push(r.des);}await eda.pcb_Document.save();return {updated};'''
 name=f'width_compact_components_{i//10:02d}.js';(p/name).write_text(code,encoding='utf-8');names.append(name)
state=read('copper_kelvin_four_pairs.json')['result'];lookup={r['id']:r for key in ['lines','vias','fills'] for r in state[key]}
repairs={r['id']:r for r in plan['fill_repairs']}
rows=[]
for r in plan['copper_translations']:
 if r['id'] not in repairs:rows.append(dict(r,old=lookup[r['id']]))
for i in range(0,len(rows),20):
 code=guard+'const rows='+json.dumps(rows[i:i+20])+''';const updated=[];
for(const r of rows){const dx=r.dx_mm/.0254;const o=r.old;
if(r.kind==='track'){let c=await eda.pcb_PrimitiveLine.get(r.id);if(!c||c.getState_Net()!==r.net)throw Error('line');if(Math.abs(c.getState_StartX()-o.x1-dx)<.01)continue;if(Math.abs(c.getState_StartX()-o.x1)>.01)throw Error('line position');c=c.toAsync();c.setState_StartX(o.x1+dx);c.setState_EndX(o.x2+dx);await c.done();}
else if(r.kind==='via'){let c=await eda.pcb_PrimitiveVia.get(r.id);if(!c||c.getState_Net()!==r.net)throw Error('via');if(Math.abs(c.getState_X()-o.x-dx)<.01)continue;if(Math.abs(c.getState_X()-o.x)>.01)throw Error('via position');c=c.toAsync();c.setState_X(o.x+dx);await c.done();}
else{let c=await eda.pcb_PrimitiveFill.get(r.id);if(!c||c.getState_Net()!==r.net)throw Error('fill');const src=c.getState_ComplexPolygon().getSource();if(Math.abs(src[0]-o.polygon[0]-dx)<.01)continue;if(Math.abs(src[0]-o.polygon[0])>.01)throw Error('fill position');const s=o.polygon.slice();s[0]+=dx;for(let k=3;k<s.length;k+=2)s[k]+=dx;c=c.toAsync();c.setState_ComplexPolygon(eda.pcb_MathPolygon.createPolygon(s));await c.done();}updated.push(r.id);}await eda.pcb_Document.save();return {updated};'''
 name=f'width_compact_copper_{i//20:02d}.js';(p/name).write_text(code,encoding='utf-8');names.append(name)
assert all(len(r['polygons_mm'])==1 for r in repairs.values())
code=guard+'const repairs='+json.dumps(list(repairs.values()))+''';for(const r of repairs){let f=await eda.pcb_PrimitiveFill.get(r.id);if(!f||f.getState_Net()!==r.net)throw Error('fill identity');const q=r.polygons_mm[0];const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(a=>a.map(v=>v/.0254))];f=f.toAsync();f.setState_ComplexPolygon(eda.pcb_MathPolygon.createPolygon(s));await f.done();}
let b=await eda.pcb_PrimitivePolyline.get('461e85ccaeb417f5');if(!b)throw Error('Missing outline');b=b.toAsync();b.setState_Polygon(eda.pcb_MathPolygon.createPolygon([0,0,'L',96/.0254,0,96/.0254,96/.0254,0,96/.0254,0,0]));await b.done();
for(let f of await eda.pcb_PrimitivePour.getAll()){f=f.toAsync();f.setState_ComplexPolygon(eda.pcb_MathPolygon.createPolygon([.5/.0254,.5/.0254,'L',95.5/.0254,.5/.0254,95.5/.0254,95.5/.0254,.5/.0254,95.5/.0254,.5/.0254,.5/.0254]));f.setState_PourName('GND_'+f.getState_Layer()+'_96X96');await f.done();}
for(const f of await eda.pcb_PrimitivePour.getAll()){if(!await f.rebuildCopperRegion())throw Error('Pour rebuild');}await eda.pcb_Document.save();return {outline_mm:[96,96],repaired_fills:repairs.map(r=>r.id)};'''
name='width_compact_finalize.js';(p/name).write_text(code,encoding='utf-8');names.append(name)
(p/'width_compaction_batches.json').write_text(json.dumps(names),encoding='utf-8')
print('Prepared',len(names),'sequential batches')
