import json,math
from pathlib import Path
from shapely.geometry import LineString
from copper_geometry import load
p=Path('design');o,state=load('copper_main_input_start.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');plans=[];failed=[];repairs={}
def pt(des,num):return next(x for x in o if x['des']==des and x.get('number')==num)['center']
def propose(net,source,target,layer,points,width):
 segs=[{'layer':layer,'a':a,'b':b,'width_mm':width} for a,b in zip(points,points[1:])];hits=[]
 for seg in segs:
  shape=LineString([seg['a'],seg['b']]).buffer(width/2)
  for x in o:
   if x['net']==net or layer not in x['layers'] or x['des']=='fill' and x['net']=='GND':continue
   gap=shape.distance(x['shape']);limit=.254 if x['des']=='fill' else .18
   if gap<limit-1e-6:
    if net=='MAIN_IN_RAW' and x.get('id')=='3f1ea5aea90ff7c3':
     region=x['shape'].difference(shape.buffer(.275));contacts=[]
     assert region.geom_type=='Polygon' and not region.interiors
     for t in o:
      if t['net']==x['net'] and layer in t['layers'] and (t.get('number') or t['des']=='via'):
       before=t['shape'].intersection(x['shape']).area
       if before<.00001:continue
       after=t['shape'].intersection(region).area;assert after>=before*.999
       contacts.append({'des':t['des'],'pad_id':t.get('number',t.get('id')),'before_mm2':before,'after_mm2':after})
     old=next(f for f in state['fills'] if f['id']==x['id']);poly=region.buffer(-old['width']*.0254/2);assert poly.geom_type=='Polygon' and not poly.interiors
     repairs[x['id']]={'id':x['id'],'net':x['net'],'layer':layer,'polygon_mm':list(poly.exterior.coords),'area_retained_fraction':region.area/x['shape'].area,'retained_contacts':contacts}
    else:hits.append({'des':x['des'],'pad_id':x.get('number',x.get('id')),'net':x['net'],'gap_mm':gap})
  if any(shape.bounds[k]<.5 for k in [0,1]) or any(shape.bounds[k]>95.5 for k in [2,3]):hits.append({'board_edge':'under .5mm'})
 r={'net':net,'source':source,'target':target,'segments':segs,'length_mm':sum(math.dist(s['a'],s['b']) for s in segs)}
 if hits:failed.append(dict(r,hits=hits));return
 plans.append(r)
 for seg in segs:o.append({'net':net,'layers':[layer],'shape':LineString([seg['a'],seg['b']]).buffer(width/2),'des':'planned trace'})
propose('MAIN_IN_RAW','J1401.3','F1401.1',1,[pt('J1401','3'),pt('F1401','1')],6.0)
bus='BUS_32V_FUSED';end=[pt('C1405','1')[0],pt('F1401','2')[1]]
propose(bus,'F1401.2','main lower bus',1,[pt('F1401','2'),end],5.5)
for des in ['C1404','C1405']:
 a=pt(des,'1');propose(bus,des+'.1','main lower bus',1,[a,[a[0],end[1]]],2.0)
propose(bus,'D1401.2','C1405.1',1,[pt('D1401','2'),pt('C1405','1')],2.0)
for des in ['C1402','C1403']:
 propose(bus,des+'.1','C1404.1',2,[pt(des,'1'),pt('C1404','1')],1.2)
ar=pt('R1401','1');zr=pt('C1402','1');propose(bus,'R1401.1','C1402.1',2,[ar,[ar[0],77.5],[22.5,77.5],[22.5,zr[1]],zr],.25)
(p/'main_input_bank_proposal.json').write_text(json.dumps({'plans':plans,'fills':list(repairs.values()),'failures':failed},indent=2),encoding='utf-8');print('Plans',[(r['source'],r['target'],round(r['length_mm'],2)) for r in plans]);print('Failures',json.dumps(failed,indent=2))
