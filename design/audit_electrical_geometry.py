"""Audit native PCB pad nets and real footprint envelopes before placement.

Envelopes include component bodies and copper pads; they do not prove routing,
thermal feasibility or hand tool clearance. Circular capacitor bodies are read
from the half-circle outline rather than treating their chord as zero height.
"""
import json, math, re
from pathlib import Path
root=Path(__file__).resolve().parent
pcb=json.loads((root/'pcb_after_compact_a_inductors.json').read_text(encoding='utf-8'))['result']
docs=json.loads((root/'electrical_export_documents.json').read_text(encoding='utf-8'))
net=json.loads((root/'six_port_compact_inductors.net.json').read_text(encoding='utf-8'))
sch={c['props']['Designator']:c for c in net['components'].values()}
failures=[];checked=extra_ground=0
if len(pcb['components'])!=233:failures.append('Wrong part count')
if set(c['des'] for c in pcb['components'])!=set(sch):failures.append('Different schematic/PCB designators')
for c in pcb['components']:
 expected=sch[c['des']]['pinInfoMap'];seen=set()
 for p in c['pads']:
  num=p['padNumber'];n=p['net'] or None
  if num in expected:
   if n!=(expected[num].get('net') or None):failures.append(f"{c['des']}.{num}: PCB {n}, SCH {expected[num].get('net')}")
   checked+=1;seen.add(num)
  elif n=='GND':extra_ground+=1
  else:failures.append(f"Unexpected pad {c['des']}.{num}: {n}")
 if set(expected)-seen:failures.append('Missing pads '+c['des']+' '+str(set(expected)-seen))

def paths_box(path):
 if not path:return None
 if isinstance(path[0],list):
  bs=[paths_box(p) for p in path];return union([b for b in bs if b])
 if path[0]=='CIRCLE':
  _,x,y,r=path[:4];return [x-r,y-r,x+r,y+r]
 # Body capacitor half-circle pair, whose diameter is its first chord.
 if len(path)>=7 and path[2]=='ARC' and abs(abs(path[3])-180)<0.01:
  x,y,x2,y2=path[0],path[1],path[4],path[5];cx=(x+x2)/2;cy=(y+y2)/2;r=math.hypot(x2-x,y2-y)/2
  return [cx-r,cy-r,cx+r,cy+r]
 if isinstance(path[0],str):return None
 pts=[(path[0],path[1])];i=2
 while i<len(path):
  if path[i]=='L':i+=1
  elif path[i]=='ARC':i+=2
  elif isinstance(path[i],str):return None
  if i+1>=len(path):break
  pts.append((path[i],path[i+1]));i+=2
 return [min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)]
def union(bs):return [min(b[0] for b in bs),min(b[1] for b in bs),max(b[2] for b in bs),max(b[3] for b in bs)] if bs else None
def pad_box(b):
 p=b['defaultPad'];w=p.get('width');h=p.get('height')
 if w is None or h is None:return None
 # relativeAngle rotates the hole relative to the pad, not pad copper.
 a=math.radians(b.get('padAngle',0));dx=(abs(w*math.cos(a))+abs(h*math.sin(a)))/2;dy=(abs(w*math.sin(a))+abs(h*math.cos(a)))/2
 x=b['centerX'];y=b['centerY'];return [x-dx,y-dy,x+dx,y+dy]
footprints={};rows=[]
for c in pcb['components']:
 uid=c['footprint']['uuid']
 if uid not in footprints:
  doc=docs[uid];bodies=[];pads=[]
  for r in doc['records']:
   b=r['data'];typ=r['header']['type']
   if typ in ['POLY','FILL'] and b.get('layerId')==48:
    box=paths_box(b.get('path'))
    if box:bodies.append(box)
   elif typ=='PAD':
    box=pad_box(b)
    if box:pads.append(box)
  box=union(bodies+pads)
  if not bodies:failures.append('No body envelope '+uid)
  footprints[uid]={'name':c['footprint']['name'],'bounds_mm':[round(v*.0254,4) for v in box], 'body_bounds_mm':[round(v*.0254,4) for v in union(bodies)],'has_through_hole':any(r['header']['type']=='PAD' and (r['data'].get('hole') or {}).get('width',0)>0 for r in doc['records'])}
 f=footprints[uid];b=f['bounds_mm'];w=b[2]-b[0];h=b[3]-b[1]
 index=int(re.sub(r'\D','',c['des']))//100
 group=['','C1','C2','C3','C4','A1','A2','FAN','C1','C2','C3','C4','A1','A2','INPUT'][index]
 rows.append({'designator':c['des'],'group':group,'supplier':c['supplierId'],'footprint_uuid':uid,'width_mm':round(w,3),'height_mm':round(h,3),'body_and_pad_area_mm2':round(w*h,3)})
areas={}
for r in rows:areas[r['group']]=round(areas.get(r['group'],0)+r['body_and_pad_area_mm2'],3)
report={'parts':len(pcb['components']),'pad_entries_checked':checked,'extra_ground_pad_entries':extra_ground,'all_components_top':all(c['layer']==1 for c in pcb['components']),'failures':failures,'footprint_envelopes':footprints,'parts_geometry':rows,'sum_envelope_area_by_group_mm2':areas,'limitations':['Area sums are not packing feasibility; require hand solder clearances, routes, bus copper, mounting and heat removal','Source export can lag live PCB; footprint association checked against live PCB','Physical six-layer stack and final size are not configured']}
(root/'electrical_geometry_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ['footprint_envelopes','parts_geometry']},ensure_ascii=False))
if failures:raise SystemExit(1)
