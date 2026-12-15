import csv
import json
from pathlib import Path
root=Path(__file__).resolve().parent
response=json.loads((root/'four_c_snapshot.json').read_text(encoding='utf-8'))['result']
native=json.loads(response['netlist'])
(root/'four_c_power_draft.net.json').write_text(json.dumps(native,ensure_ascii=False,indent=2),encoding='utf-8')
parts={c['props']['Designator']:c for c in native['components'].values()}
failures=[];rows=[];per_channel=[]
for channel in range(1,5):
    expected=json.loads((root/f'c{channel}_pin_map.json').read_text(encoding='utf-8'))
    connected=0;nc=0
    for des,pins in expected.items():
        c=parts.get(des)
        if c is None:failures.append(f'Missing {des}');continue
        for pn,net in pins.items():
            observed=c['pinInfoMap'].get(pn,{}).get('net') or None
            if observed!=net:failures.append(f'{des}.{pn}: expected {net}, native {observed}')
            connected+=net is not None;nc+=net is None
        p=c['props'];fp=p.get('FootprintName','')
        if any(t in fp for t in ['0201','0402','0603']):failures.append(f'Small package {des}: {fp}')
        rows.append(dict(channel=f'C{channel}',designator=des,value=p.get('Name'),manufacturer_part=p.get('Manufacturer Part'),lcsc=p.get('Supplier Part'),footprint=fp,status='draft'))
    u=parts[f'U{channel}01'];protect=parts[f'U{channel*100+701}']
    if u['pinInfoMap']['22']['net']!=protect['pinInfoMap']['18']['net']:
        failures.append(f'C{channel} input does not join its own protection output')
    per_channel.append(dict(channel=f'C{channel}',devices=len(expected),connected_pins=connected,NC_pins=nc))
# Check for native cross-channel joins, regardless of the chosen net's name.
owners={}
for row in rows:
    for pin in parts[row['designator']]['pinInfoMap'].values():
        net=pin.get('net')
        if net:owners.setdefault(net,set()).add(row['channel'])
for net,channels in owners.items():
    if len(channels)>1 and net!='GND':failures.append(f'Unexpected shared C-channel net {net}: {channels}')
with (root/'four_c_power_draft_bom.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
report=dict(status='native_connectivity_and_package_check_only',channels=per_channel,new_C_components=len(rows),project_components=len(parts),shared_C_nets=[net for net,channels in owners.items() if len(channels)>1],failures=failures,eda_drc=response['drc'],limits=['No complete ERC sign-off','No PCB routing or thermal proof','Default firmware and unused internal paths require sample tests','12 external polymer capacitors; layout fit and startup validation pending','Off-board 104AT-2 NTCs are additional BOM items'])
(root/'four_c_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ['eda_drc','limits']},ensure_ascii=False))
print('EDA DRC',response['drc'])
if failures:raise SystemExit(1)
