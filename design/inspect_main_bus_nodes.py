from copper_geometry import load
o,s=load('copper_six_branch_inputs.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json')
for x in o:
 if x.get('number') and (x['des'] in ['J1401','F1401','C1401','C1402','D1401'] or x['net']=='BUS_32V_FUSED'):
  print(x['des'],x['number'],x['net'],x['layers'],x['center'],[round(a,3) for a in x['shape'].bounds])
