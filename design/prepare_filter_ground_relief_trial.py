from pathlib import Path
p=Path('design');src=(p/'plan_filter_caps_new_quiet_taps.py').read_text(encoding='utf-8');src=src.replace("for item in read('filter_caps_near_ic_candidates.json'):","for item in [r for r in read('filter_caps_near_ic_candidates.json') if r['des'] in ['C313','C413']]:")
src=src.replace("foreign=[q for q in objects if q['net']!=net]","foreign=[q for q in objects if q['net']!=net and not(q['net']=='GND' and q['des']=='fill')]")
src=src.replace('filter_caps_new_quiet_taps_proposal.json','filter_caps_ground_relief_trial.json')
(p/'plan_filter_ground_relief_trial.py').write_text(src,encoding='utf-8')
