from pathlib import Path
p=Path('design/plan_a_shorter_switch_loop.py');s=p.read_text(encoding='utf-8').replace("'C601':[70.6,69.2,0]}","'C601':[70.6,69.2,0],'C507':[94.7,44.5,270],'C508':[92.4,46.7,270],'C607':[94.7,85.2,270],'C608':[92.4,87.4,270]}")
s=s.replace("print('fails',fails)","""for d in ['C507','C508','C607','C608']:
 q=body(d)
 if q.bounds[0]<.5 or q.bounds[1]<.5 or q.bounds[2]>97.5 or q.bounds[3]>95.5:fails.append((d,'board edge'))
 for c in cc:
  if c['layer']==2 and c['des']!=d and q.distance(body(c['des']))<.25:fails.append((d,c['des'],'back body'))
print('fails',fails)""")
s=s.replace("{d:poses[d] for d in ['L501','L601','C506','C606','C501','C601']}","{d:poses[d] for d in ['L501','L601','C506','C606','C501','C601','C507','C508','C607','C608']}")
s+='''
if not fails:
 rows=[{'id':parts[d]['id'],'des':d,'x_mm':q[0],'y_mm':q[1],'rotation':q[2]} for d,q in poses.items() if d in ['L501','L601','C506','C606','C501','C601','C507','C508','C607','C608']]
 code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(rows)+";const moved=[];for(const q of plan){let c=await eda.pcb_PrimitiveComponent.get(q.id);if(!c||c.getState_Designator()!==q.des)throw Error('Identity');c=c.toAsync();c.setState_X(q.x_mm/.0254);c.setState_Y(q.y_mm/.0254);c.setState_Rotation(q.rotation);await c.done();await new Promise(r=>setTimeout(r,220));moved.push(q.des);}await eda.pcb_Document.save();return {moved};"
 (p/'apply_a_shorter_switch_loop.js').write_text(code,encoding='utf-8')
'''
p.write_text(s,encoding='utf-8')
