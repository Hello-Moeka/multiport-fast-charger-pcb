"""Electrical placement screening from actual native pad coordinates.

Distances are straight-line lower bounds, not routed lengths. Screening limits
are engineering review targets, not manufacturer pass/fail specifications.
"""
import json,math
from pathlib import Path
root=Path(__file__).resolve().parent
raw=json.loads((root/'native_pad_positions_before_electrical_audit.json').read_text(encoding='utf-8'))['result']
parts={p['des']:p for p in raw}
rows=[]
def points(des,number=None,net=None):
    return [(p['x']*.0254,p['y']*.0254) for p in parts[des]['pads'] if (number is None or str(p['number'])==str(number)) and (net is None or p['net']==net)]
def distance(a,b):return min(math.dist(x,y) for x in a for y in b)
def check(group,item,a,b,limit,reason):
    v=distance(a,b);rows.append({'group':group,'item':item,'straight_line_mm':round(v,3),'review_target_mm':limit,'needs_review':v>limit,'reason':reason})
for i in range(1,7):
    b=i*100;g=f'C{i}' if i<5 else f'A{i-4}'
    ic=f'U{b+1}';qh=f'Q{b+1}';ql=f'Q{b+2}';out=f'Q{b+3}';p=f'J{b+1}'
    # Driver pin names differ between chips; use the verified net names.
    for suffix,q in [('HG',qh),('LG',ql)]:
        check(g,'gate_'+suffix,points(ic,net=g+'_'+suffix),points(q,number=4),3,'High-frequency gate drive and its source return must stay short and coupled')
    vin_num='22' if i<5 else '6'
    for n in [b+5,b+10,b+11,b+12]:
        d=f'C{n}'
        shared={p['net'] for p in parts[d]['pads']}&{p['net'] for p in parts[ic]['pads']}
        shared.discard('GND');shared.discard('')
        for net in shared:
            check(g,d+'_to_'+net,points(d,net=net),points(ic,net=net),2,'IC VIN/VDD/bootstrap local loop and ground return; package spacing must also be checked')
    for n in [b+3,b+4]:
        d=f'C{n}';check(g,d+'_VIN_to_high_FET',points(d,net=g+'_VIN'),points(qh,net=g+'_VIN'),3,'Input high-frequency hot loop; positive and ground legs must be evaluated together')
        check(g,d+'_GND_to_low_FET',points(d,net='GND'),points(ql,net='GND'),3,'Input high-frequency hot-loop return')
    for n in [b+6,b+7,b+8]:
        d=f'C{n}';check(g,d+'_to_inductor_VOUT',points(d,net=g+'_VOUT'),points(f'L{b+1}',net=g+'_VOUT'),6,'Converter output bank belongs at inductor return, distinct from post-switch connector bypass')
    sh=f'R{b+1}'
    for suffix in (['VOUT','CSN'] if i<5 else ['VOUT','VBUS']):
        check(g,'shunt_'+suffix+'_to_IC',points(sh,net=g+'_'+suffix),points(ic,net=g+'_'+suffix),8,'Dedicated Kelvin sense pair; do not share the load-current voltage drop')
    source=points(out,net=g+'_VBUS') if i<5 else points(sh,net=g+'_VBUS')
    check(g,'output_path_to_connector',source,points(p,net=g+'_VBUS'),20,'Long high-current output run requires wide planes, connector-end bypass and separate voltage sensing')
    vb=[d for d,c in parts.items() if d.startswith('C') and any(a['net']==g+'_VBUS' for a in c['pads'])]
    if vb:
        nearest=min((distance(points(d,net=g+'_VBUS'),points(p,net=g+'_VBUS')),d) for d in vb)
        rows.append({'group':g,'item':'connector_post_switch_bypass','capacitor':nearest[1],'straight_line_mm':round(nearest[0],3),'review_target_mm':5,'needs_review':nearest[0]>5,'reason':'Post-switch VBUS must have a capacitor close to the socket; pre-switch VOUT bank is not a substitute'})
    else:
        rows.append({'group':g,'item':'connector_post_switch_bypass','needs_review':True,'reason':'No post-switch connector VBUS capacitor present in current schematic'})
    # Filtering and sensitive nodes on either face are checked separately.
    for d,c in parts.items():
        if not d.startswith(('R','C')) or not b<=int(''.join(filter(str.isdigit,d)))<b+100:continue
        for suffix in ['COMP','COMP_RC','NTC','VBUS_SENSE','FB','DP','DM','CC1','CC2']:
            net=g+'_'+suffix
            if any(p['net']==net for p in c['pads']) and any(p['net']==net for p in parts[ic]['pads']):
                check(g,d+'_sensitive_'+suffix,points(d,net=net),points(ic,net=net),4,'Keep sensitive filters/feedback close to their pins and away from SW copper and inductors')
# Fan supply and input entry are part of the same audit.
for d,net,limit in [('C701','BUS_32V_FUSED',3),('C702','BUS_32V_FUSED',3),('C705','AUX_BST',2),('R702','AUX_FB',3),('R703','AUX_FB',3),('R704','AUX_SW',3)]:
    check('FAN',d+'_'+net,points(d,net=net),points('U701',net=net),limit,'LM5164 local input/bootstrap/feedback layout')
check('FAN','output_cap_to_inductor',points('C703',net='FAN_12V'),points('L701',net='FAN_12V'),6,'Output power loop and feedback pickoff')
for d in ['C1404','C1405']:
    check('INPUT',d+'_to_XT60',points(d,net='BUS_32V_FUSED'),points('J1401',net='MAIN_IN_RAW'),25,'Main supply decoupling distance; actual fuse/TVS/copper order is determined during routing')
issues=[r for r in rows if r['needs_review']]
out={'stage':'screening_not_signoff','components_screened':len(parts),'checks':rows,'review_items':len(issues),'issues':issues,'limitations':['Distances are lower bounds; ground loop inductance, coupling, impedance and vias require route-level review','No tracks/pours exist yet','Not every small part has a universal numerical distance limit','Six port end bypass and controller gate loop placement require correction before routing']}
(root/'electrical_placement_audit_initial.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('Checks',len(rows),'review items',len(issues))
for r in issues:print(r['group'],r['item'],r.get('straight_line_mm','missing'))
