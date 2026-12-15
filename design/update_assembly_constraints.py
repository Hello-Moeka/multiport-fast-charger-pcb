"""Persist the user's mechanical and hotplate assembly priorities."""
import json
from pathlib import Path
root=Path(__file__).resolve().parent
p=root/'design_targets.json'
t=json.loads(p.read_text(encoding='utf-8'))
t['mechanical'].update({
    'shape_preference':'rectangle',
    'size_policy':'minimize_after_real_footprint_routing_thermal_and_hand_solder_clearance_checks',
    'current_outline_is_limit_not_final':True,
    'smd_side_preference':'top_only',
    'qfn_and_power_devices_same_side':True,
    'bottom_smd_fallback':'minimal_passives_only_when_required',
    'assembly_method':'top_side_hotplate_reflow_before_through_hole_installation',
    'assembly_sequence':['top_side_smd_hotplate_reflow','inspect_qfn_and_power_joints','install_through_hole_capacitors_and_connectors','minimal_bottom_passives_if_unavoidable'],
    'ordinary_passive_min_preferred':'0805',
    'hotplate_support_requirement':'bare_bottom_before_reflow; avoid protruding leads and preinstalled through-hole parts',
})
p.write_text(json.dumps(t,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Saved rectangular, minimum area, top-side hotplate assembly constraints')
