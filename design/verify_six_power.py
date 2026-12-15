"""Historical snapshot verifier; not current signoff. Use verify_a_output_reference_fix.py for the current A correction."""
import csv
import json
from pathlib import Path
root=Path(__file__).resolve().parent
snapshot=json.loads((root/'six_power_snapshot.json').read_text(encoding='utf-8'))['result']
native=json.loads(snapshot['netlist'])
parts={c['props']['Designator']:c for c in native['components'].values()}
failures=[];rows=[];channels=[];owners={}
for port in ['C1','C2','C3','C4','A1','A2']:
 expected=json.loads((root/f'{port.lower()}_pin_map.json').read_text(encoding='utf-8'))
 connected=nc=0
 for des,pins in expected.items():
  if des not in parts:failures.append(f'Missing {des}');continue
  c=parts[des]
  for pn,net in pins.items():
   observed=c['pinInfoMap'].get(pn,{}).get('net') or None
   if observed!=net:failures.append(f'{des}.{pn}: expected {net}, native {observed}')
   connected+=net is not None;nc+=net is None
   if observed:owners.setdefault(observed,set()).add(port)
  p=c['props'];fp=p.get('FootprintName','')
  if any(t in fp for t in ['0201','0402','0603']):failures.append(f'Small package {des}: {fp}')
  rows.append(dict(channel=port,designator=des,value=p.get('Name'),manufacturer_part=p.get('Manufacturer Part'),lcsc=p.get('Supplier Part'),footprint=fp,status='draft'))
 index=int(port[1])+ (4 if port[0]=='A' else 0)
 controller=parts[f'U{index}01']; protector=parts[f'U{index*100+701}']
 vinpn='22' if port[0]=='C' else '19'
 if controller['pinInfoMap'][vinpn]['net']!=protector['pinInfoMap']['18']['net']:failures.append(f'{port} wrong protection input join')
 if port[0]=='A':
  if controller['pinInfoMap']['26']['net']!='GND':failures.append(f'{port} old IDA pin must be GND on H')
  if controller['pinInfoMap']['23'].get('net')!=port+'_GATE':failures.append(f'{port} GATEA must drive external A output MOS per DS029 v1.7 page 11')
 channels.append(dict(port=port,devices=len(expected),connected_pins=connected,NC_pins=nc))
for net,ports in owners.items():
 if len(ports)>1 and net!='GND':failures.append(f'Unexpected shared converter net {net}: {ports}')
for page in snapshot['pages']:
 port=page['name'][3:5].lower()
 (root/f'{port}_power_draft.esch').write_text(page['source'],encoding='utf-8')
(root/'six_power_draft.net.json').write_text(json.dumps(native,ensure_ascii=False,indent=2),encoding='utf-8')
with (root/'six_power_draft_bom.csv').open('w',encoding='utf-8-sig',newline='') as f:
 writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
report=dict(status='native_connectivity_and_package_check_only',channels=channels,converter_components=len(rows),project_components=len(parts),shared_converter_nets=[net for net,ports in owners.items() if len(ports)>1],failures=failures,eda_drc=snapshot['drc'],limits=['No complete ERC sign-off','No PCB or thermal proof','Firmware and unused internal paths untested','SW3516H library aliases 26 IDA corrected by wiring to GND, 5 IDC/FLED left open','Four off-board 104AT-2 NTCs are additional BOM items'])
(root/'six_power_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ['limits']},ensure_ascii=False))
if failures:raise SystemExit(1)
