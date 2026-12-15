import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_after_main_input_bank.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');reports=[]
for net,names in [('MAIN_IN_RAW',['J1401.3','F1401.1']),('BUS_32V_FUSED',['F1401.2','C1402.1','C1403.1','C1404.1','C1405.1','D1401.2','R1401.1'])]:
 objects=[x for x in o if x['net']==net];regions={};parent={}
 for layer in [1,15,16,17,18,2]:
  m=union_all([x['shape'].buffer(.00001) for x in objects if layer in x['layers']]);regions[layer]=[m] if m.geom_type=='Polygon' else list(m.geoms)
  for j,g in enumerate(regions[layer]):parent[(layer,j)]=(layer,j)
 def find(k):
  while parent[k]!=k:parent[k]=parent[parent[k]];k=parent[k]
  return k
 def node(l,xy):
  keys=[(l,j) for j,g in enumerate(regions[l]) if g.covers(Point(xy))];assert len(keys)==1,(net,l,xy,keys);return keys[0]
 for x in objects:
  if len(x['layers'])<2:continue
  xy=x.get('center') or [x['shape'].centroid.x,x['shape'].centroid.y];keys=[node(l,xy) for l in x['layers']]
  for k in keys[1:]:parent[find(k)]=find(keys[0])
 nodes=[]
 for name in names:
  des,num=name.split('.');x=next(x for x in objects if x['des']==des and x.get('number')==num);nodes.append(find(node(x['layers'][0],x['center'])))
 assert len(set(nodes))==1,(net,nodes)
 reports.append({'net':net,'verified_all_layer_connected_pads':names})
d=read('drc_after_main_input_bank.json')['result'];assert [g['name'] for g in d['errors']]==['Connection Error'],d['errors']
counts={k:len(state[k]) for k in state};assert counts=={'lines':442,'vias':420,'fills':75},counts
remaining=sum(len(n['list']) for g in d['errors'] for n in g['list']);(p/'main_input_bank_verified.json').write_text(json.dumps({'reports':reports,'counts':counts,'remaining_connection_entries':remaining,'native_other_errors':0,'branch_distribution_still_pending':True},indent=2),encoding='utf-8');print(counts,'remaining',remaining,'main input raw and bank connections verified')
