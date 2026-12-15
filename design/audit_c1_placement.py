"""Native placement verification with conservative copper/body AABBs."""
import json,math
from pathlib import Path
r=Path(__file__).resolve().parent
pcb=json.loads((r/'pcb_after_c1_core.json').read_text(encoding='utf-8'))['result']['components']
geometry=json.loads((r/'pcb_geometry_audit.json').read_text(encoding='utf-8'))['footprint_envelopes']
plan=json.loads((r/'c1_power_core_placement.json').read_text(encoding='utf-8'))['result']['placed']
core={p['des']:p for p in pcb if p['des'] in [x['des'] for x in plan]}
boxes={};failures=[]
for des,c in core.items():
 b=geometry[c['footprint']['uuid']]['bounds_mm'];a=math.radians(c['rotation']);x=c['x']*.0254;y=c['y']*.0254
 pts=[(x+u*math.cos(a)-v*math.sin(a),y+u*math.sin(a)+v*math.cos(a)) for u,v in [(b[0],b[1]),(b[0],b[3]),(b[2],b[1]),(b[2],b[3])]]
 box=[min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)];boxes[des]=box
 if c['layer']!=1:failures.append('Unexpected bottom-side part '+des)
 if box[0]<.5 or box[1]<.5 or box[2]>99.5 or box[3]>99.5:failures.append('Outside provisional outline '+des)
dist=[]
for i,(d,b) in enumerate(boxes.items()):
 for e,k in list(boxes.items())[i+1:]:
  dx=max(b[0]-k[2],k[0]-b[2],0);dy=max(b[1]-k[3],k[1]-b[3],0)
  if min(b[2],k[2])>max(b[0],k[0])+1e-6 and min(b[3],k[3])>max(b[1],k[1])+1e-6:failures.append('Envelope overlap '+d+' '+e)
  dist.append((round(math.hypot(dx,dy),3),d,e))
out={'core_parts':len(core),'bounds_mm':boxes,'nearest_envelope_pairs_mm':sorted(dist)[:8],'failures':failures,'status':'partial_electrical_placement_unrouted','limitations':['Only 13 C1 core parts are placed; remaining parts and other channels are still unplaced','AABB distances are conservative envelope geometry, not DRC or pad-to-pad electrical clearance','Power loop, gate routing and thermal transfer require completed copper and verification']}
(r/'c1_placement_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in out.items() if k!='bounds_mm'},ensure_ascii=False))
if failures:raise SystemExit(1)
