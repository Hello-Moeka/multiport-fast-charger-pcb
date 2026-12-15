from pathlib import Path
p=Path(__file__).resolve().parent
for a,b in [('audit_six_kelvin_pair_connectivity.py','audit_local_bypass_kelvin_connectivity.py'),('audit_six_kelvin_pair_pickups.py','audit_local_bypass_kelvin_pickups.py')]:
 s=(p/a).read_text(encoding='utf-8').replace('copper_six_kelvin_pairs.json','copper_local_bypass_completed.json').replace('six_kelvin_pair_connectivity_audit.json','local_bypass_kelvin_connectivity_audit.json').replace('six_kelvin_pair_pickup_audit.json','local_bypass_kelvin_pickup_audit.json')
 (p/b).write_text(s,encoding='utf-8')
