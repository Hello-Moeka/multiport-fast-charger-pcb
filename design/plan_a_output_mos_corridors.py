import json,math
from pathlib import Path
from shapely.geometry import Point,Polygon,LineString,box
from shapely import union_all
from shapely.ops import split
from copper_geometry import load
p=Path('design');objects,state=load('copper_c_sampling_positive_connected.json','pcb_c_output_mos_current.json','pads_after_sampling_cap_placement.json');plans=[];fails=[]
def pieces(q):return [q] if q.geom_type=='Polygon' else list(q.geoms)
def noholes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x;sub=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms);assert len(sub)>1;todo+=sub
 return out
for i in range(5,7):
 port=f'C{i}' if i<=4 else f'A{i-4}';net=port+('_CSN' if i<=4 else '_CSNA');mos=f'Q{i}03' if i<=4 else f'Q{i}04'
 drains=[o for o in objects if o['des']==mos and o['net']==net];shunt=next(o for o in objects if o['des']==f'R{i}01' and o['net']==net)
 targets=[shunt]+[o for o in objects if o['des']==(f'C{i}13' if i<=4 else f'C{i}22') and o['net']==net]
 oldv=[o for o in objects if o['des']=='fill' and o['net']==port+'_VOUT' and o['layers']==[2]];oldids={o['id'] for o in oldv};foreign=[o for o in objects if o['net']!=net and o.get('id') not in oldids];allobs=union_all([o['shape'] for o in foreign]);fillobs=union_all([o['shape'] for o in foreign if o['des']=='fill'])
 selected=[]
 for layer in (1,2):
  own=drains if layer==1 else targets+drains
  obstacle=union_all([o['shape'] for o in foreign if layer in o['layers']])
  region=union_all([o['shape'] for o in own]).convex_hull.buffer(.6 if layer==1 else 1.2,quad_segs=4).difference(obstacle.buffer(.275,quad_segs=4)).intersection(box(.5,.5,97.5,95.5))
  points=[o['center'] for o in (drains if layer==1 else targets+drains)]
  match=[q for q in pieces(region) if all(q.covers(Point(t)) for t in points)]
  if len(match)!=1:fails.append((port,layer,'disconnected'));break
  selected.append((layer,match[0]))
 if len(selected)!=2:continue
 overlap=selected[0][1].intersection(selected[1][1]);xmin,ymin,xmax,ymax=overlap.bounds;candidates=[]
 ep=max(drains,key=lambda o:o['shape'].area)
 for ix in range(math.ceil(xmin/.3),math.floor(xmax/.3)+1):
  for iy in range(math.ceil(ymin/.3),math.floor(ymax/.3)+1):
   xy=[ix*.3,iy*.3];q=Point(xy).buffer(.3,quad_segs=64)
   if not overlap.buffer(-.03).covers(q) or q.distance(allobs)<.18 or q.distance(fillobs)<.254:continue
   if any(math.dist(xy,[v['x']*.0254,v['y']*.0254])<.65 for v in state['vias']):continue
   # Keep holes out of small component lands; output MOS drain EP is intentional.
   if any(q.intersects(o['shape']) for o in objects if o.get('number') and o is not ep and o['net']==net):continue
   candidates.append(xy)
 candidates.sort(key=lambda xy:Point(xy).distance(Point(ep['center'])));vias=[]
 for xy in candidates:
  if all(math.dist(xy,q)>=.65 for q in vias):vias.append(xy)
  if len(vias)==9:break
 if len(vias)!=9:fails.append((port,'via capacity',len(vias)));continue
 vregion=union_all([o['shape'] for o in oldv]).difference(selected[1][1].buffer(.275,quad_segs=4))
 vtargets=[o['center'] for o in objects if o['net']==port+'_VOUT' and o.get('number') and 2 in o['layers'] and o['des'] in [f'R{i}01',f'C{i}06',f'C{i}07',f'C{i}08']]
 vvids=json.loads((p/f'vout_filter_{port}_response.json').read_text(encoding='utf-8'))['result']['created'][:9];vtargets += [[v['x']*.0254,v['y']*.0254] for v in state['vias'] if v['id'] in vvids]
 vselected=[q for q in pieces(vregion) if all(q.covers(Point(t)) for t in vtargets)]
 if len(vselected)!=1:fails.append((port,'VOUT cut interrupts filter'));continue
 vpolys=[[list(xy) for xy in q.exterior.coords] for q in noholes(vselected[0])]
 plans.append({'port':port,'net':net,'replace_vout':sorted(oldids),'vout_polys':vpolys,'vias':vias,'fills':[{'layer':layer,'polygons':[[list(xy) for xy in q.exterior.coords] for q in noholes(region)],'area_mm2':region.area} for layer,region in selected]})
(p/'a_output_mos_corridor_proposal.json').write_text(json.dumps({'plans':plans,'failures':fails},indent=2),encoding='utf-8');print('plans',len(plans),'failures',fails)
for r in plans:
 code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const r="+json.dumps(r)+";const created=[];for(const id of r.replace_vout){const f=await eda.pcb_PrimitiveFill.get(id);if(!f||f.getState_Net()!==r.port+'_VOUT'||f.getState_Layer()!==2)throw Error('VOUT changed');await eda.pcb_PrimitiveFill.delete(id);}for(const q of r.vout_polys){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const f=await eda.pcb_PrimitiveFill.create(2,eda.pcb_MathPolygon.createPolygon(s),r.port+'_VOUT',0,0,false);if(!f)throw Error('VOUT fill');created.push(f.getState_PrimitiveId());}for(const [x,y] of r.vias){const v=await eda.pcb_PrimitiveVia.create(r.net,x/.0254,y/.0254,.3/.0254,.6/.0254,undefined,null,{bottomSolderMask:-.35/.0254},false);if(!v)throw Error('via');created.push(v.getState_PrimitiveId());}for(const f of r.fills)for(const q of f.polygons){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const fill=await eda.pcb_PrimitiveFill.create(f.layer,eda.pcb_MathPolygon.createPolygon(s),r.net,0,0,false);if(!fill)throw Error('fill');created.push(fill.getState_PrimitiveId());}await eda.pcb_Document.save();return {port:r.port,created};"
 (p/f'apply_a_output_mos_corridor_{r["port"]}.js').write_text(code,encoding='utf-8')
