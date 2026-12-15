import json,math
from pathlib import Path
from shapely.geometry import Polygon,Point,LineString,box
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path(__file__).resolve().parent;objects,state=load('copper_six_vout_filters.json','pcb_a_output_corrected_verified.json','pads_a_output_corrected_verified.json');plans=[];fails=[]
def pieces(q):return [q] if q.geom_type=='Polygon' else list(q.geoms)
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x
  sub=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms);assert len(sub)>1;todo+=sub
 return out
for i in range(1,7):
 port=f'C{i}' if i<=4 else f'A{i-4}';vnet=port+'_VOUT';created=json.loads((p/f'vout_filter_{port}_response.json').read_text(encoding='utf-8'))['result']['created'];oldids=created[10:];old=[o for o in objects if o.get('id') in oldids];assert all(o['net']==vnet and o['layers']==[2] for o in old);oldshape=union_all([o['shape'] for o in old]);targets=[o for o in objects if o['des'] in [f'C{i*100+7}',f'C{i*100+8}'] and o.get('number')=='2'];assert len(targets)==2
 c8=next(o for o in targets if o['des']==f'C{i*100+8}');c7=next(o for o in targets if o['des']==f'C{i*100+7}');x,y=(c8 if i<=4 else c7)['center']
 vias=[[x-1.2,y-2.0],[x-1.2,y-1.3],[x-.5,y-1.3],[x-.5,y+1.4]] if i<=4 else [[x+1.9,y-1.6-.7*k] for k in range(4)]
 foreign=[o for o in objects if o['net']!='GND' and o.get('id') not in oldids];allobs=union_all([o['shape'] for o in foreign]);fillobs=union_all([o['shape'] for o in foreign if o['des']=='fill']);bad=False
 for xy in vias:
  c=Point(xy).buffer(.3,quad_segs=64)
  if c.distance(allobs)<.18 or c.distance(fillobs)<.254:fails.append((port,'via foreign copper',xy,round(c.distance(allobs),4),round(c.distance(fillobs),4)));bad=True
  if any(math.dist(xy,[v['x']*.0254,v['y']*.0254])<.65 for v in state['vias']):fails.append((port,'via hole separation',xy));bad=True
  if any(c.distance(o['shape'])<.1 for o in objects if o['net']=='GND' and o.get('number') and len(o['layers'])==1 and o['des'].startswith(('C','R'))):fails.append((port,'via touches passive pad',xy));bad=True
 if bad:continue
 obs=union_all([o['shape'] for o in foreign if 2 in o['layers']]);g=union_all([t['shape'] for t in targets]+[Point(xy).buffer(.3,quad_segs=16) for xy in vias]).convex_hull.buffer(.35,quad_segs=4).difference(obs.buffer(.275,quad_segs=4)).intersection(box(.5,.5,97.5,95.5));matches=[q for q in pieces(g) if all(q.covers(Point(t['center'])) for t in targets) and all(q.covers(Point(xy)) for xy in vias)]
 if len(matches)!=1:fails.append((port,'ground return disconnected'));continue
 ground=matches[0];vout=oldshape.difference(ground.buffer(.27,quad_segs=4));vtargets=[o for o in objects if o['des'] in [f'C{i*100+6}',f'C{i*100+7}',f'C{i*100+8}',f'R{i*100+1}'] and o['net']==vnet and 2 in o['layers']];vviapos=[[v['x']*.0254,v['y']*.0254] for v in state['vias'] if v['id'] in created[:9]]
 matches=[q for q in pieces(vout) if all(q.covers(Point(t['center'])) for t in vtargets) and all(q.covers(Point(xy)) for xy in vviapos)]
 if len(matches)!=1:fails.append((port,'new VOUT not connected through filter/shunt/vias'));continue
 selected=matches[0];row={'port':port,'replace_vout_back_ids':oldids,'ground_vias_mm':vias,'fills':[]}
 for net,region in [('GND',ground),(vnet,selected)]:row['fills'].append({'net':net,'layer':2,'area_mm2':region.area,'polygons_mm':[[[round(x,6),round(y,6)] for x,y in q.exterior.coords] for q in noholes(region)]})
 plans.append(row)
(p/'output_ground_return_proposal.json').write_text(json.dumps({'plans':plans,'failures':fails,'limitations':['Output return copper and vias; current/thermal review still required.','All original VOUT targets and nine VOUT via centers remain in one copper region after ground opening.']},indent=2),encoding='utf-8');print('plans',len(plans),'fails',fails)
for row in plans:
 code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(row)+";const created=[];for(const id of plan.replace_vout_back_ids){const f=await eda.pcb_PrimitiveFill.get(id);if(!f||f.getState_Layer()!==2||f.getState_Net()!==plan.port+'_VOUT')throw Error('Old fill changed');await eda.pcb_PrimitiveFill.delete(id);}for(const [x,y] of plan.ground_vias_mm){const v=await eda.pcb_PrimitiveVia.create('GND',x/.0254,y/.0254,.3/.0254,.6/.0254,undefined,null,{bottomSolderMask:-.35/.0254},false);if(!v)throw Error('via failed');created.push(v.getState_PrimitiveId());}for(const f of plan.fills)for(const points of f.polygons_mm){const source=[points[0][0]/.0254,points[0][1]/.0254,'L',...points.slice(1).flatMap(p=>[p[0]/.0254,p[1]/.0254])];const fill=await eda.pcb_PrimitiveFill.create(f.layer,eda.pcb_MathPolygon.createPolygon(source),f.net,0,0,false);if(!fill)throw Error('fill failed');created.push({id:fill.getState_PrimitiveId(),net:f.net});}await eda.pcb_Document.save();return {port:plan.port,created};"
 (p/f'apply_output_ground_return_{row["port"]}.js').write_text(code,encoding='utf-8')

