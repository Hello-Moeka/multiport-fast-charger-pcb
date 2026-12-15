import json,math
from pathlib import Path
from shapely.geometry import LineString,Point
from copper_geometry import load
p=Path('design');o,state=load('copper_six_branch_bus_connected.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');plans=[];failed=[]
for b in [100,200,300,400]:
 net=f'C{b//100}_VBUS';jd=f'J{b+1}';pins=[x for x in o if x['des']==jd and x['net']==net];cx=sum(x['center'][0] for x in pins)/4;y0=min(x['center'][1] for x in pins);y1=max(x['center'][1] for x in pins)
 segs=[{'layer':1,'a':x['center'],'b':[cx,x['center'][1]],'width_mm':.35} for x in pins]
 cap=next(x for x in o if x['des']==f'C{b+21}' and x.get('number')=='1');a=min(pins,key=lambda x:math.dist(cap['center'],x['center']))['center'];segs.append({'layer':1,'a':a,'b':[cap['center'][0],a[1]],'width_mm':.2})
 beam=LineString([[cx,y0],[cx,y1]]).buffer(.625,quad_segs=16);vias=[[cx+dx,(y0+y1)/2+dy] for dx in [-.4,.4] for dy in [-.85,0,.85]];bad=[]
 shapes=[(LineString([s['a'],s['b']]).buffer(s['width_mm']/2),[1],'track') for s in segs]+[(beam,[1],'fill')]+[(Point(xy).buffer(.3),[1,15,16,17,18,2],'via') for xy in vias]
 for shape,layers,kind in shapes:
  for x in o:
   if x['net']==net or not set(layers)&set(x['layers']) or x['des']=='fill' and x['net']=='GND':continue
   limit=.254 if kind=='fill' or x['des']=='fill' else .18;gap=shape.distance(x['shape'])
   if gap<limit-1e-6:bad.append({'kind':kind,'object':x['des'],'pad_id':x.get('number',x.get('id')),'net':x['net'],'gap_mm':gap})
 r={'net':net,'connector':jd,'segments':segs,'fill_polygon_mm':list(beam.exterior.coords),'via_xy':vias,'under_connector':True,'via_mask':'must tent both sides and verify housing keepout before application'}
 if bad:failed.append({'connector':jd,'hits':bad})
 else:plans.append(r)
(p/'usb_c_local_power_proposal.json').write_text(json.dumps({'status':'offline_not_applied','plans':plans,'failures':failed,'pending':'Verify connector housing underside keepout; this plan is not application authorization'},indent=2),encoding='utf-8');print('4 C connector local power candidates:',len(plans),'qualified copper geometry; failures',json.dumps(failed,indent=2))
