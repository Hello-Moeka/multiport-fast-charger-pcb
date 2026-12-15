from pathlib import Path
p=Path('design');s=(p/'plan_output_gate_routes.py').read_text(encoding='utf-8')
s=s.replace('pads_after_sampling_cap_placement.json','pads_c_high_side_escape_shift.json').replace('pcb_c_output_mos_current.json','pcb_six_output_gates_current.json').replace('copper_a_separate_ground_exits.json','copper_six_output_gates_connected.json').replace("['GATE']","['POS','NEG']").replace("suffix='GATE'","suffix='VOUT' if kind=='POS' else ('CSN' if channel_index<=4 else 'CSNA')")
s=s.replace("terminals=[terminal(f'U{channel_index*100+1}',net),terminal(f'Q{channel_index*100+(3 if channel_index<=4 else 4)}',net,4)]", "terminals=[terminal(f'U{channel_index*100+1}',net,(26 if kind=='POS' else 25) if channel_index<=4 else (9 if kind=='POS' else 8)),terminal(f'R{channel_index*100+1}',net,1 if kind=='POS' else 2)]")
s=s.replace("  sx,sy=start['x']*.0254,start['y']*.0254;tx,ty=end['x']*.0254,end['y']*.0254", "  sx,sy=start['x']*.0254,start['y']*.0254;pad=next(o for o in obstacles if o['des']==cap['des'] and o.get('number')==str(end['number']));tx=pad['shape'].bounds[0]+.05;ty=end['y']*.0254")
s=s.replace("foreign=[o for o in obstacles if o['net']!=net]", "foreign=[o for o in obstacles if (o['net']!=net or o['des'] not in (ic['des'],cap['des'])) and not(o['des']=='fill' and o['net']==net)]")
s=s.replace('+.005','+.001').replace('min(sx,tx)-3','min(sx,tx)-4').replace('min(sy,ty)-3','min(sy,ty)-4').replace('max(sx,tx)+3','max(sx,tx)+4').replace('max(sy,ty)+3','max(sy,ty)+4')
s=s.replace('six_output_gate_routes_proposal.json','six_kelvin_routes_proposal.json')
(p/'plan_six_kelvin_routes.py').write_text(s,encoding='utf-8')
