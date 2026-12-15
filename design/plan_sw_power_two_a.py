import json,math
from pathlib import Path
from shapely.geometry import Point,Polygon,LineString
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path(__file__).resolve().parent;objects,state=load('copper_after_four_c_sw_power.json','pcb_after_a_shorter_switch_loop.json','pads_after_a_shorter_switch_loop.json');plans=[];fails=[]
def regions(poly):return [poly] if poly.geom_type=='Polygon' else list(poly.geoms)
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x
  pieces=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms)
  if len(pieces)<2:raise ValueError('hole split failed')
  todo+=pieces
 return out
for i in range(5,7):
 port=f'A{i-4}';net=port+'_SW';groups=[];newvias=[];foreign=[o for o in objects if o['net']!=net];topobs=union_all([o['shape'] for o in foreign if 1 in o['layers']]);allobs=union_all([o['shape'] for o in foreign]);innerobs=union_all([o['shape'] for o in foreign if 16 in o['layers']])
 failed=False
 for kind in ['HS','LS_L']:
  targets=[o for o in objects if (o['des']==f'Q{i*100+1}' and o.get('number') in ['1','2','3'])] if kind=='HS' else [o for o in objects if o['des'] in [f'Q{i*100+2}',f'L{i*100+1}'] and o['net']==net]
  raw=union_all([o['shape'] for o in targets]).convex_hull.buffer(2.2 if kind=='HS' else .4,quad_segs=4)
  clipped=raw.difference(topobs.buffer(.27,quad_segs=4)).simplify(.001,preserve_topology=True)
  matches=[q for q in regions(clipped) if all(q.covers(Point(t['center'])) for t in targets)]
  if len(matches)!=1:fails.append((port,kind,'top pads do not share copper region'));failed=True;break
  region=matches[0];xmin,ymin,xmax,ymax=region.bounds;candidates=[]
  for ix in range(math.ceil(xmin/.15),math.floor(xmax/.15)+1):
   for iy in range(math.ceil(ymin/.15),math.floor(ymax/.15)+1):
    x,y=ix*.15,iy*.15;shape=Point(x,y).buffer(.3,quad_segs=64)
    if not region.buffer(-.03).covers(shape):continue
    if shape.distance(allobs)<.18:continue
    if any(math.dist([x,y],[v['x']*.0254,v['y']*.0254])<.65 for v in state['vias']):continue
    # Keep exposed SMD lands intact except drain EP; tenting is not filling.
    touched=[o for o in objects if o['net']==net and o.get('number') and o['shape'].intersects(shape) and (1 in o['layers'] or 2 in o['layers'])]
    if any(not((o['des']==f'Q{i*100+2}' and o.get('number')=='8' and o['shape'].area>10) or (o['des']==f'Q{i*100+1}' and o.get('number') in ['1','2','3'] and kind=='HS')) for o in touched):continue
    candidates.append((x,y))
  # Only select 9 nearby sites; deterministic grid avoids tiny hole spacing.
  anchor=union_all([t['shape'] for t in targets if t['des'].startswith('Q')]).centroid
  candidates.sort(key=lambda xy:Point(xy).distance(anchor))
  vias=[]
  for xy in candidates:
   if all(math.dist(xy,v)>=.65 for v in vias):vias.append(xy)
   if len(vias)>=9:break
  if len(vias)<(4 if kind=='HS' else 6):fails.append((port,kind,'insufficient qualified via sites',len(vias)));failed=True;break
  newvias+=vias;groups.append({'kind':kind,'layer':1,'shape':region,'targets':[t['des']+'.'+t['number'] for t in targets],'vias':vias})
 if failed:continue
 inner=union_all([Point(xy).buffer(.4,quad_segs=4) for xy in newvias]).convex_hull.buffer(.3,quad_segs=4).difference(innerobs.buffer(.27,quad_segs=4))
 matches=[q for q in regions(inner) if all(q.covers(Point(xy)) for xy in newvias)]
 if len(matches)!=1:fails.append((port,'inner','via groups disconnected'));continue
 groups.append({'kind':'INNER_SW','layer':16,'shape':matches[0],'targets':[],'vias':[]})
 row={'port':port,'net':net,'vias_mm':newvias,'fills':[]}
 for g in groups:
  foreigngeom=topobs if g['layer']==1 else innerobs
  gap=g['shape'].distance(foreigngeom)
  assert gap>=.254
  row['fills'].append({'kind':g['kind'],'layer':g['layer'],'area_mm2':g['shape'].area,'clearance_mm':gap,'targets':g['targets'],'polygons_mm':[[[round(x,6),round(y,6)] for x,y in q.exterior.coords] for q in noholes(g['shape'])]})
 plans.append(row)
out={'plans':plans,'failures':fails,'limitations':['Via thermal/current capability and copper neck widths still require review; native DRC required.','A inductor and ceramic positions use the shortened power-loop trial.','SW via-in-drain-pad is tented underneath, not filled; prototype soldering review remains.']}
(p/'sw_power_two_a_proposal.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print('plans',len(plans),'failures',fails)
for row in plans:
 code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(row)+";const created=[];for(const [x,y] of plan.vias_mm){const v=await eda.pcb_PrimitiveVia.create(plan.net,x/.0254,y/.0254,.3/.0254,.6/.0254,undefined,null,{bottomSolderMask:-.35/.0254},false);if(!v)throw Error('via failed');created.push(v.getState_PrimitiveId());}for(const f of plan.fills)for(const points of f.polygons_mm){const source=[points[0][0]/.0254,points[0][1]/.0254,'L',...points.slice(1).flatMap(p=>[p[0]/.0254,p[1]/.0254])];const fill=await eda.pcb_PrimitiveFill.create(f.layer,eda.pcb_MathPolygon.createPolygon(source),plan.net,0,0,false);if(!fill)throw Error('fill failed');created.push(fill.getState_PrimitiveId());}await eda.pcb_Document.save();return {port:plan.port,created};"
 (p/f'apply_sw_power_{row["port"]}.js').write_text(code,encoding='utf-8')
