"""Audit the independently exported native netlist, including unintended cross-branch connections."""
import csv,json,itertools
from pathlib import Path
ROOT=Path(__file__).resolve().parent
export=json.loads((ROOT/'protection_draft.net.json').read_text(encoding='utf8'))
components={c['props']['Designator']:c for c in export['components'].values()}
expected=json.loads((ROOT/'protection_pin_map.json').read_text(encoding='utf8'))
manifest=json.loads((ROOT/'protection_component_manifest.json').read_text(encoding='utf8'))
expected_parts={m['designator']:m for m in manifest}
failures=[]; connected=0;nc=0; actual_nets={};rows=[]
for des,mapping in expected.items():
    c=components.get(des)
    if not c:failures.append('Missing '+des);continue
    pinmap=c['pinInfoMap']
    if set(pinmap)!=set(mapping):failures.append('Pin set mismatch '+des)
    branch=expected_parts[des]['branch']
    for pn,net in mapping.items():
        actual=pinmap.get(pn,{}).get('net')
        if actual!=(net or ''):failures.append(f'{des}.{pn}: expected {net or "NC"}, got {actual}')
        if net is None:nc+=1
        else:connected+=1;actual_nets.setdefault(actual,set()).add(branch)
    p=c['props'];fp=p.get('FootprintName','')
    if any(s in fp.upper() for s in ['0201','0402','0603']):failures.append('Small footprint '+des+' '+fp)
    if p.get('Supplier Part')!=expected_parts[des]['device']['supplierId']:failures.append('Supplier mismatch '+des)
    rows.append({'designator':des,'branch':branch,'value':p.get('Name'),'manufacturer_part':p.get('Manufacturer Part'),'lcsc':p.get('Supplier Part'),'footprint':fp,'status':'draft_not_procurement_approved'})
for net,owners in actual_nets.items():
    if len(owners)>1 and net not in ['GND','BUS_32V_PROTECTED']:failures.append('Cross-branch net '+net+' '+str(owners))
budget=json.loads((ROOT/'protection_budget.json').read_text(encoding='utf8'))
for b in budget['branches']:
    if b['normal_margin_A']<=0:failures.append('No full-load current margin '+b['port'])
def threshold_bounds(top,bottom):
    corners=[v*(1+top*rt/(bottom*rb))+leak*top*1000 for v,rt,rb,leak in itertools.product([1.176,1.224],[.999,1.001],[.999,1.001],[-100e-9,100e-9])]
    return {'nominal_V':1.2*(1+top/bottom),'min_V':min(corners),'max_V':max(corners),'includes':'2% reference, 0.1% resistors and +/-100nA leakage'}
uv=threshold_bounds(475,20.5);ov=threshold_bounds(619,22.1)
if not(uv['max_V']<30.4 and ov['min_V']>33.6 and ov['max_V']<36):failures.append('Protection window overlaps nominal bus or IC limit')
with (ROOT/'protection_draft_bom.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
drc=json.loads((ROOT/'protection_default_update_response.json').read_text(encoding='utf8'))['result']['drc']
report={'status':'native_net_connectivity_and_component_check_only','protection_components':len(expected),'whole_project_components':len(components),'connected_pins_checked':connected,'intentionally_NC_pins':nc,'cross_branch_shared_nets_allowed':['GND','BUS_32V_PROTECTED'],'UVLO_rising':uv,'OVP_rising':ov,'drc_raw_summary':drc,'failures':failures,'limitations':['DRC warning details are not exposed by the current API result; ERC is not signed off','No completed USB power channels or main input circuit','No actual six-layer PCB placement or routing','No bench verification of faults, supply transients or thermal performance','100uF bulk capacitor and MLCC are preliminary; buck-specific input filtering remains to be designed']}
(ROOT/'protection_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(report,ensure_ascii=True))
if failures:raise SystemExit(1)
