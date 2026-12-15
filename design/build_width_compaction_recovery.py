import json
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
plan=read('rigid_width_compaction_proposal.json');state=read('copper_kelvin_four_pairs.json')['result'];lookup={r['id']:r for key in ['lines','vias','fills'] for r in state[key]}
guard="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');\n"
names=[];rows=[dict(r,old=lookup[r['id']]) for r in plan['copper_translations'] if r['kind']!='track' and r['id'] not in {f['id'] for f in plan['fill_repairs']}]
for i in range(0,len(rows),15):
 code=guard+'const rows='+json.dumps(rows[i:i+15])+''';const updated=[];
for(const r of rows){const dx=r.dx_mm/.0254;const o=r.old;
if(r.kind==='via'){let c=await eda.pcb_PrimitiveVia.get(r.id);if(!c||c.getState_Net()!==r.net)throw Error('via');if(Math.abs(c.getState_X()-o.x-dx)<.01)continue;if(Math.abs(c.getState_X()-o.x)>.01)throw Error('via position');c=c.toAsync();c.setState_X(o.x+dx);await c.done();}
else{let c=await eda.pcb_PrimitiveFill.get(r.id);if(!c||c.getState_Net()!==r.net)throw Error('fill');const src=c.getState_ComplexPolygon().getSource();if(Math.abs(src[0]-o.polygon[0]-dx)<.01)continue;if(Math.abs(src[0]-o.polygon[0])>.01)throw Error('fill position');const s=o.polygon.slice();s[0]+=dx;for(let k=3;k<s.length;k+=2)s[k]+=dx;c=c.toAsync();c.setState_ComplexPolygon(eda.pcb_MathPolygon.createPolygon(s));await c.done();}updated.push(r.id);}await eda.pcb_Document.save();return {updated};'''
 name=f'width_recovery_via_fill_{i//15:02d}.js';(p/name).write_text(code,encoding='utf-8');names.append(name)
(p/'width_recovery_via_fill_batches.json').write_text(json.dumps(names),encoding='utf-8')
(p/'width_recovery_delete_tracks.js').write_text(guard+"const rows=(await eda.pcb_PrimitiveLine.getAll()).slice(0,20);const deleted=[];for(const c of rows){const id=c.getState_PrimitiveId();await eda.pcb_PrimitiveLine.delete(id);deleted.push(id);}await eda.pcb_Document.save();return {deleted,remaining:(await eda.pcb_PrimitiveLine.getAll()).length};",encoding='utf-8')
moves={r['id']:r['dx_mm']/.0254 for r in plan['copper_translations']};names=[]
for i in range(0,len(state['lines']),15):
 rows=[]
 for r in state['lines'][i:i+15]:
  delta=moves.get(r['id'],0);rows.append(dict(r,x1=r['x1']+delta,x2=r['x2']+delta))
 code=guard+'const rows='+json.dumps(rows)+";const created=[];for(const r of rows){const c=await eda.pcb_PrimitiveLine.create(r.net,r.layer,r.x1,r.y1,r.x2,r.y2,r.width,false);if(!c)throw Error('line create');created.push({oldId:r.id,newId:c.getState_PrimitiveId()});}await eda.pcb_Document.save();return {created};"
 name=f'width_recovery_create_tracks_{i//15:02d}.js';(p/name).write_text(code,encoding='utf-8');names.append(name)
(p/'width_recovery_create_track_batches.json').write_text(json.dumps(names),encoding='utf-8')
print('via/fill batches',len(rows),'create batches',len(names))
