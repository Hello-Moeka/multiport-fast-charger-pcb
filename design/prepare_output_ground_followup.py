from pathlib import Path
p=Path('design')
s=(p/'plan_ground_after_vout_stitches.py').read_text()
s=s.replace('copper_six_vout_filters.json','copper_output_ground_explicit_links.json').replace('drc_six_vout_filters.json','drc_output_ground_fresh.json').replace('ground_after_vout_stitch_proposal.json','ground_output_signal_stitch_proposal.json').replace('apply_ground_after_vout_stitches.js','apply_ground_output_signal_stitches.js')
s=s.replace('for e in g:',"for e in g:\n if any(f'C{i}07_2' in e['obj1']['suffix'] for i in range(1,5)):continue")
(p/'plan_ground_output_signal_stitches.py').write_text(s,encoding='utf-8')
