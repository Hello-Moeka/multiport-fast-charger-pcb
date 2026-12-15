import json
from pathlib import Path
from shapely.geometry import Point
from shapely import union_all
from copper_geometry import load
p=Path('design');o,s=load('copper_six_output_ground_returns.json','pcb_a_output_corrected_verified.json','pads_a_output_corrected_verified.json')
for port in ['C1','A1']:
 ids=json.loads((p/f'output_ground_return_{port}_response.json').read_text(encoding='utf-8'))['result']['created'];gids=[x['id'] for x in ids if isinstance(x,dict) and x['net']=='GND'];g=union_all([q['shape'] for q in o if q.get('id') in gids]);i=1 if port=='C1' else 5
 for d in [f'C{i}07',f'C{i}08']:
  pad=next(q for q in o if q['des']==d and q.get('number')=='2');print(port,d,'center',pad['center'],'ground region distance',g.distance(Point(pad['center'])),'pad overlap',g.intersection(pad['shape']).area,'groundgeom',g.geom_type,'gids',gids)
