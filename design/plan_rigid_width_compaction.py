"""Offline proof of a 2mm width reduction; keeps local electrical geometry rigid."""
import json
from pathlib import Path
from shapely import affinity,STRtree
from copper_geometry import load
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
parts=read('pcb_six_output_gates_current.json')['result']['components']
def group(d):
 n=int(''.join(filter(str.isdigit,d)))
 if d in ['J101','J201','J301','J401','J501','J601','C121','C221','C321','C421','C519','C619']:return 0
 if 100<=n<700:return n//100
 if d in ['F801','F901','F1001','F1101','F1201','F1301']:return n//100-7
 if 700<=n<800:return 7
 return 0
groups={c['des']:group(c['des']) for c in parts}
shift=lambda k:-1 if k in [2,4] else (-2 if k in [5,6,7] else 0)
obs,state=load('copper_kelvin_four_pairs.json','pcb_six_output_gates_current.json','pads_c_high_side_escape_shift.json')
parent=list(range(len(obs)))
def root(i):
 while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
 return i
def join(i,j):parent[root(i)]=root(j)
trees={l:STRtree([o['shape'] for o in obs if l in o['layers']]) for l in [1,2,15,16,17,18]}
indices={l:[i for i,o in enumerate(obs) if l in o['layers']] for l in trees}
contacts=set()
for layer,tree in trees.items():
 ids=indices[layer]
 for n,i in enumerate(ids):
  o=obs[i]
  for z in tree.query(o['shape'].buffer(.002)):
   j=ids[int(z)]
   if j<=i or o['net']!=obs[j]['net']:continue
   if o['shape'].distance(obs[j]['shape'])<=.002:join(i,j);contacts.add((i,j))
anchors={}
for i,o in enumerate(obs):
 if o['des'] in groups:anchors.setdefault(root(i),set()).add(shift(groups[o['des']]))
conflicts=[];deltas=[]
for i,o in enumerate(obs):
 if o['des'] in groups:deltas.append(shift(groups[o['des']]));continue
 a=anchors.get(root(i),set())
 if len(a)>1:conflicts.append({'id':o['id'],'net':o['net'],'shifts':sorted(a)});deltas.append(0);continue
 if a:deltas.append(next(iter(a)));continue
 # Floating copper retains its local cell translation; source contacts are audited below.
 net=o['net'];k=int(net[1]) if net.startswith('C') and net[1:2].isdigit() else (int(net[1])+4 if net.startswith('A') and net[1:2].isdigit() else None)
 if k is not None:deltas.append(shift(k));continue
 candidates=[q for q in obs if q['des'] in groups and q['net']==net and set(q['layers'])&set(o['layers'])]
 q=min(candidates,key=lambda q:o['shape'].distance(q['shape']))
 deltas.append(shift(groups[q['des']]))
moved=[affinity.translate(o['shape'],deltas[i],0) for i,o in enumerate(obs)]
# Trim only local power-fill fringes that enter newly compressed foreign pad margins.
fill_repairs=[]
for i,o in enumerate(obs):
 if o['des']!='fill':continue
 cuts=[]
 for j,q in enumerate(obs):
  if q['des'] not in groups or q['net']==o['net'] or not set(o['layers'])&set(q['layers']) or deltas[i]==deltas[j]:continue
  if moved[i].distance(moved[j])<.254:cuts.append(moved[j].buffer(.258))
 if not cuts:continue
 from shapely import union_all
 new=moved[i].difference(union_all(cuts))
 if new.is_empty:raise ValueError('Fill removed '+o['id'])
 row=next(f for f in state['fills'] if f['id']==o['id'])
 # API strokes the polygon by half its line width; convert back to un-stroked polygon.
 core=new.buffer(-row['width']*.0254/2)
 polygons=list(core.geoms) if core.geom_type=='MultiPolygon' else [core]
 if any(q.interiors for q in polygons):raise ValueError('Unsupported fill hole '+o['id'])
 fill_repairs.append({'id':o['id'],'net':o['net'],'layer':row['layer'],'width':row['width'],'polygons_mm':[list(q.exterior.coords) for q in polygons]})
 moved[i]=new
