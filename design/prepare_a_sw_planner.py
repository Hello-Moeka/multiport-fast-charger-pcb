from pathlib import Path
p=Path('design');s=(p/'plan_sw_power_four_c.py').read_text(encoding='utf-8')
s=s.replace("load('copper_before_sw_power.json','pcb_after_sw_via_resistor_relocation.json','pads_after_sw_via_resistor_relocation.json')", "load('copper_after_four_c_sw_power.json','pcb_after_a_shorter_switch_loop.json','pads_after_a_shorter_switch_loop.json')")
s=s.replace('range(1,5)','range(5,7)').replace("port=f'C{i}'","port=f'A{i-4}'").replace('sw_power_four_c_proposal.json','sw_power_two_a_proposal.json').replace("'A channels omitted pending shorter switch-loop layout.'", "'A inductor and ceramic positions use the shortened power-loop trial.'")
s=s.replace("touched=[o for o in objects if o.get('number') and o['shape'].intersects(shape)","touched=[o for o in objects if o['net']==net and o.get('number') and o['shape'].intersects(shape)")
(p/'plan_sw_power_two_a.py').write_text(s,encoding='utf-8')
