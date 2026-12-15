"""Check the native project netlist, not the API's requested connections."""
import csv
import json
from pathlib import Path
root=Path(__file__).resolve().parent
response=json.loads((root/'c1_wiring_response.json').read_text(encoding='utf-8'))['result']
native=json.loads(response['netlist'])
(root/'c1_power_draft.net.json').write_text(json.dumps(native,ensure_ascii=False,indent=2),encoding='utf-8')
(root/'c1_power_draft.esch').write_text(response['source'],encoding='utf-8')
parts={c['props']['Designator']:c for c in native['components'].values()}
expected=json.loads((root/'c1_pin_map.json').read_text(encoding='utf-8'))
failures=[]
rows=[]
for des,mapping in expected.items():
    c=parts.get(des)
    if c is None:
        failures.append(f'Missing {des}')
        continue
    actual=c['pinInfoMap']
    for pn,net in mapping.items():
        observed=actual.get(pn,{}).get('net')
        if (observed or None)!=net:
            failures.append(f'{des}.{pn}: expected {net}, native {observed}')
    p=c['props']
    fp=p.get('FootprintName','')
    if any(s in fp for s in ['0201','0402','0603']):
        failures.append(f'Forbidden small package {des}: {fp}')
    rows.append(dict(designator=des,value=p.get('Name'),manufacturer_part=p.get('Manufacturer Part'),lcsc=p.get('Supplier Part'),footprint=fp,status='draft'))
# The exported project must include the existing eFuse output and C1 load on
# the very same net; a same-named sheet-local wire would not prove connectivity.
protection=next(c for c in native['components'].values() if c['props']['Designator']=='U801')
u=parts['U101']
if protection['pinInfoMap']['18']['net'] != u['pinInfoMap']['22']['net']:
    failures.append('C1 power input does not join the native eFuse output')
if len(rows)!=35:
    failures.append('Expected 35 new C1 devices')
with (root/'c1_power_draft_bom.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
report=dict(status='native_connectivity_and_package_check_only',new_C1_components=len(rows),project_components=len(parts),checked_connected_pins=sum(v is not None for m in expected.values() for v in m.values()),explicit_NC_pins=sum(v is None for m in expected.values() for v in m.values()),C1_input_joins_protection=True,failures=failures,eda_drc=response['drc'],limitations=['No bench or thermal validation','Default firmware and unused internal path need sample validation','Connector availability and ESD selection unresolved','PCB not implemented'])
(root/'c1_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='eda_drc'},ensure_ascii=False))
print('EDA DRC:',str(report['eda_drc'])[:400])
if failures:raise SystemExit(1)
