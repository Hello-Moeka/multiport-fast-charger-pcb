"""Audit the EDA-exported pins against the intended auxiliary circuit."""
import csv
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
j=json.loads((ROOT/'auxiliary_draft.net.json').read_text(encoding='utf-8-sig'))
components={c['props']['Designator']:c for c in j['components'].values()}
expected={
 'U701':{'1':'GND','2':'BUS_32V_PROTECTED','3':'BUS_32V_PROTECTED','4':'AUX_RON','5':'AUX_FB','7':'AUX_BST','8':'AUX_SW','9':'GND'},
 'L701':{'1':'AUX_SW','2':'FAN_12V'},
 'C701':{'1':'BUS_32V_PROTECTED','2':'GND'},'C702':{'1':'BUS_32V_PROTECTED','2':'GND'},
 'C703':{'1':'FAN_12V','2':'GND'},'C704':{'1':'FAN_12V','2':'GND'},
 'C705':{'1':'AUX_SW','2':'AUX_BST'},'C706':{'1':'AUX_RIPPLE','2':'FAN_12V'},
 'C707':{'1':'AUX_RIPPLE','2':'AUX_FB'},'R701':{'1':'AUX_RON','2':'GND'},
 'R702':{'1':'FAN_12V','2':'AUX_FB'},'R703':{'1':'AUX_FB','2':'GND'},
 'R704':{'1':'AUX_SW','2':'AUX_RIPPLE'},'J701':{'1':'GND','2':'FAN_12V'}
}
failures=[]
for des,pins in expected.items():
    for pn,net in pins.items():
        actual=components[des]['pinInfoMap'][pn]['net']
        if actual!=net: failures.append(f'{des}.{pn}: expected {net}, got {actual}')
for des,pn in [('U701','6'),('J701','3'),('J701','4')]:
    if components[des]['pinInfoMap'][pn]['net']: failures.append(f'{des}.{pn} should remain unconnected')
rows=[]
for des,c in components.items():
    p=c['props']
    fp=p.get('FootprintName','')
    if any(s in fp.upper() for s in ['0402','0201','0603']): failures.append(f'Too small footprint: {des} {fp}')
    rows.append({'designator':des,'value':p.get('Name'), 'manufacturer_part':p.get('Manufacturer Part'),
                 'lcsc':p.get('Supplier Part'), 'footprint':fp,'status':'draft_not_procurement_approved'})
with (ROOT/'auxiliary_draft_bom.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
report={'status':'net_connectivity_and_package_check_only','components':len(components),
        'checked_connected_pins':sum(len(p) for p in expected.values()),'failures':failures,
        'eda_drc':json.loads((ROOT/'aux_check_response.json').read_text(encoding='utf-8'))['result']['violations'],
        'limitations':['No power-stage simulation or bench validation','EDA reports 5 warnings; full ERC sign-off remains open','Main PCB and fast-charging channels incomplete']}
(ROOT/'aux_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
if failures: raise SystemExit(1)
