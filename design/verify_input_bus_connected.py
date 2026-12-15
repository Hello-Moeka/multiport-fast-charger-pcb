import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point,Polygon
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_six_branch_bus_connected.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');reports=[]
def check(net,names):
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
  des,num=name.split('.');candidates=[x for x in objects if x['des']==des and x.get('number')==num];assert candidates,name;x=max(candidates,key=lambda x:x['shape'].area);nodes.append(find(node(x['layers'][0],x['center'])))
 assert len(set(nodes))==1,(net,'Disconnected required pads',names,nodes)
 floating=[]
 for x in objects:
  if x['des']!='fill':continue
  key=find(node(x['layers'][0],[x['shape'].representative_point().x,x['shape'].representative_point().y]))
  if key!=nodes[0]:floating.append(x['id'])
 assert not floating,(net,'Floating power fills',floating)
 reports.append({'net':net,'verified_connected_pads':names,'floating_power_fills':floating})
check('MAIN_IN_RAW',['J1401.3','F1401.1'])
check('BUS_32V_FUSED',['F1401.2','C1402.1','C1403.1','C1404.1','C1405.1','D1401.2','R1401.1']+[fd+'.1' for fd in ['F801','F901','F1001','F1101','F1201','F1301']])
for b,fd in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101'),(500,'F1201'),(600,'F1301')]:
 net=f'C{b//100}_VIN' if b<500 else f'A{b//100-4}_VIN';names=[fd+'.2',f'Q{b+1}.8']+[f'C{b+k}.1' for k in ([1,2,3,4] if b<500 else [1,3])];check(net,names)
response=read('six_branch_bus_feeds_response.json')['result'];plans=read('six_branch_bus_feeds_applied_plan.json');geom_reports=[]
for r in response['created']:
 actual=next(x for x in o if x.get('id')==r['id']);assert actual['net']=='BUS_32V_FUSED'
 if r['type']=='fill':
  plan=next(x for x in plans['fills'] if x['fuse']==r['fuse'] and x['layer']==r['layer']);gap=actual['shape'].hausdorff_distance(Polygon(plan['polygon_mm']));assert gap<.004
  geom_reports.append({'id':r['id'],'fuse':r['fuse'],'layer':r['layer'],'hausdorff_mm':gap})
 else:
  pad=next(x for x in o if x['des']==r['fuse'] and x.get('number')=='1');assert actual['shape'].distance(pad['shape'])>.35
counts={k:len(state[k]) for k in state};assert counts=={'lines':440,'vias':510,'fills':98},counts
d=read('drc_six_branch_bus_connected.json')['result'];assert [g['name'] for g in d['errors']]==['Connection Error'],[g['name'] for g in d['errors']]
remaining=sum(len(n['list']) for g in d['errors'] for n in g['list']);assert remaining==344
active=['GND','MAIN_IN_RAW']+[f'{x}_{n}' for x in ['C1','C2','C3','C4','A1','A2'] for n in ['HG','GATE']]+[f'C{x}_CSN' for x in [1,2,3,4]]
assert not any(n['name'] in active for g in d['errors'] for n in g['list'])
(p/'input_bus_connected_verified.json').write_text(json.dumps({'reports':reports,'counts':counts,'native_remaining_connection_entries':remaining,'native_clearance_hole_netlist_errors':0,'bus_fill_geometry_match':geom_reports,'fuse_via_in_pad':False,'remaining':'VIN control and bypass, output paths, protocol/control/fan nets; full thermal and procurement qualification','whole_design_complete':False},indent=2),encoding='utf-8');print('Verified MAIN_IN_RAW, fused bus with6 fuse inputs, and6 input power blocks;440tracks510vias98fills;344connections only')
for src,dst,out in [('audit_six_kelvin_pair_connectivity.py','audit_bus_kelvin_connectivity.py','bus_kelvin_connectivity_audit.json'),('audit_six_kelvin_pair_pickups.py','audit_bus_kelvin_pickups.py','bus_kelvin_pickup_audit.json')]:
 code=(p/src).read_text(encoding='utf-8').replace('copper_six_kelvin_pairs.json','copper_six_branch_bus_connected.json').replace('six_kelvin_pair_connectivity_audit.json',out).replace('six_kelvin_pair_pickup_audit.json',out);(p/dst).write_text(code,encoding='utf-8')
