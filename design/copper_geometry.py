"""Geometry from independently read native pads/tracks/vias/fills; millimeters."""
import json,math
from pathlib import Path
from shapely.geometry import box,Point,LineString,Polygon
from shapely import affinity
p=Path(__file__).resolve().parent
read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
def load(state_file, components_file="pcb_rotated_usb_verified_read.json", positions_file="native_pad_positions_rotated_usb.json"):
 components={c['des']:c for c in read(components_file)['result']['components']}
 positions=read(positions_file)['result'];docs=read('electrical_export_documents.json');state=read(state_file)['result'];objects=[]
 for c in positions:
  records=[r['data'] for r in docs[components[c['des']]['footprint']['uuid']]['records'] if r['header']['type']=='PAD']
  # Native getAllPins order can change after a save/reconnect.
  # Match unique pad numbers explicitly rather than assuming array order.
  by_number={}
  for t in records:by_number.setdefault(str(t['num']),[]).append(t)
  assert len(c['pads'])==len(records),(c['des'],'pad count')
  for q in c['pads']:
   candidates=by_number.get(str(q['number']),[])
   assert candidates,(c['des'],q['number'],'missing footprint pad')
   def location_error(t):
    u=t['centerX'];v=t['centerY']*(-1 if c['layer']==2 else 1)
    a=math.radians(c['rotation'])
    x=c['x']+u*math.cos(a)-v*math.sin(a);y=c['y']+u*math.sin(a)+v*math.cos(a)
    return math.hypot(x-q['x'],y-q['y'])
   t=min(candidates,key=location_error);candidates.remove(t)
   w=t['defaultPad']['width']*.0254;h=t['defaultPad']['height']*.0254
   angle=c['rotation']+(-t.get('padAngle',0) if c['layer']==2 else t.get('padAngle',0))
   kind=t['defaultPad'].get('padType','RECT')
   if kind=='OVAL':
    if w>=h:base=LineString([(-w/2+h/2,0),(w/2-h/2,0)]).buffer(h/2,quad_segs=64)
    else:base=LineString([(0,-h/2+w/2),(0,h/2-w/2)]).buffer(w/2,quad_segs=64)
   elif kind in ('ROUND','ELLIPSE'):base=affinity.scale(Point(0,0).buffer(1,quad_segs=64),xfact=w/2,yfact=h/2,origin=(0,0))
   else:base=box(-w/2,-h/2,w/2,h/2)
   shape=affinity.translate(affinity.rotate(base,angle,origin=(0,0)),q['x']*.0254,q['y']*.0254)
   through=(t.get('hole') or {}).get('width',0)>0
   objects.append({'des':c['des'],'number':str(q['number']),'net':q['net'],'layers':[1,2,15,16,17,18] if through else [c['layer']],'shape':shape,'center':[q['x']*.0254,q['y']*.0254]})
 for l in state['lines']:objects.append({'net':l['net'],'layers':[l['layer']],'shape':LineString([(l['x1']*.0254,l['y1']*.0254),(l['x2']*.0254,l['y2']*.0254)]).buffer(l['width']*.0254/2),'des':'track','id':l['id']})
 for v in state['vias']:objects.append({'net':v['net'],'layers':[1,2,15,16,17,18],'shape':Point(v['x']*.0254,v['y']*.0254).buffer(v['diameter']*.0254/2,quad_segs=64),'des':'via','id':v['id']})
 for f in state['fills']:
  source=f['polygon'];assert source[2]=='L' and all(isinstance(v,(int,float)) for v in source[:2]+source[3:]),'Unsupported native fill source'
  values=source[:2]+source[3:];points=[(values[i]*.0254,values[i+1]*.0254) for i in range(0,len(values),2)]
  objects.append({'net':f['net'],'layers':[f['layer']],'shape':Polygon(points).buffer(f['width']*.0254/2),'des':'fill','id':f['id']})
 return objects,state
