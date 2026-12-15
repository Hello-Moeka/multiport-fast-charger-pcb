from pathlib import Path
p=Path('design');s=(p/'plan_c1_complete_vin_joint.py').read_text(encoding='utf-8');s=s[:s.index("hg=next(r for r in j['plan']")]
s=s.replace('copper_c_joint_astar_before.json','copper_c3_vin_before.json').replace('pcb_a_controller_vin.json','pcb_c2_controller_vin.json').replace('pads_a_controller_vin.json','pads_c2_controller_vin.json').replace('c1_joint_astar_sources.json','c3_joint_astar_sources.json').replace('C112','C312').replace('C1_','C3_').replace('[10.75,29.85]','[10.75,64.09936]').replace('[9.95,28.1]','[9.95,62.34936]').replace('target=[x,y]','target=[x,y+34.24936]').replace('[12.82500102,27.82499896]','[11.64999956,61.87499944]')
s+='\n'+(p/'c3_vin_bypass_completion_tail.py').read_text(encoding='utf-8')
(p/'plan_c3_complete_vin_joint.py').write_text(s,encoding='utf-8')
