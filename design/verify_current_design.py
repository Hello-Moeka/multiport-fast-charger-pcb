"""Audit fresh native project netlist, not API request success flags."""
import csv,json
from pathlib import Path
r=Path(__file__).resolve().parent
native=json.loads((r/'six_port_with_main_input.net.json').read_text(encoding='utf-8'))
parts={c['props']['Designator']:c for c in native['components'].values()}
if len(parts)!=len(native['components']):raise SystemExit('Duplicate designator')
maps={}
for port in ['c1','c2','c3','c4','a1','a2']:
 maps.update(json.loads((r/f'{port}_pin_map.json').read_text(encoding='utf-8')))
maps.update(json.loads((r/'protection_pin_map.json').read_text(encoding='utf-8')))
maps.update(json.loads((r/'aux_pin_map.json').read_text(encoding='utf-8')))
main=json.loads((r/'main_input_wire_response.json').read_text(encoding='utf-8'))['result']['map']
maps.update(main)
failures=[];connected=nc=0
if set(parts)!=set(maps):failures.append(f'Unexpected/missing designators: {set(parts)^set(maps)}')
for des,mapping in maps.items():
 c=parts.get(des)
 if c is None:continue
 if set(c['pinInfoMap'])!=set(mapping):failures.append('Pin set differs '+des)
 for pn,net in mapping.items():
  actual=c['pinInfoMap'].get(pn,{}).get('net') or None
  if actual!=net:failures.append(f'{des}.{pn}: expected {net}, observed {actual}')
  connected+=net is not None;nc+=net is None
 fp=c['props'].get('FootprintName','')
 if any(x in fp.upper() for x in ['0201','0402','0603']):failures.append('Too small '+des+' '+fp)
# Independent topology assertions for the newly added ideal diode / TVS stage.
def net(d,p):return parts[d]['pinInfoMap'][p].get('net') or None
for des in ['Q1401','Q1402']:
 if not(net(des,'3')==net('U1401','6')==net('F1401','2')):failures.append('Ideal-diode source/anode input mismatch')
 if not(net(des,'2')==net('U1401','4')==net('D1401','2')=='BUS_32V_PROTECTED'):failures.append('Ideal-diode drain/cathode output mismatch')
 if net(des,'1')!=net('U1401','5'):failures.append('Gate drive mismatch')
if net('D1401','1')!='GND':failures.append('TVS anode not grounded')
if net('C1401','2')!=net('U1401','6'):failures.append('VCAP capacitor not referenced to ANODE')
for i,port in enumerate(['C1','C2','C3','C4','A1','A2'],1):
 if net(f'U{i*100+701}','6')!='BUS_32V_PROTECTED':failures.append('Branch not fed from protected bus '+port)
 controller_vin='22' if port.startswith('C') else '19'
 if net(f'U{i}01',controller_vin)!=net(f'U{i*100+701}','18'):failures.append('Wrong independent branch '+port)
owners={}
for i,port in enumerate(['C1','C2','C3','C4','A1','A2'],1):
 for des,m in json.loads((r/f'{port.lower()}_pin_map.json').read_text(encoding='utf-8')).items():
  for pn in m:
   actual=net(des,pn)
   if actual:owners.setdefault(actual,set()).add(port)
for n,ps in owners.items():
 if len(ps)>1 and n!='GND':failures.append('Cross-connected converters '+n)
rows=[]
for des,c in sorted(parts.items()):
 p=c['props'];rows.append(dict(designator=des,value=p.get('Name'),manufacturer_part=p.get('Manufacturer Part'),lcsc=p.get('Supplier Part'),footprint=p.get('FootprintName'),status='draft_not_for_purchase'))
with (r/'prototype_all_321_bom.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
report=dict(status='native_net_connectivity_only',parts=len(parts),connected_pins=connected,nc_pins=nc,main_input_parts=len(main),failures=failures,limitations=['XT60 footprint differs from current supplier drawing; correct before PCB import','No ERC sign-off, routing, physical stack-up or thermal verification','Fault and hot-plug independence require bench verification','Six branch protection parts remain TPS26631 pending qualified value alternatives','Four off-board C NTCs are not included in this board BOM'])
(r/'current_design_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
if failures:raise SystemExit(1)
