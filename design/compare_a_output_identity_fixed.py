import json
from pathlib import Path
p=Path('design');r=json.loads((p/'a_output_final_identity_response.json').read_text(encoding='utf-8'))['result'];a=json.loads(r['schematicNetlist'])['components'];b=json.loads(r['pcbNetlist'])['components'];print('keys',set(a)-set(b),set(b)-set(a));out=[]
for k,c in a.items():
 if k not in b:continue
 d=b[k];pd={x:[c['props'].get(x),d['props'].get(x)] for x in set(c['props'])|set(d['props']) if c['props'].get(x)!=d['props'].get(x) and x not in ['Symbol','PCB Layer']};nd={n:[q.get('net'),d.get('pinInfoMap',{}).get(n,{}).get('net')] for n,q in c.get('pinInfoMap',{}).items() if q.get('net')!=d.get('pinInfoMap',{}).get(n,{}).get('net')}
 if pd or nd:out.append({'des':c['props']['Designator'],'props':pd,'nets':nd})
(p/'a_output_identity_diff_remaining.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(out,ensure_ascii=False)[:3000])
