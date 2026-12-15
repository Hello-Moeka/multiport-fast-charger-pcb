import json,math
from pathlib import Path
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
actual=read('pcb_rotated_usb_verified_read.json')['result'];baseline={c['des']:c for c in read('pcb_before_rotated_ports_trial.json')['result']['components']}
proposal=read('rotated_usb_compaction_trial.json');expected={q['des']:q for q in proposal['plan']}
fail=[]
for c in actual['components']:
 d=c['des'];q=expected[d];b=baseline[d]
 if max(abs(c['x']*.0254-q['x_mm']),abs(c['y']*.0254-q['y_mm']),abs(c['rotation']-q['rotation']))>.002 or c['layer']!=q['layer']:fail.append(['pose',d])
 if any(c[k]!=b[k] for k in ['id','uniqueId','footprint','pads']):fail.append(['identity/footprint/nets',d])
expected_source=[0,0,'L',0,96/.0254,98/.0254,96/.0254,98/.0254,0,0,0]
outline=next(o for o in actual['outlines'] if o['id']=='461e85ccaeb417f5')['source']
if len(outline)!=len(expected_source) or any(a!=b if isinstance(a,str) else abs(a-b)>.002 for a,b in zip(outline,expected_source)):fail.append(['outline'])
drc=read('drc_rotated_usb_six_local_routes.json')['result'];groups={g['name']:sum(len(n['list']) for n in g['list']) for g in drc['errors']}
if set(groups)-{'Connection Error'}:fail.append(['native nonconnection errors',groups])
if len(actual['components'])!=231:fail.append(['count'])
ports=[{'des':c['des'],'position_mm':[c['x']*.0254,c['y']*.0254],'rotation':c['rotation']} for c in actual['components'] if c['des'] in ['J101','J201','J301','J401','J501','J601']]
if any(c['rotation']!=90 for c in ports) or len(ports)!=6:fail.append(['six connector orientations'])
out={'outline_mm':[98,96],'area_reduction_percent':4,'components':231,'top':sum(c['layer']==1 for c in actual['components']),'bottom':sum(c['layer']==2 for c in actual['components']),'track_count':drc['lineCount'],'via_count':drc['viaCount'],'native_DRC_groups':groups,'ports':ports,'failures':fail,'status':'placement trial verified; board routing and manufacture checks unfinished'}
(p/'rotated_usb_compaction_verified.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(out,ensure_ascii=False))
assert not fail
