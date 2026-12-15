import json
from pathlib import Path
from shapely import union_all
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
o,s=load('copper_six_branch_inputs.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');reports=[]
for b,fd in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101'),(500,'F1201'),(600,'F1301')]:
 port=f'C{b//100}' if b<500 else f'A{b//100-4}';net=port+'_VIN'
 merged=union_all([x['shape'].buffer(.00001) for x in o if x['net']==net and 1 in x['layers']]);groups=[merged] if merged.geom_type=='Polygon' else list(merged.geoms)
 pads=[x for x in o if x['net']==net and x.get('number')]
 names=[fd]+[f'C{b+k}' for k in ([1,2,3,4] if b<500 else [1,3])]
 targets=[next(x for x in pads if x['des']==des) for des in names]+[next(x for x in pads if x['des']==f'Q{b+1}' and x.get('number')=='8' and x['shape'].area>10)]
 assert any(all(g.intersects(x['shape']) for x in targets) for g in groups),(net,'input disconnected')
 connected=[x['des']+'.'+x['number'] for x in targets]
 unfinished=[f'U{b+1}.VIN',f'C{b+5}.1']+([f'C{b+4}.1'] if b>=500 else [])
 reports.append({'net':net,'top_input_fuse_MOS_storage_ceramic_connected':True,'verified_pads':connected,'remaining_local_input_work':unfinished})
counts={k:len(s[k]) for k in s};assert counts=={'lines':431,'vias':420,'fills':75},counts
drc=read('drc_six_branch_inputs.json')['result'];assert [g['name'] for g in drc['errors']]==['Connection Error'],drc['errors']
remaining=sum(len(n['list']) for g in drc['errors'] for n in g['list'])
active=['GND']+[f'{x}_{n}' for x in ['C1','C2','C3','C4','A1','A2'] for n in ['HG','GATE']]+[f'C{x}_CSN' for x in [1,2,3,4]]
assert not any(n['name'] in active for g in drc['errors'] for n in g['list'])
(p/'six_branch_inputs_verified.json').write_text(json.dumps({'reports':reports,'counts':counts,'remaining_connection_entries':remaining,'native_clearance_hole_netlist_errors':0,'complete':False},indent=2),encoding='utf-8')
for src,dst,out in [('audit_six_kelvin_pair_connectivity.py','audit_six_input_kelvin_connectivity.py','six_input_kelvin_connectivity_audit.json'),('audit_six_kelvin_pair_pickups.py','audit_six_input_kelvin_pickups.py','six_input_kelvin_pickup_audit.json')]:
 code=(p/src).read_text(encoding='utf-8').replace('copper_six_kelvin_pairs.json','copper_six_branch_inputs.json').replace('six_kelvin_pair_connectivity_audit.json',out).replace('six_kelvin_pair_pickup_audit.json',out);(p/dst).write_text(code,encoding='utf-8')
print(counts,'remaining',remaining,'6 fuse-MOS-input capacitor groups verified')
