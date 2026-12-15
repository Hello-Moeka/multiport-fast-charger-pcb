import sys,zipfile,collections
from pathlib import Path
from shapely.geometry import Point
from shapely.ops import unary_union
r=Path(__file__).resolve().parents[1];sys.path.insert(0,str(r/'scripts'));import audit_psu_v2_2_independent as A
p=A.parse_epcb2(next((r/'project').glob('*v2_2/pcb/PCB2.epcb2')));z=zipfile.ZipFile(next((r/'outputs').glob('Gerber*zip')))
m=[]
for e in ('.GTS','.GBS'):
 d=A.parse_gerber_geometry(z.read(next(n for n in z.namelist() if n.upper().endswith(e))).decode(),'pads_mask');m.extend(d['dark_geoms'])
u=unary_union(m)
g=collections.defaultdict(list)
for v in p['vias']:
 if v['drill']>.45:
  g[v['net']].append(round(u.distance(Point(v['x'],v['y']))-v['drill']/2,4))
print({k:{'count':len(vals),'min_clearance':min(vals)} for k,vals in g.items()})
