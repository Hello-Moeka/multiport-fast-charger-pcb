from copper_geometry import load
o,s=load('copper_branch_feed_start.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
for net in ['C1_VIN','C3_VIN','A1_VIN']:
 print(net)
 for x in o:
  if x['net']==net and (x.get('number') or x['des']=='fill'):
   print(x['des'],x.get('number',x.get('id')),x['layers'],x.get('center'),[round(a,3) for a in x['shape'].bounds])
