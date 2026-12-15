import json,math
from pathlib import Path
from shapely import affinity
from shapely.geometry import Point,LineString,Polygon
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));obs,state=load('copper_c_vin_before.json','pcb_a_controller_vin.json','pads_a_controller_vin.json');cs={c['des']:c for c in read('pcb_a_controller_vin.json')['result']['components']};rows=[]
for b in [100,200,300,400]:
 port=f'C{b//100}';dx=31.30042 if b in [200,400] else 0;dy=34.24936 if b>=300 else 0;xy=lambda x,y:[x+dx,y+dy];pad=lambda n:next(q for q in obs if q['des']==f'U{b+1}' and q.get('number')==str(n))['center'];cap=f'C{b+12}';c=cs[cap];old=[c['x']*.0254,c['y']*.0254];removed=[];changed={};endgate=None
 # Keep MOS-end HG via/traces. Remove HG source path, bootstrap path, and source GATE tap only.
 gatev=min([v for v in state['vias'] if v['net']==port+'_GATE'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],pad(23)));removed.append(gatev['id'])
 hgsrc=min([v for v in state['vias'] if v['net']==port+'_HG'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],xy(11.075,27.4)));removed.append(hgsrc['id'])
 bstv=min([v for v in state['vias'] if v['net']==port+'_BST'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],pad(19)));removed.append(bstv['id'])
 swv=min([v for v in state['vias'] if v['net']==port+'_SW'],key=lambda v:math.dist([v['x']*.0254,v['y']*.0254],xy(9.95,28.1)));assert math.dist([swv['x']*.0254,swv['y']*.0254],xy(9.95,28.1))<.01;removed.append(swv['id'])
 for l in state['lines']:
  pts=[[l['x1']*.0254,l['y1']*.0254],[l['x2']*.0254,l['y2']*.0254]]
  if l['net']==port+'_BST':removed.append(l['id'])
  if l['net']==port+'_HG' and (l['layer']!=1 or max(z[1] for z in pts)<29.5+dy):removed.append(l['id'])
  if l['net']==port+'_GATE' and any(math.dist(z,[gatev['x']*.0254,gatev['y']*.0254])<.01 for z in pts):
   removed.append(l['id'])
   if l['layer']==2:endgate=max(pts,key=lambda z:math.dist(z,[gatev['x']*.0254,gatev['y']*.0254]))
  if l['net']==port+'_SW' and ((l['layer']==1 and max(z[1] for z in pts)<29.5+dy and min(z[0] for z in pts)>9+dx) or any(math.dist(z,[swv['x']*.0254,swv['y']*.0254])<.01 for z in pts)):removed.append(l['id'])
 assert endgate,port
 # Retain existing BST IC stub and via; only reconnect the moved capacitor on the back.
 retained_bst=[bstv['id']]+[l['id'] for l in state['lines'] if l['net']==port+'_BST' and l['layer']==1]
 removed=[i for i in removed if i not in retained_bst]
 # Preserve SW reference entirely; its capacitor stub alone will be rebuilt.
 kept_sw=[swv['id']]+[l['id'] for l in state['lines'] if l['net']==port+'_SW' and l['layer']==1]
 removed=[i for i in removed if i not in kept_sw]
 base=[q for q in obs if q.get('id') not in removed and q['des']!=cap]
 vias=[{'net':port+'_'+n,'xy':xy(x,y)} for n,x,y in [('GATE',11.075,27.6),('HG',10.3,27.4),('VIN',11,28.4)]]
 lines=[{'net':port+'_GATE','layer':1,'points':[pad(23),xy(11.5,28.2),xy(10.9,27.7)]}, {'net':port+'_HG','layer':1,'points':[pad(21),xy(10.9,29)]}, {'net':port+'_BST','layer':1,'points':[pad(19),xy(11.35,29.8),xy(11,30.1)]}, {'net':port+'_VIN','layer':1,'points':[pad(22),xy(11.5,28.6),xy(10.2,28.35)]}, {'net':port+'_VBUS_SENSE','layer':1,'points':[pad(24),xy(11.5,27.8),xy(11,26.85)]}, {'net':port+'_SW','layer':1,'points':[pad(20),xy(11.2,29.45),xy(11.2,29.55),xy(9.7,29.55),xy(9.70026,29.13634)]}, {'net':port+'_GATE','layer':2,'points':[xy(10.9,27.7),endgate]}]
 lines=[l for l in lines if l['net'] not in [port+'_BST',port+'_VBUS_SENSE',port+'_SW']]
 for l in lines:
  if l['net']==port+'_GATE' and l['layer']==1:l['points']=[pad(23),xy(11.2,28.2),xy(11.075,27.6)]
  if l['net']==port+'_GATE' and l['layer']==2:l['points']=[xy(11.075,27.6),endgate]
  if l['net']==port+'_HG':l['points']=[pad(21),xy(10.4,28.94),xy(10.4,27.4),xy(10.3,27.4)]
  if l['net']==port+'_VIN':l['points']=[pad(22),xy(11.2,28.6),xy(11,28.4)]
  if l['net']==port+'_SW':l['points']=[pad(20),xy(11.3,29.36),xy(9.7,29.36),xy(9.70026,29.13634)]
 newobs=[{'des':'newvia','net':v['net'],'layers':[1,2,15,16,17,18],'shape':Point(v['xy']).buffer(.25)} for v in vias]+[{'des':'newfill','net':l['net'],'layers':[l['layer']],'shape':LineString(l['points']).buffer(.08).buffer(.00254)} for l in lines]
 # Permit later qualified edge notches in SW regions; record exact needed cuts.
 bad=[];sw=[]
 for q in newobs:
  for t in base+newobs:
   if q is t or q['net']==t['net'] or not set(q['layers'])&set(t['layers']):continue
   margin=.254 if t['des']=='fill' else .1524
   if q['shape'].distance(t['shape'])<margin-1e-5:
    row=[q['net'],q['des'],t['net'],t['des'],t.get('number',t.get('id')),q['shape'].distance(t['shape'])]
    (sw if t['des']=='fill' and t['net']==port+'_SW' else bad).append(row)
 near=[t for t in base+newobs if 2 in t['layers'] and t['shape'].distance(Point(old))<7];candidates=[]
 for rot in [0,90,180,270]:
  for x,y in [(x*.25,y*.25) for x in range(28,45) for y in range(110,131)]:
   center=xy(x,y);caps=[dict(q,shape=affinity.translate(affinity.rotate(q['shape'],rot-c['rotation'],origin=old),center[0]-old[0],center[1]-old[1])) for q in obs if q['des']==cap]
   if any(q['net']!=t['net'] and q['shape'].distance(t['shape'])<(.254 if t['des']=='fill' else .1524)-1e-5 for q in caps for t in near):continue
   candidates.append({'xy':center,'rotation':rot,'move_mm':math.dist(center,old)})
 candidates.sort(key=lambda r:r['move_mm']);rows.append({'port':port,'cap':cap,'remove':list(set(removed)),'vias':vias,'lines':lines,'conflicts':bad,'sw_cuts_needed':sw,'cap_candidates':candidates});print(port,'physical conflicts',json.dumps(bad),'cap candidates',candidates[:5],flush=True)
(p/'c_joint_fanout_proposal.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
