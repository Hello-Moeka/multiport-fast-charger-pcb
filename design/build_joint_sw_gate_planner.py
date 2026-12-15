"""Build an offline joint driver/reference router from the verified geometry kernel."""
from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'plan_local_decoupling_routes.py').read_text(encoding='utf-8')
s=s.replace("rotated='--rotated-usb' in sys.argv","rotated=True")
s=s.replace("repair_mode='--repair-c-hg' in sys.argv","repair_mode=True")
s=s.replace("read('routing_rotated_usb_verified.json' if rotated else 'routing_reconnected_state.json')","read('routing_before_joint_sw_gate_return.json')")
s=s.replace("if repair_mode and l['net'].startswith('C') and l['net'].endswith('_HG'):continue", "if l['net'].startswith(('C1_','C2_','C3_','C4_','A1_','A2_')) and l['net'].endswith(('_HG','_LG','_BST')):continue")
s=s.replace("standard_vias='--standard-vias' in sys.argv", """for v in read('routing_before_joint_sw_gate_return.json')['result']['vias']:
 if v['net'].endswith(('_HG','_LG','_BST')):continue
 obstacles.append({'net':v['net'],'layers':[1,2],'shape':Point(v['x']*.0254,v['y']*.0254).buffer(.25),'des':'existing via'})
standard_vias=True""")
s=s.replace('step=.05;width=.18;clearance=.16;', 'step=.025;width=.18;clearance=.18;')
s=s.replace("'layers':[1,2] if through", "'layers':[1,17,2] if through")
s=s.replace("'layers':[1,2],'shape':Point", "'layers':[1,17,2],'shape':Point")
s=s.replace('for layer in [1,2]:','for layer in [1,17,2]:')
s=s.replace("target_layer=0 if cap['layer']==1 else 1", "target_layer=0 if cap['layer']==1 else 2")
s=s.replace('if not via_blocked[j,i]:neighbors.append(((1-layer,j,i),.8))', 'if not via_blocked[j,i]:neighbors.extend(((other,j,i),.8) for other in [0,1,2] if other!=layer)')
s=s.replace('layer=[1,2][a[0]]','layer=[1,17,2][a[0]]')
s=s.replace('for layer in [1,2]}','for layer in [1,17,2]}')
s=s.replace("'layers':[1,2],'shape':Point", "'layers':[1,17,2],'shape':Point")
s=s.replace('Point(x,y).buffer(via_d/2),[1,2]', 'Point(x,y).buffer(via_d/2),[1,17,2]')
start=s.index("for port in ['C1'")
end=s.index("  sx,sy=start['x']",start)
s=s[:start]+"""order=(sys.argv[1].split(',') if len(sys.argv)>1 else ['SW_REF','SW_BST','HG','BST','LG'])
for port in ['C1','C2','C3','C4','A1','A2']:
 channel_index=int(port[1])+(0 if port[0]=='C' else 4)
 def terminal(des,net,number=None):
  c=next(c for c in positions if c['des']==des)
  pad=next(q for q in c['pads'] if q['net']==net and (number is None or str(q['number'])==str(number)))
  return c,pad
 for kind in order:
  suffix='SW' if kind.startswith('SW_') else kind
  net=port+'_'+suffix
  if kind=='SW_REF':terminals=[terminal(f'U{channel_index*100+1}',net),terminal(f'Q{channel_index*100+1}',net,3)]
  elif kind=='SW_BST':terminals=[terminal(f'C{channel_index*100+12}',net,2),terminal(f'Q{channel_index*100+1}',net,3)]
  elif kind=='HG':terminals=[terminal(f'U{channel_index*100+1}',net),terminal(f'Q{channel_index*100+1}',net,4)]
  elif kind=='LG':terminals=[terminal(f'U{channel_index*100+1}',net),terminal(f'Q{channel_index*100+2}',net,4)]
  else:terminals=[terminal(f'U{channel_index*100+1}',net),terminal(f'C{channel_index*100+12}',net,1)]
  (ic,start),(cap,end)=terminals
"""+s[end:]
start=s.index('  if standard_vias and port')
end=s.index('  target_layer=',start)
s=s[:start]+s[end:]
s=s.replace("source=(0,round((sy-ymin)/step)","source=(0 if ic['layer']==1 else 2,round((sy-ymin)/step)")
s=s.replace("[(1,[sx,sy]", "[(ic['layer'],[sx,sy]")
s=s.replace("{'net':net,'source':ic['des']", "{'net':net,'kind':kind,'source':ic['des']")
s=s.replace("{'net':net,'reason':", "{'net':net,'kind':kind,'reason':")
s=s.replace("out['layout']='rotated_usb_98x96'", "out['joint_order']=order\nout['layout']='rotated_usb_98x96'")
start=s.index("name=('rotated_usb_'")
end=s.index('(p/name)',start)
s=s[:start]+"name='joint_sw_gate_'+('_'.join(order))+'.json'\n"+s[end:]
(p/'plan_joint_sw_gate_return.py').write_text(s,encoding='utf-8')
print('Built offline joint planner; native board has not been altered')
