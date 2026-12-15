import json
from pathlib import Path
from shapely.geometry import Point
from shapely import union_all
from copper_geometry import load
p=Path('design');o,s=load('copper_six_output_ground_returns.json','pcb_a_output_corrected_verified.json','pads_a_output_corrected_verified.json');port='C1';i=1;ids=json.loads((p/f'output_ground_return_{port}_response.json').read_text(encoding='utf-8'))['result']['created'];gids=[x['id'] for x in ids if isinstance(x,dict) and x['net']=='GND'];g=union_all([q['shape'] for q in o if q.get('id') in gids]);pads=[q['center'] for q in o if q['des'] in ['C107','C108'] and q.get('number')=='2'];print('erode connectivity:')
for radius in [.01,.05,.1,.2,.3,.4,.5]:
 core=g.buffer(-radius);pieces=[core] if core.geom_type=='Polygon' else core.geoms;print(radius,any(all(q.covers(Point(xy)) for xy in pads) for q in pieces))
print('bounds',g.bounds,'vertices',len(g.exterior.coords),'poly valid',g.is_valid)
