import json
from pathlib import Path
root=Path(__file__).resolve().parent
observed=json.loads((root/'pcb_components_initial.json').read_text(encoding='utf-8'))['result']
net=json.loads((root/'six_power_draft.net.json').read_text(encoding='utf-8'))
expected={c['props']['Designator']:c for c in net['components'].values()}
libraries=json.loads((root/'export_library_documents.json').read_text(encoding='utf-8'))
failures=[];pads=0
actual={c['des']:c for c in observed['components']}
if set(actual)!=set(expected):failures.append(f'Designator mismatch: {set(actual)^set(expected)}')
for des,c in actual.items():
 sch=expected[des];props=sch['props']
 if c['supplierId']!=props.get('Supplier Part'):failures.append(f'{des} catalog mismatch')
 for p in c['pads']:
  pads+=1;pn=p['padNumber'];wanted=sch['pinInfoMap'].get(pn,{}).get('net') or None
  # TPS26631 footprints include four real thermal vias. The PCB API lists
  # their primitive IDs as pad numbers; verify them as GND vias, not pins.
  library=libraries[c['footprint']['uuid']]
  via=next((r for r in library['records'] if r['header']['id']==pn and r['header']['type']=='VIA'),None)
  if via and props.get('Supplier Part')=='C2866319':
   if p['net']!='GND':failures.append(f'{des} thermal via {pn} not GND')
   continue
  if (p['net'] or None)!=wanted:failures.append(f'{des} pad {pn} net mismatch')
  if pn not in sch['pinInfoMap']:failures.append(f'{des} unexpected pad {pn}')
 active=[l['id'] for l in observed['layers'] if l['type']=='SIGNAL' and l['layerStatus']]
if active!=[1,2,15,16,17,18]:failures.append('Not six active copper layers')
poly=observed['outlines'][0]['source']
size=poly[4]*0.0254
if abs(size-100)>0.001 or poly[-2:]!=poly[:2]:failures.append('Outline not closed 100mm square')
result=dict(status='import_mapping_verified_not_routed',components=len(actual),physical_pads=pads,active_copper_layers=active,outline_mm=size,failures=failures,limitations=['Placement not completed','No routing or PCB DRC sign-off','Logical six-layer setup; physical stack still requires implementation'])
(root/'pcb_import_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
if failures:raise SystemExit(1)
