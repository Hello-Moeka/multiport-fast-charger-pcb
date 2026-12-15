import json
from pathlib import Path
p=Path('design');a=json.loads(json.loads((p/'a_output_identity_netlist.json').read_text(encoding='utf-8'))['result']['netlist']);b=json.loads(json.loads((p/'a_output_pcb_netlist_sync_response.json').read_text(encoding='utf-8'))['result']['after']);aa=a['components'];bb=b['components'];print('keys',len(aa),len(bb),set(aa)-set(bb),set(bb)-set(aa));out=[]
for k,c in aa.items():
 if k not in bb:continue
 d=bb[k];pd={x:[c['props'].get(x),d['props'].get(x)] for x in set(c['props'])|set(d['props']) if c['props'].get(x)!=d['props'].get(x)};nd={n:[q.get('net'),d.get('pinInfoMap',{}).get(n,{}).get('net')] for n,q in c.get('pinInfoMap',{}).items() if q.get('net')!=d.get('pinInfoMap',{}).get(n,{}).get('net')}
 if pd or nd:out.append({'des':c['props']['Designator'],'properties':pd,'nets':nd})
(p/'a_output_netlist_diff.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(out,ensure_ascii=False)[:3500])
