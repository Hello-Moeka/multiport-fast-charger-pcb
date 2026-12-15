import json,math
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
before=read('copper_kelvin_four_pairs.json')['result']['lines'];after={r['id']:r for r in read('copper_after_width_compaction.json')['result']['lines']};moves={r['id']:r['dx_mm']/.0254 for r in read('rigid_width_compaction_proposal.json')['copper_translations']};mapping={}
for name in read('width_recovery_create_track_batches.json'):
 for r in read(Path(name).stem+'_response.json')['result']['created']:mapping[r['oldId']]=r['newId']
errors=[]
for a in before:
 b=after.get(mapping[a['id']])
 if b is None:errors.append({'missing':a['id']});continue
 delta=moves.get(a['id'],0);target={k:a[k]+(delta if k.startswith('x') else 0) for k in ['x1','x2','y1','y2']}
 err=max(abs(target[k]-b[k]) for k in target)
 if err>1e-8:errors.append({'id':a['id'],'net':a['net'],'error_mil':err,'target':target,'actual':{k:b[k] for k in target}})
print('lines',len(after),'changed',len(errors));print(json.dumps(errors[:15],indent=2))
(p/'width_track_geometry_diagnostic.json').write_text(json.dumps(errors,indent=2),encoding='utf-8')
