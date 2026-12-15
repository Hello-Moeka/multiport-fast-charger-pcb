"""Geometric lower-bound exploration, never a routable/thermal layout signoff."""
import json,random
from pathlib import Path
root=Path(__file__).resolve().parent
a=json.loads((root/'pcb_geometry_audit.json').read_text(encoding='utf-8'))
groups={g:[p for p in a['parts_geometry'] if p['group']==g] for g in ['C1','A1']}
groups['INPUT_FAN']=[p for p in a['parts_geometry'] if p['group'] in ['INPUT','FAN']]

def split_free(free,used):
 x,y,w,h=used;out=[]
 for fx,fy,fw,fh in free:
  if x>=fx+fw or x+w<=fx or y>=fy+fh or y+h<=fy:out.append((fx,fy,fw,fh));continue
  if fx<x<fx+fw:out.append((fx,fy,x-fx,fh))
  if fx<x+w<fx+fw:out.append((x+w,fy,fx+fw-x-w,fh))
  if fy<y<fy+fh:out.append((fx,fy,fw,y-fy))
  if fy<y+h<fy+fh:out.append((fx,y+h,fw,fy+fh-y-h))
 out=list(dict.fromkeys(out))
 return [b for i,b in enumerate(out) if not any(i!=j and b[0]>=c[0]-1e-7 and b[1]>=c[1]-1e-7 and b[0]+b[2]<=c[0]+c[2]+1e-7 and b[1]+b[3]<=c[1]+c[3]+1e-7 for j,c in enumerate(out))]

def pack(items,W,H,seed):
 rng=random.Random(seed);rs=[]
 for p in items:
  # Keep copper/body envelopes clear: 1mm between large through-hole caps,
  # 1.2mm around a QFN, at least .7mm between ordinary passive envelopes.
  f=a['footprint_envelopes'][p['footprint_uuid']]
  margin=.6 if p['designator'].startswith('U') else (.5 if f['has_through_hole'] else .35)
  rs.append((p,p['width_mm']+margin*2,p['height_mm']+margin*2,margin))
 mode=seed%4
 rs.sort(key=lambda r:(r[1]*r[2] if mode==0 else max(r[1:3]) if mode==1 else min(r[1:3]) if mode==2 else r[1]+r[2])*(1+rng.uniform(-.08,.08)),reverse=True)
 free=[(.6,.6,W-1.2,H-1.2)];placed=[]
 for p,w,h,m in rs:
  candidates=[]
  for fx,fy,fw,fh in free:
   for rot,rw,rh in [(0,w,h),(90,h,w)]:
    if rw<=fw+1e-7 and rh<=fh+1e-7:
     candidates.append(((min(fw-rw,fh-rh),max(fw-rw,fh-rh),fy,fx),(fx,fy,rw,rh),rot))
  if not candidates:return None
  _,rect,rot=min(candidates);free=split_free(free,rect)
  placed.append({'designator':p['designator'],'rotation':rot,'envelope_with_clearance_mm':list(rect),'clearance_each_side_mm':m})
 return placed

def find(items,w,h):
 for seed in range(48):
  r=pack(items,w,h,seed)
  if r:return r

results=[]
for cw in [36,37,38,39,40]:
 for ch in [28,29,30,31,32]:
  c=find(groups['C1'],cw,ch)
  if not c:continue
  for ah in [32,33,34,35,36]:
   aa=find(groups['A1'],cw,ah)
   if not aa:continue
   height=2*ch+ah
   for iw in [18,19,20,21]:
    width=2*cw+iw
    if max(width,height)>100:continue
    inp=find(groups['INPUT_FAN'],iw,height)
    if inp:
     results.append({'board_width_mm':width,'board_height_mm':height,'area_mm2':width*height,'C_cell_mm':[cw,ch],'A_cell_mm':[cw,ah],'input_fan_strip_mm':[iw,height],'C1':c,'A1':aa,'INPUT_FAN':inp});break
   break
results.sort(key=lambda r:r['area_mm2'])
for cw in [28,29,30,31,32]:
 for ch in [37,38,39,40]:
  c=find(groups['C1'],cw,ch)
  if not c:continue
  for aw in [36,37,38,39,40,41,42]:
   width=2*cw+aw
   if width>100:continue
   aa=find(groups['A1'],aw,ch)
   if not aa:continue
   for ih in [18,19,20]:
    height=2*ch+ih
    if height>100:continue
    inp=find(groups['INPUT_FAN'],width,ih)
    if inp:
     results.append({'board_width_mm':width,'board_height_mm':height,'area_mm2':width*height,'C_cell_mm':[cw,ch],'A_cell_mm':[aw,ch],'input_fan_strip_mm':[width,ih],'C1':c,'A1':aa,'INPUT_FAN':inp});break
results.sort(key=lambda r:r['area_mm2'])
report={'status':'geometric_exploration_only','candidate_count':len(results),'best':results[0] if results else None,'limitations':['Not a PCB placement plan; no power-loop, gate-driver, Kelvin-sense, routing or thermal constraints in packing','Large capacitor spacing and QFN tool clearance included as geometric margins only','Mounting holes and mandatory inlet/outlet airflow space are not reserved','Input connector mating direction and USB keepouts must be enforced in the real PCB layout','Do not shrink native outline or manufacture based only on this exploration']}
(root/'topside_packing_exploration.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='best'},ensure_ascii=False))
if results:print('best geometry', {k:v for k,v in results[0].items() if k not in ['C1','A1','INPUT_FAN']})
