"""Conservative native-pad-based top VIN/GND copper, explicit polygons only."""
import json,math,sys
from pathlib import Path
from shapely.geometry import box,Point,LineString,Polygon
from shapely import affinity,union_all
from shapely.ops import split
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
components={c['des']:c for c in read('pcb_rotated_usb_verified_read.json')['result']['components']}
positions=read('native_pad_positions_rotated_usb.json')['result'];docs=read('electrical_export_documents.json')
state=read('copper_before_hot_loop_fills.json')['result'];objects=[]
for c in positions:
 records=[r['data'] for r in docs[components[c['des']]['footprint']['uuid']]['records'] if r['header']['type']=='PAD']
 for q,t in zip(c['pads'],records):
  assert str(q['number'])==str(t['num'])
  w=t['defaultPad']['width']*.0254;h=t['defaultPad']['height']*.0254
  angle=c['rotation']+(-t.get('padAngle',0) if c['layer']==2 else t.get('padAngle',0))
  geom=affinity.translate(affinity.rotate(box(-w/2,-h/2,w/2,h/2),angle,origin=(0,0)),q['x']*.0254,q['y']*.0254)
  through=(t.get('hole') or {}).get('width',0)>0
  objects.append({'des':c['des'],'number':str(q['number']),'net':q['net'],'layers':[1,2,15,16,17,18] if through else [c['layer']],'shape':geom,'center':[q['x']*.0254,q['y']*.0254]})
for l in state['lines']:
 objects.append({'net':l['net'],'layers':[l['layer']],'shape':LineString([(l['x1']*.0254,l['y1']*.0254),(l['x2']*.0254,l['y2']*.0254)]).buffer(l['width']*.0254/2),'des':'track'})
for v in state['vias']:
 objects.append({'net':v['net'],'layers':[1,2,15,16,17,18],'shape':Point(v['x']*.0254,v['y']*.0254).buffer(v['diameter']*.0254/2,quad_segs=64),'des':'via'})
assert not state['fills'],'Existing copper fills require explicit geometry import before replanning'
def no_holes(poly):
 todo=[poly];out=[]
 while todo:
  q=todo.pop()
  if not q.interiors:out.append(q);continue
  x=Polygon(q.interiors[0]).representative_point().x
  pieces=list(split(q,LineString([(x,q.bounds[1]-1),(x,q.bounds[3]+1)])).geoms)
  if len(pieces)<2:raise ValueError('Cannot split hole conservatively')
  todo.extend(pieces)
 assert abs(sum(q.area for q in out)-poly.area)<.00001
 return out
expanded='--expand-ground' in sys.argv
plans=[];failures=[]
for port in ['C1','C2','C3','C4','A1','A2']:
 idx=int(port[1])+(0 if port[0]=='C' else 4)
 for kind in ['VIN','GND']:
  net=port+'_VIN' if kind=='VIN' else 'GND'
  targets=[o for o in objects if o.get('des')==f'C{idx*100+3}' and o['net']==net]
  if kind=='VIN':targets += [o for o in objects if o.get('des')==f'Q{idx*100+1}' and o['net']==net]
  else:targets += [o for o in objects if o.get('des')==f'Q{idx*100+2}' and o.get('number') in ['1','2','3'] and o['net']=='GND']
  assert targets
  foreign=union_all([o['shape'] for o in objects if 1 in o['layers'] and o['net']!=net])
  region=union_all([o['shape'] for o in targets]).convex_hull.buffer(1.0 if expanded and kind=='GND' else .35,quad_segs=4)
  region=region.difference(foreign.buffer(.265,quad_segs=4)).simplify(.001,preserve_topology=True)
  choices=[region] if region.geom_type=='Polygon' else list(region.geoms)
  selected=[q for q in choices if all(q.covers(Point(t['center'])) for t in targets)]
  if len(selected)!=1:failures.append({'port':port,'kind':kind,'reason':'target pad centers not in one connected copper component'});continue
  region=selected[0];clearance=region.distance(foreign)
  if clearance<.254:failures.append({'port':port,'kind':kind,'reason':'copper clearance below .254mm','clearance':clearance});continue
  polygons=no_holes(region)
  rows=[[[round(x,6),round(y,6)] for x,y in q.exterior.coords] for q in polygons]
  plans.append({'port':port,'kind':kind,'net':net,'layer':1,'polygons_mm':rows,'area_mm2':region.area,'minimum_foreign_clearance_mm':clearance,'targets':[t['des']+'.'+t['number'] for t in targets]})
  objects.append({'net':net,'layers':[1],'shape':region,'des':'planned '+port+' '+kind})
out={'status':'offline copper proposal; independent native DRC required','plans':plans,'failures':failures,'limitations':['Local VIN and low-side ground only; no complete SW power path or whole-board return plane yet','Polygon connectivity does not by itself verify minimum neck width, current temperature or loop inductance','Full assembly/manufacturing review remains']}
(p/('hot_loop_copper_expanded_ground_proposal.json' if expanded else 'hot_loop_copper_proposal.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('Local copper regions',len(plans),'polygon parts',sum(len(r['polygons_mm']) for r in plans),'failures',failures)
for port in ['C1','C2','C3','C4','A1','A2']:
 rows=[r for r in plans if r['port']==port and (not expanded or r['kind']=='GND')]
 if len(rows)!=(1 if expanded else 2):continue
 code="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const plan=PAYLOAD;const created=[];
for(const r of plan)for(const points of r.polygons_mm){const source=[points[0][0]/.0254,points[0][1]/.0254,'L',...points.slice(1).flatMap(p=>[p[0]/.0254,p[1]/.0254])];const polygon=eda.pcb_MathPolygon.createPolygon(source);if(!polygon)throw Error('Invalid polygon');const fill=await eda.pcb_PrimitiveFill.create(r.layer,polygon,r.net,0,0,false);if(!fill)throw Error('Copper fill failed');created.push({net:r.net,kind:r.kind,id:fill.getState_PrimitiveId(),width:fill.getState_LineWidth()});}await eda.pcb_Document.save();return {created};""".replace('PAYLOAD',json.dumps(rows))
 if expanded:
  old=read(f'hot_loop_copper_{port}_response.json')['result']['created']
  ids=[r['id'] for r in old if r['kind']=='GND']
  code=code.replace('const plan=','const replaceIds='+json.dumps(ids)+";for(const id of replaceIds){const old=await eda.pcb_PrimitiveFill.get(id);if(!old)continue;if(old.getState_Net()!=='GND')throw Error('Unexpected fill net');await eda.pcb_PrimitiveFill.delete(id);}\nconst plan=",1)
 (p/f'apply_hot_loop_{"expanded_ground" if expanded else "copper"}_{port}.js').write_text(code,encoding='utf-8')
