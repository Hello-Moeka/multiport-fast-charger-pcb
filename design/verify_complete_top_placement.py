"""Verify fresh native positions and connectivity; this is not electrical DRC."""
import json,math
from pathlib import Path
root=Path(__file__).resolve().parent
read=lambda n:json.loads((root/n).read_text(encoding='utf-8'))
before=read('pcb_before_complete_placement.json')['result']['components']
native=read('pcb_after_complete_top_placement.json')['result']
pcb=native['components'];old={c['des']:c for c in before};current={c['des']:c for c in pcb}
expected={r['des']:r for r in read('complete_top_placement_plan.json')['plan']}
for d,x,y in [('J101',8,36.8),('J201',41,36.8),('J301',8,77.1),('J401',41,77.1),('J1401',8.5,86.5)]:
 expected[d]['x_mm']=x;expected[d]['y_mm']=y
geometry=read('pcb_geometry_audit.json')['footprint_envelopes']
failures=[];boxes={};pad_count=0
if len(pcb)!=233 or set(old)!=set(current) or set(expected)!=set(current):failures.append('Part/designator set changed')
for d,c in current.items():
 e=expected[d]
 if max(abs(c['x']*.0254-e['x_mm']),abs(c['y']*.0254-e['y_mm']))>.001 or abs(c['rotation']-e['rotation'])>.001:failures.append('Position mismatch '+d)
 if c['layer']!=1:failures.append('Unexpected underside component '+d)
 o=old[d]
 if c['id']!=o['id'] or c['uniqueId']!=o['uniqueId'] or c['footprint']['uuid']!=o['footprint']['uuid'] or c['pads']!=o['pads']:failures.append('Identity/footprint/pad nets changed '+d)
 pad_count+=len(c['pads'])
 b=geometry[c['footprint']['uuid']]['bounds_mm'];a=math.radians(c['rotation']);co=math.cos(a);si=math.sin(a);x=c['x']*.0254;y=c['y']*.0254
 points=[(x+u*co-v*si,y+u*si+v*co) for u,v in [(b[0],b[1]),(b[0],b[3]),(b[2],b[1]),(b[2],b[3])]]
 boxes[d]=[min(t[0] for t in points),min(t[1] for t in points),max(t[0] for t in points),max(t[1] for t in points)]
 b=boxes[d]
 if b[0]<.499 or b[1]<.499 or b[2]>99.501 or b[3]>99.501:failures.append('Envelope outside provisional board '+d)
dist=[]
for i,(d,b) in enumerate(boxes.items()):
 for e,k in list(boxes.items())[i+1:]:
  dx=max(b[0]-k[2],k[0]-b[2],0);dy=max(b[1]-k[3],k[1]-b[3],0)
  if min(b[2],k[2])>max(b[0],k[0])+1e-5 and min(b[3],k[3])>max(b[1],k[1])+1e-5:failures.append('Body/pad envelope overlap '+d+' '+e)
  dist.append((round(math.hypot(dx,dy),3),d,e))
# Provisional plug housing footprint at the receptacle top height. Low SMDs
# can sit beneath plug overhang; tall caps, coils and other connectors cannot.
plug_checks=[]
for d in ['J101','J201','J301','J401','J501','J601']:
 c=current[d];x=c['x']*.0254;y=c['y']*.0254;w,h=(12,8) if d in ['J101','J201','J301','J401'] else (18,10)
 b=[x-w/2,y-h/2,x+w/2,y+h/2];near=[]
 for e,k in boxes.items():
  if e==d:continue
  if not(e.startswith(('J','L')) or geometry[current[e]['footprint']['uuid']]['has_through_hole']):continue
  dx=max(b[0]-k[2],k[0]-b[2],0);dy=max(b[1]-k[3],k[1]-b[3],0)
  if min(b[2],k[2])>max(b[0],k[0])+1e-5 and min(b[3],k[3])>max(b[1],k[1])+1e-5:failures.append('Provisional plug housing overlaps tall part '+d+' '+e)
  near.append((round(math.hypot(dx,dy),3),e))
 plug_checks.append({'port':d,'assumed_plug_section_mm':[w,h],'nearest_tall_parts':sorted(near)[:3]})
out={'parts':len(pcb),'all_parts_top':all(c['layer']==1 for c in pcb),'pad_entries_unchanged':pad_count,'identities_footprints_nets_unchanged':not any('changed' in f for f in failures),'body_and_pad_envelope_overlaps':sum(f.startswith('Body/pad') for f in failures),'nearest_envelope_pairs_mm':sorted(dist)[:18],'provisional_plug_checks':plug_checks,'failures':failures,'status':'full_top_side_initial_placement_not_routed','limitations':['No completed routes/ERC/electrical DRC/thermal validation','Provisional plug section assumptions need actual cable housing verification','Envelopes omit hand tool access, production courtyards and full 3D stack','Board size still provisional 100x100 maximum; silk deferred by user']}
(root/'complete_top_placement_verified.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in out.items() if k not in ['nearest_envelope_pairs_mm','provisional_plug_checks','limitations']},ensure_ascii=False))
if failures:raise SystemExit(1)
