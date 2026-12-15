import json,math
from pathlib import Path
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
pcb={c['des']:c for c in read('pcb_after_compact_a_inductors.json')['result']['components']}
docs=read('electrical_export_documents.json');rows=[]
for q in read('electrical_core_placement_plan.json')['plan']:
 c=pcb[q['des']];net={str(v['padNumber']):v['net'] for v in c['pads']}
 a=math.radians(q['rotation']);co=round(math.cos(a),9);si=round(math.sin(a),9);pads=[]
 for r in docs[c['footprint']['uuid']]['records']:
  if r['header']['type']!='PAD':continue
  t=r['data'];u=t['centerX']*.0254;v=t['centerY']*.0254
  if q['layer']==2:v=-v
  pads.append({'number':str(t['num']),'net':net.get(str(t['num'])), 'x':(q['x_mm']+u*co-v*si)/.0254,'y':(q['y_mm']+u*si+v*co)/.0254})
 rows.append({'des':q['des'],'layer':q['layer'],'x':q['x_mm']/.0254,'y':q['y_mm']/.0254,'rotation':q['rotation'],'pads':pads})
(p/'predicted_electrical_core_pad_positions.json').write_text(json.dumps({'result':rows,'source':'offline_geometry_prediction_only'},ensure_ascii=False,indent=2),encoding='utf-8')
print('Predicted pad positions for',len(rows),'parts')
