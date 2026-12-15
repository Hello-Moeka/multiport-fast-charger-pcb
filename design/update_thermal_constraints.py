import json
from pathlib import Path
r=Path(__file__).resolve().parent;p=r/'design_targets.json'
t=json.loads(p.read_text(encoding='utf-8'))
t['thermal']={
 'normal_use':'usually_below_simultaneous_full_load',
 'design_margin_policy':'avoid_excessive_extra_margin; check actual component temperature limits and full-load capability separately',
 'primary_path':'back_side_electrically_insulating_thermal_pad_to_metal_enclosure',
 'secondary_path':'front_side_local_pads_over_low_profile_power_device_zones_away_from_tall_capacitors',
 'fan_policy':'12V_connector_reserved; user_may_add_fan_as_needed',
 'back_side_preference':'flat_ground_heat_spreading_area_with_minimal_smd',
 'through_hole_clearance':'trim_leads_and_relieve_pad_at_protruding_joints; do_not_load_solder_joints_with_enclosure_pressure',
 'verification_status':'pad_material_thickness_contact_pressure_enclosure_area_and_airflow_not_finalized',
 'electrical_port_ratings_unchanged':True,
}
p.write_text(json.dumps(t,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Thermal paths recorded; no reduction of electrical port ratings')
