import json
import re
import sys
from pathlib import Path
root=Path(__file__).resolve().parent
verification=json.loads((root/'c1_verification.json').read_text(encoding='utf-8'))
assert not verification['failures'],'C1 has not passed native connectivity verification'
number=int(sys.argv[1])
assert 2<=number<=4
source=(root/'create_c1_page.js').read_text(encoding='utf-8')
before,tail=source.split('const manifest=',1)
old_json,after=tail.split(';\nconst placed=',1)
manifest=json.loads(old_json)
for part in manifest:
    des=part['designator']
    part['designator']=des[0]+str(int(des[1:])+(number-1)*100)
    part['value']=part['value'].replace('C1',f'C{number}')
    if des=='R102':part['y']=750
    part['value']=part['value'].split(' / ')[0].replace(' 默认固件','').replace(' 固态','')
    if des=='J102':part['value']='NTC接线端'
before=before.replace('01_C1_',f'0{number}_C{number}_')
after=after.replace('C1',f'C{number}').replace('J102',f'J{number}02')
code=before+'const manifest='+json.dumps(manifest,ensure_ascii=False)+';\nconst placed='+after
(root/f'create_c{number}_page.js').write_text(code,encoding='utf-8')
(root/f'c{number}_component_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
placement_file=root/f'c{number}_placement_response.json'
if placement_file.exists():
    page=json.loads(placement_file.read_text(encoding='utf-8'))['result']['page']
    wiring=(root/'wire_c1_page.js').read_text(encoding='utf-8')
    wiring=wiring.replace('7a63fffd1e96f4ee',page)
    # Rewrite only quoted designator strings and channel net strings; preserve
    # manufacturer, supplier and library identifiers.
    wiring=re.sub(r'"([UQCLRJ])([12][0-9]{2})"',lambda m:json.dumps(m[1]+str(int(m[2])+(number-1)*100)),wiring)
    wiring=wiring.replace("des==='U101'",f"des==='U{number}01'").replace('C1_',f'C{number}_')
    wiring=wiring.replace('c1_power_draft',f'c{number}_power_draft')
    (root/f'wire_c{number}_page.js').write_text(wiring,encoding='utf-8')
    original=json.loads((root/'c1_pin_map.json').read_text(encoding='utf-8'))
    mapping={des[0]+str(int(des[1:])+(number-1)*100):{pn:(net.replace('C1_',f'C{number}_') if net else None)for pn,net in pins.items()} for des,pins in original.items()}
    (root/f'c{number}_pin_map.json').write_text(json.dumps(mapping,ensure_ascii=False,indent=2),encoding='utf-8')
print(f'Prepared C{number} creation'+(' and wiring' if placement_file.exists() else ''))
