import json
from pathlib import Path
p=Path(__file__).resolve().parent
parts={c['des']:c for c in json.loads((p/'native_pad_positions_after_core.json').read_text(encoding='utf-8'))['result']}
def point(d,net=None,num=None):
 q=next(q for q in parts[d]['pads'] if (net is None or q['net']==net) and (num is None or str(q['number'])==str(num)))
 return [q['x']*.0254,q['y']*.0254]
out=[]
for i in range(1,7):
 group=f'C{i}' if i<5 else f'A{i-4}';b=i*100
 for suffix,num in [('HG',1),('LG',2)]:
  net=group+'_'+suffix;a=point(f'U{b+1}',net=net);z=point(f'Q{b+num}',num=4)
  if suffix=='HG' and i<5:
   x=a[0]-1.04;path=[a,[x,a[1]],[x,z[1]],z]
  elif suffix=='HG':path=[a,[z[0],a[1]],z]
  else:
   x=a[0]-.6;path=[a,[x,a[1]],[x,z[1]],z]
  out.append({'net':net,'layer':1,'width_mm':.18,'path_mm':path,'source':f'U{b+1}','target':f'Q{b+num}.4','length_mm':sum(abs(q[0]-r[0])+abs(q[1]-r[1]) for q,r in zip(path,path[1:]))})
(p/'gate_route_plan.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
for i in range(1,7):
 group=[r for r in out if r['source']==f'U{i*100+1}']
 s="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');\nconst plan="+json.dumps(group)+";\n"+'''const created=[];for(const r of plan){const existing=await eda.pcb_PrimitiveLine.getAll(r.net,r.layer);for(let i=1;i<r.path_mm.length;i++){const a=r.path_mm[i-1],b=r.path_mm[i];if(Math.hypot(a[0]-b[0],a[1]-b[1])<.001)continue;
if(existing.some(q=>Math.max(Math.abs(q.getState_StartX()*.0254-a[0]),Math.abs(q.getState_StartY()*.0254-a[1]),Math.abs(q.getState_EndX()*.0254-b[0]),Math.abs(q.getState_EndY()*.0254-b[1]),Math.abs(q.getState_Width()*.0254-r.width_mm))<.003))continue;
const line=await eda.pcb_PrimitiveLine.create(r.net,r.layer,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,r.width_mm/.0254,false);if(!line)throw Error('Track failed');created.push({net:r.net,id:line.getState_PrimitiveId()});}}await eda.pcb_Document.save();return {created};'''
 # API names the line width state LineWidth, as documented in the interface.
 s=s.replace('getState_Width()', 'getState_LineWidth()')
 (p/f'route_gates_{i}.js').write_text(s,encoding='utf-8')
print('Prepared 12 gate routes; lengths mm:',[(r['net'],round(r['length_mm'],2)) for r in out])
