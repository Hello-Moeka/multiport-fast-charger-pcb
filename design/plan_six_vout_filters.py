import json,math
from pathlib import Path
from shapely.geometry import Polygon,Point,LineString,box
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path(__file__).resolve().parent;objects,state=load('copper_before_vout_filters.json','pcb_a_output_corrected_verified.json','pads_a_output_corrected_verified.json');plans=[];fails=[]
def pieces(q):return [q] if q.geom_type=='Polygon' else list(q.geoms)
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x
  parts=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms)
  assert len(parts)>1
  todo+=parts
 return out
for i in range(1,7):
 port=f'C{i}' if i<=4 else f'A{i-4}';net=port+'_VOUT';foreign=[o for o in objects if o['net']!=net];allobs=union_all([o['shape'] for o in foreign]);fillobs=union_all([o['shape'] for o in foreign if o['des']=='fill']);selected=[];bad=False
 for layer in [1,2]:
  ids=[f'L{i*100+1}',f'C{i*100+6}'] if layer==1 else [f'C{i*100+6}',f'C{i*100+7}',f'C{i*100+8}',f'R{i*100+1}']
  targets=[o for o in objects if o.get('des') in ids and o['net']==net and layer in o['layers']]
  obs=union_all([o['shape'] for o in foreign if layer in o['layers']]);region=union_all([o['shape'] for o in targets]).convex_hull.buffer(1.0,quad_segs=4).difference(obs.buffer(.27,quad_segs=4)).intersection(box(.5,.5,97.5,95.5)).simplify(.001,preserve_topology=True)
  matches=[q for q in pieces(region) if all(q.covers(Point(t['center'])) for t in targets)]
  if len(matches)!=1:fails.append((port,layer,'filter target pads disconnected by foreign copper'));bad=True;break
  region=matches[0];assert region.distance(obs)>=.254
  selected.append({'layer':layer,'shape':region,'targets':[t['des']+'.'+t['number'] for t in targets],'clearance_mm':region.distance(obs)})
 if bad:continue
 overlap=selected[0]['shape'].intersection(selected[1]['shape']);xmin,ymin,xmax,ymax=overlap.bounds;candidates=[];ownpads=[o for o in objects if o['net']==net and o.get('number')]
 for ix in range(math.ceil(xmin/.3),math.floor(xmax/.3)+1):
  for iy in range(math.ceil(ymin/.3),math.floor(ymax/.3)+1):
   xy=[ix*.3,iy*.3];circle=Point(xy).buffer(.3,quad_segs=64)
   if not overlap.buffer(-.03).covers(circle):continue
   if circle.distance(allobs)<.18 or circle.distance(fillobs)<.254:continue
   if any(math.dist(xy,[v['x']*.0254,v['y']*.0254])<.65 for v in state['vias']):continue
   if any(o['shape'].intersects(circle) and not(o['des']==f'L{i*100+1}' and o['number']=='2') for o in ownpads):continue
   candidates.append(xy)
 anchor=next(o['shape'].centroid for o in objects if o['des']==f'L{i*100+1}' and o['net']==net)
 candidates.sort(key=lambda q:Point(q).distance(anchor));vias=[]
 for xy in candidates:
  if all(math.dist(xy,q)>=.65 for q in vias):vias.append(xy)
  if len(vias)>=9:break
 if len(vias)<9:fails.append((port,'via sites',len(vias)));continue
 row={'port':port,'net':net,'vias_mm':vias,'fills':[]}
 for r in selected:row['fills'].append({'layer':r['layer'],'targets':r['targets'],'area_mm2':r['shape'].area,'clearance_mm':r['clearance_mm'],'polygons_mm':[[[round(x,6),round(y,6)] for x,y in q.exterior.coords] for q in noholes(r['shape'])]})
 plans.append(row)
out={'plans':plans,'failures':fails,'limits':['Local output filter and shunt-positive feed only. No complete VBUS path or Kelvin signoff.','Geometric connectivity is not thermal/current qualification.','Some vias may lie on inductor output land; underside tenting is not plugging.']}
(p/'six_vout_filter_proposal.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print('planned',len(plans),'fails',fails)
for row in plans:
 code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(row)+";const created=[];for(const [x,y] of plan.vias_mm){const v=await eda.pcb_PrimitiveVia.create(plan.net,x/.0254,y/.0254,.3/.0254,.6/.0254,undefined,null,{bottomSolderMask:-.35/.0254},false);if(!v)throw Error('via failed');created.push(v.getState_PrimitiveId());}for(const f of plan.fills)for(const points of f.polygons_mm){const source=[points[0][0]/.0254,points[0][1]/.0254,'L',...points.slice(1).flatMap(p=>[p[0]/.0254,p[1]/.0254])];const fill=await eda.pcb_PrimitiveFill.create(f.layer,eda.pcb_MathPolygon.createPolygon(source),plan.net,0,0,false);if(!fill)throw Error('fill failed');created.push(fill.getState_PrimitiveId());}await eda.pcb_Document.save();return {port:plan.port,created};"
 (p/f'apply_vout_filter_{row["port"]}.js').write_text(code,encoding='utf-8')
