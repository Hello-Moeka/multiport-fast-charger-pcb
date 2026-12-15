from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'audit_geometry_and_pcb.py').read_text(encoding='utf-8')
for a,b in [('pcb_geometry_current.json','pcb_after_compact_a_inductors.json'),('fused_export_documents.json','electrical_export_documents.json'),('six_port_fused.net.json','six_port_compact_inductors.net.json'),('pcb_geometry_audit.json','electrical_geometry_audit.json')]:s=s.replace(a,b)
s=s.replace("r['data'].get('hole') for", "(r['data'].get('hole') or {}).get('width',0)>0 for")
(p/'audit_electrical_geometry.py').write_text(s,encoding='utf-8')
