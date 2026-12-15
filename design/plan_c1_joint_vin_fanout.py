import json,math
from pathlib import Path
from shapely import affinity
from shapely.geometry import LineString,Point
from copper_geometry import load
p=Path('design');o,state=load('copper_six_branch_bus_connected.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');parts=json.loads((p/'pcb_after_c34_cap_escape.json').read_text(encoding='utf-8'))['result']['components'];cap=next(c for c in parts if c['des']=='C112');old=[cap['x']*.0254,cap['y']*.0254];new=[9.3,31.1]
def pad(des,num):return next(x for x in o if x['des']==des and x.get('number')==num)
cap_pads=[]
for q in [x for x in o if x['des']=='C112']:
 shape=affinity.translate(affinity.rotate(q['shape'],-cap['rotation'],origin=old),new[0]-old[0],new[1]-old[1]);center=affinity.translate(affinity.rotate(Point(q['center']),-cap['rotation'],origin=old),new[0]-old[0],new[1]-old[1]);cap_pads.append(dict(q,shape=shape,center=[center.x,center.y]))
old_via_xy={'C1_HG':[[11.075,27.4],[10.2,31.25]],'C1_GATE':[[11.075,28.2]],'C1_SW':[[9.95,28.1]],'C1_BST':[[10.75,29.85]]};removed_vias=[]
for net,locations in old_via_xy.items():
 for xy in locations:
  v=min([v for v in state['vias'] if v['net']==net],key=lambda v:math.dist(xy,[v['x']*.0254,v['y']*.0254]));assert math.dist(xy,[v['x']*.0254,v['y']*.0254])<.02;removed_vias.append(v['id'])
removed_lines=[];gate_tail=None
for l in state['lines']:
 points=[[l['x1']*.0254,l['y1']*.0254],[l['x2']*.0254,l['y2']*.0254]]
 if l['net']=='C1_HG':removed_lines.append(l['id']);continue
 if l['net'] not in old_via_xy:continue
 touched=any(math.dist(xy,pt)<.02 for xy in old_via_xy[l['net']] for pt in points)
 if touched:
  removed_lines.append(l['id'])
  if l['net']=='C1_GATE' and l['layer']==2:gate_tail=max(points,key=lambda pt:math.dist(pt,[11.075,28.2]))
assert gate_tail is not None
vias=[{'net':n,'xy':xy,'diameter_mm':.5,'hole_mm':.3} for n,xy in [('C1_HG',[9.45,27.7]),('C1_HG',[8.32,32.5]),('C1_GATE',[10.8,27.7]),('C1_SW',[8.9,29.275]),('C1_BST',[10.75,29.95]),('C1_VIN',[10.8,28.48]),('C1_VIN',[12.7,24.8])]];segments=[]
def route(net,layer,pts,width=.16):
 for a,b in zip(pts,pts[1:]):segments.append({'net':net,'layer':layer,'a':a,'b':b,'width_mm':width})
route('C1_HG',1,[pad('U101','21')['center'],[9.9,29.0],[9.9,27.7],[9.45,27.7]])
route('C1_HG',17,[[9.45,27.7],[9.45,32.5],[8.32,32.5]])
route('C1_HG',1,[[8.32,32.5],pad('Q101','4')['center']])
route('C1_GATE',1,[pad('U101','23')['center'],[11.25,28.2],[10.8,27.7]])
route('C1_GATE',2,[[10.8,27.7],gate_tail])
route('C1_SW',1,[pad('U101','20')['center'],[8.9,29.275]])
sw=next(q for q in cap_pads if q['net']=='C1_SW');bst=next(q for q in cap_pads if q['net']=='C1_BST')
route('C1_SW',2,[[8.9,29.275],[11.5,29.275],[11.5,31.1],sw['center']])
route('C1_BST',1,[pad('U101','19')['center'],[10.75,29.95]])
route('C1_BST',2,[[10.75,29.95],[bst['center'][0],29.95],bst['center']])
route('C1_VIN',1,[pad('U101','22')['center'],[11.0,28.6004],[10.8,28.48]])
route('C1_VIN',18,[[10.8,28.48],[11.8,28.48],[11.8,24.8],[12.7,24.8]])
route('C1_VIN',2,[[12.7,24.8],pad('C105','1')['center']])
route('C1_VIN',1,[pad('C104','1')['center'],[12.7,24.8]],.25)
base=[x for x in o if x['des']!='C112' and x.get('id') not in removed_lines+removed_vias]+cap_pads
new_objects=[{'des':'proposed via','net':r['net'],'layers':[1,2,15,16,17,18],'shape':Point(r['xy']).buffer(.25,quad_segs=32),'xy':r['xy']} for r in vias]+[{'des':'proposed line','net':r['net'],'layers':[r['layer']],'shape':LineString([r['a'],r['b']]).buffer(r['width_mm']/2),'segment':r} for r in segments]
physical=[];fills=[]
for q in new_objects:
 for x in base+new_objects:
  if q is x or x['net']==q['net'] or not set(x['layers'])&set(q['layers']):continue
  gap=q['shape'].distance(x['shape']);limit=.254 if x['des']=='fill' else .18
  if gap<limit-1e-6:
   row={'new_net':q['net'],'new_kind':q['des'],'new_xy_or_segment':q.get('xy',q.get('segment')),'object':x['des'],'pad_id':x.get('number',x.get('id')),'net':x['net'],'gap_mm':gap}
   (fills if x['des']=='fill' else physical).append(row)
plan={'status':'offline_not_applied','cap':{'des':'C112','id':cap['id'],'x_mm':new[0],'y_mm':new[1],'rotation':0},'remove_lines':removed_lines,'remove_vias':removed_vias,'vias':vias,'segments':segments,'physical_conflicts':physical,'fill_conflicts_to_evaluate':fills,'note':'Joint source fanout only. Require capacitor body/thermal window audit, fill contact/topology preservation and native DRC before application.'};(p/'c1_joint_vin_fanout_proposal.json').write_text(json.dumps(plan,indent=2),encoding='utf-8')
print('Remove',len(removed_lines),'lines',len(removed_vias),'vias; add',len(segments),'lines',len(vias),'vias; physical conflicts',len(physical),'fill conflicts',len(fills));print(json.dumps(physical[:10],indent=2))
