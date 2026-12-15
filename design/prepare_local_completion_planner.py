from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'plan_c34_kelvin_final_escape.py').read_text(encoding='utf-8')
s=s.replace('copper_after_c34_cap_escape.json','copper_before_local_completion.json')
start=s.index("for port in ['C1','C2'")
end=s.index('  xmin=',start)
replacement='''tasks=[]
for port,b in [('C1',100),('C2',200),('C3',300),('C4',400),('A1',500),('A2',600)]:
 tasks += [(port,'VIN_IC',port+'_VIN',f'U{b+1}',22 if b<500 else 19,f'C{b+5}',1),
           (port,'VOUT_BYPASS',port+'_VOUT',f'U{b+1}',28 if b<500 else 9,f'C{b+9}',1)]
 if b<500:
  tasks.append((port,'VOUT_REDUNDANT',port+'_VOUT',f'U{b+1}',27,f'U{b+1}',28))
 else:
  tasks += [(port,'SHUNT_FILTER_POS',port+'_VOUT',f'U{b+1}',9,f'C{b+13}',1),
            (port,'SHUNT_FILTER_NEG',port+'_CSNA',f'U{b+1}',8,f'C{b+13}',2)]
for port,kind,net,source_des,source_number,target_des,target_number in tasks:
 def terminal(des,number):
  c=next(c for c in positions if c['des']==des)
  q=next(q for q in c['pads'] if str(q['number'])==str(number));assert q['net']==net,(des,number,net,q['net'])
  return c,q
 for _ in [0]:
  (ic,start),(cap,end)=terminal(source_des,source_number),terminal(target_des,target_number)
  sx,sy=start['x']*.0254,start['y']*.0254
  tx,ty=end['x']*.0254,end['y']*.0254
'''
s=s[:start]+replacement+s[end:]
s=s.replace("and not(o['des']=='fill' and o['net'] in (net,'GND',port+'_SW'))]","and not(o['des']=='fill' and o['net']==net)]")
s=s.replace("width=.16;clearance=.18","width=.18;clearance=.18")
s=s.replace('c34_kelvin_routes_proposal.json','local_completion_routes_proposal.json')
s=s.replace("'source':ic['des'],'target':cap['des'],","'source':ic['des'],'source_pad':str(source_number),'target':cap['des'],'target_pad':str(target_number),")
(p/'plan_local_completion_routes.py').write_text(s,encoding='utf-8')
print('Prepared controller VIN, VOUT bypass, redundant pins and A shunt filters')
