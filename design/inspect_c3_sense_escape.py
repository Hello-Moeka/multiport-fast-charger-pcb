from copper_geometry import load
from shapely.geometry import Point,LineString
obs,_=load('copper_after_c34_gate_reroute.json','pcb_after_width_compaction.json','pads_after_width_compaction.json')
for net,x in [('C3_CSN',12.40028),('C3_VOUT',12.79906)]:
 foreign=[o for o in obs if o['net']!=net and not(o['des']=='fill' and o['net'] in ('GND','C3_SW'))]
 for xy in [[x,60.5],[12,60.5],[12.4,60.8],[13.1,60.5],[13.5,60.5],[12.1,60.0],[12,61]]:
  via=Point(xy).buffer(.25);line=LineString([(x,61.39942),xy]).buffer(.09)
  vv=sorted([(via.distance(o['shape']),o['des'],o['net']) for o in foreign])[:2]
  ll=sorted([(line.distance(o['shape']),o['des'],o['net']) for o in foreign if 1 in o['layers']])[:2]
  print(net,xy,'via',vv,'line',ll)
