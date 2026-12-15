from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'plan_kelvin_remaining_routes.py').read_text(encoding='utf-8')
s=s.replace('copper_kelvin_first_cleaned.json','copper_after_c34_gate_reroute.json').replace('pcb_six_output_gates_current.json','pcb_after_width_compaction.json').replace('pads_c_high_side_escape_shift.json','pads_after_width_compaction.json')
s=s.replace("if port.startswith('A') or (port in ('C1','C2') and kind=='POS'):continue","if port not in ('C3','C4'):continue")
s=s.replace('kelvin_remaining_routes_proposal.json','c34_kelvin_routes_proposal.json').replace('rotated_usb_98x96','compact_96x96')
(p/'plan_c34_kelvin_current.py').write_text(s,encoding='utf-8')
b=(p/'build_apply_kelvin_c12_negative.py').read_text(encoding='utf-8')
b=b.replace('copper_kelvin_first_cleaned.json','copper_after_c34_gate_reroute.json').replace('pcb_six_output_gates_current.json','pcb_after_width_compaction.json').replace('pads_c_high_side_escape_shift.json','pads_after_width_compaction.json').replace('kelvin_remaining_routes_proposal.json','c34_kelvin_routes_proposal.json').replace('assert len(rows)==2','assert len(rows)==4')
b=b.replace('kelvin_c12_negative_fill_repairs.json','c34_kelvin_fill_repairs.json').replace('kelvin_c12_negative_applied_plan.json','c34_kelvin_applied_plan.json').replace('apply_kelvin_c12_negative.js','apply_c34_kelvin.js')
(p/'build_apply_c34_kelvin.py').write_text(b,encoding='utf-8')
print('Prepared fresh C3/C4 planners/builders; no mutation')
