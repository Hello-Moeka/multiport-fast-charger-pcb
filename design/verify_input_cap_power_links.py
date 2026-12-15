import json
from pathlib import Path
from shapely import union_all
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
o,s=load('copper_after_input_cap_links.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
reports=[]
for r in read('input_cap_power_links_proposal.json')['plans']:
 merged=union_all([x['shape'].buffer(.00001) for x in o if x['net']==r['net'] and 1 in x['layers']])
 groups=[merged] if merged.geom_type=='Polygon' else list(merged.geoms)
 source=next(x for x in o if x['des']==r['des'] and x.get('number')=='1')
 target=next(x for x in o if x['des']==r['target'] and x['net']==r['net'])
 connected=any(g.intersects(source['shape']) and g.intersects(target['shape']) for g in groups)
 assert connected,r
 reports.append({'net':r['net'],'capacitor':r['des']+'.1','fuse':r['target']+'.2','top_layer_connected':connected,'trace_width_mm':r['width_mm'],'length_mm':r['length_mm']})
d=read('drc_after_input_cap_links.json')['result'];assert [g['name'] for g in d['errors']]==['Connection Error'],d['errors']
remaining=sum(len(n['list']) for g in d['errors'] for n in g['list'])
counts={k:len(s[k]) for k in s};assert counts=={'lines':403,'vias':420,'fills':75},counts
(p/'input_cap_power_links_verified.json').write_text(json.dumps({'connections':reports,'counts':counts,'native_remaining_connection_entries':remaining,'native_clearance_hole_netlist_errors':0,'not_complete':True},indent=2),encoding='utf-8')
print(json.dumps({'counts':counts,'connections_verified':len(reports),'remaining_connections':remaining},indent=2))
