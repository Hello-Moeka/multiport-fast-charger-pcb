import json
from pathlib import Path
from shapely.geometry import Polygon,Point
from shapely import union_all
p=Path('design');d=json.loads((p/'sw_power_four_c_proposal.json').read_text(encoding='utf-8'));out=[]
for r in d['plans']:
 for f in r['fills']:
  shape=union_all([Polygon(q) for q in f['polygons_mm']]);via=r['vias_mm'];hs=via[:-9];ls=via[-9:]
  if f['kind']!='INNER_SW':continue
  widest=0
  for radius in [v/20 for v in range(1,31)]:
   core=shape.buffer(-radius);pieces=[core] if core.geom_type=='Polygon' else list(core.geoms)
   if any(any(q.covers(Point(v)) for v in hs) and any(q.covers(Point(v)) for v in ls) for q in pieces):widest=2*radius
  out.append({'port':r['port'],'inner_connected_corridor_width_mm_at_least':widest,'method':'polygon erosion, needs same eroded component touching a via center in each bank','limitation':'Not full-path resistance, thermal rating, hole plating capacity or high-frequency validation.'})
(p/'four_c_sw_corridor_geometry_audit.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(out)
