import json,math
from pathlib import Path
from shapely.geometry import box,Point
from shapely import affinity
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
cc=read('pcb_after_sw_via_resistor_relocation.json')['result']['components'];parts={c['des']:c for c in cc};env=read('electrical_geometry_audit.json')['footprint_envelopes'];docs=read('electrical_export_documents.json')
poses={c['des']:[c['x']*.0254,c['y']*.0254,c['rotation']] for c in cc}
poses.update({'L501':[89.5,47.5,0],'L601':[89.5,88.2,0],'C506':[91.6,35,0],'C606':[91.6,75.7,0],'C501':[70.6,28.5,0],'C601':[70.6,69.2,0],'C507':[94.7,44.5,270],'C508':[91.0,47.5,270],'C607':[94.7,85.2,270],'C608':[91.0,88.2,270]})
def body(d):
 b=env[parts[d]['footprint']['uuid']]['bounds_mm'];x,y,a=poses[d];return affinity.translate(affinity.rotate(box(*b),a,origin=(0,0)),x,y)
fails=[]
for d in ['L501','L601','C506','C606','C501','C601']:
 q=body(d)
 if q.bounds[0]<.5 or q.bounds[1]<.5 or q.bounds[2]>97.5 or q.bounds[3]>95.5:fails.append((d,'board edge',q.bounds))
 for c in cc:
  if c['layer']!=1 or c['des']==d:continue
  if q.distance(body(c['des']))<.25:fails.append((d,c['des'],'top body clearance',round(q.distance(body(c['des'])),3)))
 for r in docs[parts[d]['footprint']['uuid']]['records']:
  if r['header']['type']!='PAD':continue
  t=r['data']
  if not (t.get('hole') or {}).get('width',0):continue
  x,y,a=poses[d];u=t['centerX']*.0254;v=t['centerY']*.0254;pad=Point(x+u,y+v).buffer(max(t['defaultPad']['width'],t['defaultPad']['height'])*.0254/2+.25)
  for c in cc:
   if c['layer']==2 and pad.intersects(body(c['des'])):fails.append((d,c['des'],'new capacitor throughpad vs back body'))
for d in ['C507','C508','C607','C608']:
 q=body(d)
 if q.bounds[0]<.5 or q.bounds[1]<.5 or q.bounds[2]>97.5 or q.bounds[3]>95.5:fails.append((d,'board edge'))
 for c in cc:
  if c['layer']==2 and c['des']!=d and q.distance(body(c['des']))<.25:fails.append((d,c['des'],'back body'))
print('fails',fails)
(p/'a_shorter_switch_loop_trial.json').write_text(json.dumps({'poses':{d:poses[d] for d in ['L501','L601','C506','C606','C501','C601','C507','C508','C607','C608']},'failures':fails,'state':'offline trial only'},indent=2),encoding='utf-8')

if not fails:
 rows=[{'id':parts[d]['id'],'des':d,'x_mm':q[0],'y_mm':q[1],'rotation':q[2]} for d,q in poses.items() if d in ['L501','L601','C506','C606','C501','C601','C507','C508','C607','C608']]
 code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(rows)+";const moved=[];for(const q of plan){let c=await eda.pcb_PrimitiveComponent.get(q.id);if(!c||c.getState_Designator()!==q.des)throw Error('Identity');c=c.toAsync();c.setState_X(q.x_mm/.0254);c.setState_Y(q.y_mm/.0254);c.setState_Rotation(q.rotation);await c.done();await new Promise(r=>setTimeout(r,220));moved.push(q.des);}await eda.pcb_Document.save();return {moved};"
 (p/'apply_a_shorter_switch_loop.js').write_text(code,encoding='utf-8')

