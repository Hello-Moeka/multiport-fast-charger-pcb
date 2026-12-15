import json
from pathlib import Path
p=Path('design');sch=json.loads(json.loads((p/'schematic_a_output_corrected_verified.json').read_text(encoding='utf-8'))['result'][-1]['netlist']);pcb=json.loads((p/'pcb_a_output_corrected_verified.json').read_text(encoding='utf-8'))['result']['components'];by_uid={c['uniqueId']:c for c in pcb};by_des={c['props']['Designator']:c for c in sch['components'].values()};fails=[]
assert len(by_uid)==len(pcb)==len(sch['components'])==235
for uid,c in sch['components'].items():
 b=by_uid.get(uid)
 if not b:fails.append(['missing PCB uid',uid]);continue
 if b['des']!=c['props']['Designator']:fails.append(['designator',uid])
 if b['footprint']['uuid']!=c['props']['Footprint']:fails.append(['footprint',b['des']])
 for q in b['pads']:
  n=str(q['padNumber']);expected=c['pinInfoMap'][n].get('net') or '';actual=q.get('net') or ''
  if actual!=expected:fails.append(['net',b['des'],n,expected,actual])
for ch,i in [(1,5),(2,6)]:
 port=f'A{ch}';expected={f'U{i}01':{'8':port+'_CSNA','9':port+'_VOUT','11':port+'_VBUS','23':port+'_GATE'},f'R{i}01':{'1':port+'_VOUT','2':port+'_CSNA'},f'C{i}13':{'1':port+'_VOUT','2':port+'_CSNA'},f'C{i}22':{'1':port+'_CSNA','2':'GND'},f'Q{i}04':{**{str(n):port+'_VBUS' for n in [1,2,3]},'4':port+'_GATE',**{str(n):port+'_CSNA' for n in [5,6,7,8]}}}
 for des,pins in expected.items():
  for pn,net in pins.items():
   if by_des[des]['pinInfoMap'][pn].get('net')!=net:fails.append(['manufacturer application topology',des,pn])
 f=p/f'a{ch}_pin_map.json';m=json.loads(f.read_text(encoding='utf-8'));m[f'U{i}01']['8']=port+'_CSNA';m[f'U{i}01']['23']=port+'_GATE';m[f'R{i}01']['2']=port+'_CSNA';m[f'C{i}13']['2']=port+'_CSNA';m[f'Q{i}04']=expected[f'Q{i}04'];m[f'C{i}22']=expected[f'C{i}22'];m.pop(f'C{i}02',None);f.write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8')
drc=json.loads((p/'drc_a_output_properties_verified.json').read_text(encoding='utf-8'))['result'];groups={c['name']:sum(len(n['list']) for n in c['list']) for c in drc['errors']}
if set(groups)-{'Connection Error'}:fails.append(['native DRC nonconnection errors',groups])
report={'components':235,'top':sum(c['layer']==1 for c in pcb),'bottom':sum(c['layer']==2 for c in pcb),'scope':'All native PCB pads compared to current full schematic netlist; independent A-output topology assertions from DS029 v1.7 page 11.','native_DRC':groups,'failures':fails,'limitations':['No complete routing or ERC/thermal/manufacturing qualification.','Existing SW power copper and all newly added A output components still need power-path and Kelvin routing.']}
(p/'a_output_reference_fix_verified.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');(p/'six_port_a_output_fixed.net.json').write_text(json.dumps(sch,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False));assert not fails
