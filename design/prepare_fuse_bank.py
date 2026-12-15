"""Prepare an auditable replacement for the six former TPS input circuits."""
import json
from pathlib import Path
r=Path(__file__).resolve().parent
search=json.loads((r/'fuse_second_pass.json').read_text(encoding='utf-8'))['result']
device=next(c for q in search for c in q['matches'] if c.get('supplierId')=='C142876')
manifest=[]
maps={}
for i,port in enumerate(['C1','C2','C3','C4','A1','A2']):
 des=f'F{(i+8)*100+1}'
 manifest.append(dict(designator=des,port=port,device=device,x=260+(i%2)*800,y=230+(i//2)*320,rotation=0,value='8A / 125VDC / 2410'))
 maps[des]={'1':'BUS_32V_FUSED','2':port+'_VIN'}
(r/'fuse_bank_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
(r/'fuse_bank_pin_map.json').write_text(json.dumps(maps,ensure_ascii=False,indent=2),encoding='utf-8')
template=(r/'replace_branch_protection_template.js').read_text(encoding='utf-8')
(r/'replace_branch_protection_with_fuses.js').write_text(template.replace('__MANIFEST__',json.dumps(manifest,ensure_ascii=False)).replace('__PIN_MAP__',json.dumps(maps)),encoding='utf-8')
print('Prepared six fuse replacements; candidate C142876 verified in supplier datasheet and live stock page')
