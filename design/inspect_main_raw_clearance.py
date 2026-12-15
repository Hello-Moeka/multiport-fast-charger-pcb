from copper_geometry import load
from shapely.geometry import LineString
o,s=load('copper_main_input_start.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
raw=LineString([(16.14932,83.90128),(21.50110,81.70926)])
f=next(x for x in o if x.get('id')=='3f1ea5aea90ff7c3');print('fill bounds',f['shape'].bounds)
for w in [6,5,4,3]:
 corridor=raw.buffer(w/2+.275);region=f['shape'].difference(corridor);contacts=[]
 for x in o:
  if x['net']==f['net'] and 1 in x['layers'] and (x.get('number') or x['des']=='via') and x['shape'].intersects(f['shape']):
   before=x['shape'].intersection(f['shape']).area;after=x['shape'].intersection(region).area
   if before>.00001:contacts.append((x['des'],x.get('number',x.get('id')),round(before,3),round(after,3)))
 print(w,region.geom_type,'holes',len(region.interiors) if region.geom_type=='Polygon' else '-', 'retained',round(region.area/f['shape'].area,3),'contacts',contacts)
