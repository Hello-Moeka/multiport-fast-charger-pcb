from pathlib import Path
p=Path('design');s=(p/'audit_kelvin_layer_connectivity.py').read_text(encoding='utf-8')
s=s.replace('copper_kelvin_first_connected.json','copper_kelvin_four_pairs.json').replace("routes=json.loads((p/'kelvin_first_routes_applied_plan.json').read_text(encoding='utf-8'))", "routes=json.loads((p/'kelvin_first_routes_applied_plan.json').read_text(encoding='utf-8'))+json.loads((p/'kelvin_c12_negative_applied_plan.json').read_text(encoding='utf-8'))").replace('kelvin_layer_connectivity_audit.json','kelvin_four_pairs_connectivity_audit.json')
(p/'audit_kelvin_four_pairs.py').write_text(s,encoding='utf-8')
s=(p/'export_output_filter_checkpoint.js').read_text(encoding='utf-8').replace('six_port_98x96_output_filters','six_port_98x96_four_kelvin_pairs');(p/'export_four_kelvin_pairs_checkpoint.js').write_text(s,encoding='utf-8')
