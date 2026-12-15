import json
from pathlib import Path
from shapely import union_all
from copper_geometry import load
p=Path('design');old,_=load('copper_c123_vout_transition.json','pcb_c123_vout_transition.json','pads_c123_vout_transition.json');new,_=load('copper_four_c_vout_transition.json','pcb_four_c_vout_transition.json','pads_four_c_vout_transition.json');gid='ca826195c41635ef';field=next(q for q in old if q.get('id')==gid);contacts=[q for q in old if q['net']=='GND' and 2 in q['layers'] and q.get('id')!=gid and q['shape'].intersects(field['shape'])];anchors=[q['shape'].intersection(field['shape']).representative_point() for q in contacts];g=union_all([q['shape'].buffer(.00001) for q in new if q['net']=='GND' and 2 in q['layers']]);regions=[g] if g.geom_type=='Polygon' else list(g.geoms)
assert any(all(r.covers(a) for a in anchors) for r in regions),'Native back return connectivity changed'
report={'source':'native PCB readback','ground_fill':gid,'preserved_contact_count':len(contacts),'preserved_contacts':[{'des':q['des'],'id':q.get('id'),'pad':q.get('number')} for q in contacts],'all_contacts_in_one_back_copper_region':True,'full_GND_connectivity_proven':False};(p/'c4_vout_ground_trim_native_verified.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print('Native C4 back return preserved:',len(contacts),'contacts')
