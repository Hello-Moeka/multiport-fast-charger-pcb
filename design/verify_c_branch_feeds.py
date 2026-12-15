import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point,Polygon
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
o,state=load('copper_after_c_branch_feeds.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');plan=read('c_branch_power_detours_proposal.json');reports=[]
for r in plan['plans']:
 net=r['net'];merged=union_all([x['shape'].buffer(.00001) for x in o if x['net']==net and 1 in x['layers']]);groups=[merged] if merged.geom_type=='Polygon' else list(merged.geoms)
 fd=r['source'].split('.')[0];qd=r['target'].split('.')[0];source=next(x for x in o if x['des']==fd and x['net']==net);target=next(x for x in o if x['des']==qd and x.get('number')=='8' and x['shape'].area>10)
 caps=[next(x for x in o if x['des']==f'C{int(qd[1:])+k}' and x.get('number')=='1') for k in [2,3]]
 assert any(g.intersects(source['shape']) and g.intersects(target['shape']) and all(g.intersects(c['shape']) for c in caps) for g in groups),net
 reports.append({'net':net,'fuse_MOS_two_ceramics_top_connected':True})
for f in plan['fills']:
 actual=next(x for x in o if x.get('id')==f['id']);expected=Polygon(f['polygon_mm'])
 assert actual['shape'].hausdorff_distance(expected)<.005
drc=read('drc_after_c_branch_feeds.json')['result'];assert [g['name'] for g in drc['errors']]==['Connection Error'],drc['errors']
counts={k:len(state[k]) for k in state};assert counts=={'lines':409,'vias':420,'fills':75},counts
remaining=sum(len(n['list']) for g in drc['errors'] for n in g['list'])
(p/'c_branch_feeds_verified.json').write_text(json.dumps({'connections':reports,'counts':counts,'remaining_connection_entries':remaining,'native_other_errors':0},indent=2),encoding='utf-8');print(counts,'remaining',remaining,'4 fuse-MOS-ceramic groups verified')
