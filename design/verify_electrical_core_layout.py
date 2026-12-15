"""Fresh native layout and net reconciliation; not electrical/thermal signoff."""
import json, math
from pathlib import Path
root = Path(__file__).resolve().parent
read = lambda n: json.loads((root/n).read_text(encoding='utf-8'))
native = read('pcb_electrical_core_verified_read.json')['result']
parts = {c['des']: c for c in native['components']}
baseline = {c['des']: c for c in read('pcb_before_core_apply.json')['result']['components']}
plan = read('electrical_core_placement_plan.json')
expected = {p['des']: p for p in plan['plan']}
geometry = read('electrical_geometry_audit.json')['footprint_envelopes']
net = read('six_port_electrical_core.net.json')
sch = {c['props']['Designator']: c for c in net['components'].values()}
failures = []
if len(parts) != 231 or set(parts) != set(expected) or set(parts) != set(sch):
    failures.append('Part set/count mismatch')
boxes = {}
pad_entries = 0
for d, c in parts.items():
    p = expected[d]; old = baseline[d]
    if max(abs(c['x']*.0254-p['x_mm']),abs(c['y']*.0254-p['y_mm']),abs(c['rotation']-p['rotation'])) > .001:
        failures.append('Position mismatch '+d)
    if c['layer'] != p['layer']: failures.append('Side mismatch '+d)
    if c['id'] != old['id'] or c['uniqueId'] != old['uniqueId'] or c['footprint']['uuid'] != old['footprint']['uuid']:
        failures.append('Identity/footprint changed '+d)
    actual_nets = sorted((a['padNumber'], a['net'] or None) for a in c['pads'])
    old_nets = sorted((a['padNumber'], a['net'] or None) for a in old['pads'])
    if actual_nets != old_nets: failures.append('Pad nets changed '+d)
    sp = sch[d]['pinInfoMap']; seen = set()
    for a in c['pads']:
        n = a['padNumber']; value = a['net'] or None
        if n in sp:
            if value != (sp[n].get('net') or None): failures.append('Schematic net mismatch '+d+'.'+n)
            seen.add(n)
        elif value != 'GND': failures.append('Unexpected PCB pad '+d+'.'+n)
    if set(sp)-seen: failures.append('Missing schematic pins '+d)
    if c['uniqueId'] != sch[d]['props']['Unique ID']: failures.append('Schematic unique ID mismatch '+d)
    pad_entries += len(c['pads'])
    b = geometry[c['footprint']['uuid']]['bounds_mm']
    a = math.radians(c['rotation']); co,si = math.cos(a),math.sin(a)
    # Underside primitives are mirrored. All selected back passives are symmetric
    # two-terminal packages; include the reflected envelope conservatively.
    local = [(u,v) for u in [b[0],b[2]] for v in [b[1],b[3]]]
    if c['layer'] == 2: local += [(-u,v) for u,v in local]
    pp = [(c['x']*.0254+u*co-v*si,c['y']*.0254+u*si+v*co) for u,v in local]
    boxes[d] = [min(x for x,y in pp),min(y for x,y in pp),max(x for x,y in pp),max(y for x,y in pp)]
    b = boxes[d]
    if b[0] < .499 or b[1] < .499 or b[2] > 97.501 or b[3] > 99.501:
        failures.append('Outside provisional outline '+d)
    if d.startswith(('U','Q','L','RT')) and c['layer'] != 1: failures.append('Power/thermal part on back '+d)
    if c['layer'] == 2 and not d.startswith(('R','C')): failures.append('Unexpected back part '+d)
for i,(d,b) in enumerate(boxes.items()):
    for e,k in list(boxes.items())[i+1:]:
        if parts[d]['layer'] != parts[e]['layer']: continue
        if min(b[2],k[2]) > max(b[0],k[0])+1e-5 and min(b[3],k[3]) > max(b[1],k[1])+1e-5:
            failures.append('Same-side body/pad overlap '+d+' '+e)
for d,b in boxes.items():
    if parts[d]['layer'] != 2: continue
    for k in plan['thermal_windows_mm']:
        if min(b[2],k[2]) > max(b[0],k[0])+1e-5 and min(b[3],k[3]) > max(b[1],k[1])+1e-5:
            failures.append('Back part overlaps THT/thermal window '+d)
ports = []
for i,d in enumerate(['J101','J201','J301','J401','J501','J601']):
    c=parts[d];x,y=c['x']*.0254,c['y']*.0254
    w,h=(12,8) if i<4 else (18,10)
    b=[x-w/2,y-h/2,x+w/2,y+h/2]; nearest=[]
    for e,k in boxes.items():
        if e==d or parts[e]['layer']!=1: continue
        if not (e.startswith(('J','L')) or geometry[parts[e]['footprint']['uuid']]['has_through_hole']): continue
        dx=max(b[0]-k[2],k[0]-b[2],0);dy=max(b[1]-k[3],k[1]-b[3],0)
        if min(b[2],k[2])>max(b[0],k[0])+1e-5 and min(b[3],k[3])>max(b[1],k[1])+1e-5:
            failures.append('Provisional plug/tall-part overlap '+d+' '+e)
        nearest.append((round(math.hypot(dx,dy),3),e))
    ports.append({'designator':d,'center_mm':[x,y],'assumed_plug_xy_mm':[w,h],'nearest_tall_parts_mm':sorted(nearest)[:3]})
out = {'parts':len(parts),'top_parts':sum(c['layer']==1 for c in parts.values()),'bottom_parts':sum(c['layer']==2 for c in parts.values()),'pad_entries':pad_entries,'schematic_pcb_nets_match':not any('net' in f.lower() for f in failures),'six_front_ntcs':all(parts[f'RT{i*100+1}']['layer']==1 for i in range(1,7)),'provisional_outline_mm':[98,100],'ports':ports,'failures':failures,'status':'electrical_core_placement_unrouted','limitations':['No final ERC/electrical DRC or thermal signoff','Cable boot XY envelopes are provisional; actual cable samples and enclosure CAD needed','Vertical C and A ports differ in height; rear capacitor roof cannot be used as a flush port panel','Default firmware external NTC curve and OTP behavior need confirmation']}
(root/'electrical_core_layout_verified.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in out.items() if k not in ['ports','limitations']},ensure_ascii=False))
if failures: raise SystemExit(1)