lost=[]
for i,j in contacts:
 if deltas[i]!=deltas[j] and moved[i].distance(moved[j])>.002:lost.append([i,j])
violations=[]
for layer in trees:
 ids=indices[layer];tree=STRtree([moved[i] for i in ids])
 for n,i in enumerate(ids):
  for z in tree.query(moved[i].buffer(.254)):
   j=ids[int(z)]
   if j<=i or obs[i]['net']==obs[j]['net'] or deltas[i]==deltas[j]:continue
   requirement=.254 if 'fill' in [obs[i]['des'],obs[j]['des']] else .18
   old=obs[i]['shape'].distance(obs[j]['shape']);new=moved[i].distance(moved[j])
   if new+1e-5<min(old,requirement):violations.append({'a':obs[i].get('id',obs[i]['des']),'b':obs[j].get('id',obs[j]['des']),'layer':layer,'old_gap':old,'new_gap':new,'required':min(old,requirement)})
cop=[{'id':o['id'],'kind':o['des'],'net':o['net'],'dx_mm':deltas[i]} for i,o in enumerate(obs) if o['des'] in ['track','via','fill'] and deltas[i]]
comp=[{'id':c['id'],'des':c['des'],'dx_mm':shift(groups[c['des']]),'old_x':c['x'],'old_y':c['y'],'rotation':c['rotation'],'layer':c['layer'],'uniqueId':c['uniqueId'],'footprint':c['footprint']['uuid']} for c in parts if shift(groups[c['des']])]
out={'status':'offline_candidate_not_applied','outline_mm':[96,96],'component_translations':comp,'copper_translations':cop,'fill_repairs':fill_repairs,'anchor_conflicts':conflicts,'lost_existing_contacts':lost,'foreign_gap_regressions':violations,'limitations':['Native pours not modeled; rebuild and native DRC required.','Mechanical thermal/through-hole windows must also follow local cells and be checked.','Not a proof of global minimum.']}
env=read('electrical_geometry_audit.json')['footprint_envelopes']
from shapely.geometry import box
bodies={}
for c in parts:
 b=box(*env[c['footprint']['uuid']]['bounds_mm'])
 if c['layer']==2:b=affinity.scale(b,1,-1,origin=(0,0))
 bodies[c['des']]=affinity.translate(affinity.rotate(b,c['rotation'],origin=(0,0)),c['x']*.0254,c['y']*.0254)
body_fail=[];thermal_fail=[];edges=[]
for ni,c in enumerate(parts):
 d=c['des'];a=bodies[d];an=affinity.translate(a,shift(groups[d]),0)
 l,b,r,t=an.bounds;ol,ob,orr,ot=a.bounds
 if l<min(.5,ol)-1e-6 or b<min(.5,ob)-1e-6 or r>96-min(.5,98-orr)+1e-6 or t>96-min(.5,96-ot)+1e-6:edges.append(d)
 for e in parts[ni+1:]:
  name=e['des']
  if c['layer']!=e['layer'] or shift(groups[d])==shift(groups[name]):continue
  old=a.distance(bodies[name]);new=an.distance(affinity.translate(bodies[name],shift(groups[name]),0))
  if new+1e-6<min(.25,old):body_fail.append([d,name,old,new])
 if c['layer']!=2:continue
 for i,o in enumerate(obs):
  if o['des'] not in groups or o['des']==d:continue
  thermal=(o['des'].startswith(('Q','U')) and len(o['layers'])==1 and o['shape'].area>=4)
  through=len(o['layers'])==6
  if not (thermal or through):continue
  old=a.distance(o['shape']);new=an.distance(moved[i]);required=.25 if thermal else .1
  if new+1e-6<min(old,required):thermal_fail.append([d,o['des'],o.get('number'),old,new])
out.update({'body_gap_regressions':body_fail,'thermal_window_regressions':thermal_fail,'edge_regressions':edges})
(p/'rigid_width_compaction_proposal.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('moving',len(comp),'parts',len(cop),'copper; conflicts',len(conflicts),'lost',len(lost),'gap regressions',len(violations));print('first',violations[:5],conflicts[:3])
print('body',body_fail[:5],'thermal',thermal_fail[:5],'edges',edges)
