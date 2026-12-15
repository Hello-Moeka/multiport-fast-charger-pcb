"""Read-only rigid-cell compression screen, not a manufacturing/route signoff."""
import json,math,itertools
from pathlib import Path
from shapely.geometry import box
from shapely import affinity
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
parts=read('pcb_six_output_gates_current.json')['result']['components']
env=read('electrical_geometry_audit.json')['footprint_envelopes']
shapes={}
for c in parts:
 b=env[c['footprint']['uuid']]['bounds_mm']
 g=box(*b)
 if c['layer']==2:g=affinity.scale(g,1,-1,origin=(0,0))
 g=affinity.rotate(g,c['rotation'],origin=(0,0))
 shapes[c['des']]=affinity.translate(g,c['x']*.0254,c['y']*.0254)
def group(c):
 d=c['des'];n=int(''.join(filter(str.isdigit,d)))
 # Socket and local output bypass positions remain fixed during this screen.
 if d in ['J101','J201','J301','J401','J501','J601','C121','C221','C321','C421','C519','C619']:return 0
 if 100<=n<700:return n//100
 if d in ['F801','F901','F1001','F1101','F1201','F1301']:return int(d[1:])//100-7
 if 700<=n<800:return 7
 if n>=1400:return 14
 return 0
groups={c['des']:group(c) for c in parts};layers={c['des']:c['layer'] for c in parts}
keys=list(shapes)
baseline={}
for i,d in enumerate(keys):
 for e in keys[i+1:]:
  if layers[d]==layers[e]:baseline[(d,e)]=shapes[d].distance(shapes[e])
def screen(dx,dy):
 moved={}
 for d,g in shapes.items():
  k=groups[d];x=-dx if k in [2,4] else (-2*dx if k in [5,6,7] else 0)
  y=-dy if k in [3,4,6,14] else 0
  moved[d]=affinity.translate(g,x,y)
 bad=[]
 for (d,e),gap in baseline.items():
  if groups[d]==groups[e]:continue
  required=min(.25,gap) # Existing tight gaps are not worsened or silently accepted.
  now=moved[d].distance(moved[e])
  if now+1e-6<required:bad.append({'a':d,'b':e,'gap_mm':round(now,4),'required_mm':round(required,4)})
 w=98-2*dx;h=96-dy
 for d,g in moved.items():
  l,b,r,t=g.bounds
  ol,ob,orr,ot=shapes[d].bounds
  if l<min(.5,ol)-1e-6 or b<min(.5,ob)-1e-6 or r>w-min(.5,98-orr)+1e-6 or t>h-min(.5,96-ot)+1e-6:bad.append({'edge':d})
 return {'width_mm':w,'height_mm':h,'dx':dx,'dy':dy,'violations':bad}
trials=[screen(dx,dy) for dx,dy in itertools.product([i*.25 for i in range(13)],[i*.25 for i in range(13)])]
valid=[r for r in trials if not r['violations']]
best=min(valid,key=lambda r:r['width_mm']*r['height_mm']) if valid else None
out={'status':'read_only_rigid_cell_body_envelope_screen','parts':len(parts),'source':'pcb_six_output_gates_current.json','best_trial':best,'trials':trials,'limits':['Envelopes include body/pads; opposite-face thermal and through-hole windows still need checking.','Existing traces/fills/vias were not translated or verified; no new dimensions applied.','Cannot establish global minimum; repacking passives or rearranging power cells may improve further.']}
(p/'compact_cell_spacing_survey.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('best',best)
for dx,dy in [(1,0),(0,1),(1,1)]:
 r=screen(dx,dy);print('trial',r['width_mm'],r['height_mm'],'first conflicts',r['violations'][:6])
