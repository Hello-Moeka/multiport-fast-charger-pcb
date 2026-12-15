"""Verify the saved native netlist against converter maps and fuse topology."""
import csv,json
from pathlib import Path
r=Path(__file__).resolve().parent
native=json.loads((r/'six_port_fused.net.json').read_text(encoding='utf-8'))
parts={c['props']['Designator']:c for c in native['components'].values()}
maps={}
for port in ['c1','c2','c3','c4','a1','a2']:
 maps.update(json.loads((r/f'{port}_pin_map.json').read_text(encoding='utf-8')))
aux=json.loads((r/'aux_pin_map.json').read_text(encoding='utf-8'))
aux={d:{p:('BUS_32V_FUSED' if n=='BUS_32V_PROTECTED' else n) for p,n in m.items()} for d,m in aux.items()}
maps.update(aux)
main=json.loads((r/'main_input_fuse_conversion.json').read_text(encoding='utf-8'))['result']['map']
fuses=json.loads((r/'fuse_bank_pin_map.json').read_text(encoding='utf-8'))
maps.update(main);maps.update(fuses)
failures=[];connected=nc=0
if len(parts)!=len(native['components']):failures.append('Duplicate designator')
if set(parts)!=set(maps):failures.append('Unexpected/missing components: '+str(set(parts)^set(maps)))
def net(d,p):return parts.get(d,{}).get('pinInfoMap',{}).get(p,{}).get('net') or None
for des,mapping in maps.items():
 c=parts.get(des)
 if not c:continue
 if set(c['pinInfoMap'])!=set(mapping):failures.append('Wrong pin set '+des)
 for pn,n in mapping.items():
  if net(des,pn)!=n:failures.append(f'{des}.{pn}: {net(des,pn)} != {n}')
  connected+=n is not None;nc+=n is None
 fp=c['props'].get('FootprintName','')
 if any(x in fp.upper() for x in ['0201','0402','0603']):failures.append('Too small '+des+' '+fp)
 if any(net(des,p)=='BUS_32V_PROTECTED' for p in c['pinInfoMap']):failures.append('Obsolete bus '+des)
 if c['props'].get('Manufacturer Part','').startswith(('TPS2663','TPS1663','LM74700')):failures.append('Cancelled protection still present '+des)
if net('F1401','1')!=net('J1401','3') or net('F1401','2')!='BUS_32V_FUSED':failures.append('Incorrect main fuse path')
if net('J1401','4')!='GND' or net('D1401','1')!='GND' or net('D1401','2')!='BUS_32V_FUSED':failures.append('Wrong input/TVS polarity')
owners={}
for i,port in enumerate(['C1','C2','C3','C4','A1','A2']):
 f=f'F{(i+8)*100+1}';u=f'U{(i+1)*100+1}';p='22' if port.startswith('C') else '19'
 if net(f,'1')!='BUS_32V_FUSED' or net(f,'2')!=port+'_VIN' or net(f,'2')!=net(u,p):failures.append('Wrong branch fuse path '+port)
 for d,m in json.loads((r/f'{port.lower()}_pin_map.json').read_text(encoding='utf-8')).items():
  for pn in m:
   n=net(d,pn)
   if n:owners.setdefault(n,set()).add(port)
for n,ports in owners.items():
 if len(ports)>1 and n!='GND':failures.append('Cross-connected converters '+n)
rows=[]
for des,c in sorted(parts.items()):
 p=c['props'];rows.append(dict(designator=des,value=p.get('Name'),manufacturer_part=p.get('Manufacturer Part'),lcsc=p.get('Supplier Part'),footprint=p.get('FootprintName'),status='draft_not_for_purchase'))
with (r/'prototype_fused_bom.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
report=dict(status='native_net_connectivity_only',parts=len(parts),connected_pins=connected,nc_pins=nc,branch_fuses=len(fuses),main_input_parts=len(main),failures=failures,limitations=['Main fuse is an expensive provisional candidate; lower cost qualified stocked replacement pending','Fuse inrush, thermal derating and fault coordination unvalidated','No reverse polarity protection or rapid branch electronic isolation','XT60 corrected project holes are verified; sample mechanical fit remains untested','TVS clamp is not sufficient to guarantee buck controller input stays below 36V','No final ERC/DRC, PCB routing, six-layer physical stack-up or thermal verification','Four off-board C NTCs excluded from board BOM'])
(r/'fuse_revision_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
if failures:raise SystemExit(1)
