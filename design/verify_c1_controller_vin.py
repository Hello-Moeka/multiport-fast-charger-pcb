from pathlib import Path
wrapper=Path('design/verify_c12_input_bypass.py').read_text(encoding='utf-8').replace('c12_input_bypass','c1_controller_vin').replace('pcb_a_controller_vin.json','pcb_c1_controller_vin.json').replace('pads_a_controller_vin.json','pads_c1_controller_vin.json')
insert='''base=base.replace('d=read("drc_c1_controller_vin.json")', '''+repr("""check('C1_VIN',['F801.2','U101.22','C105.1','Q101.8'])
check('C1_HG',['U101.21','Q101.4'])
check('C1_BST',['U101.19','C112.1'])
check('C1_SW',['U101.20','Q101.1','Q101.2','Q101.3','Q102.8','L101.1','C112.2'])
d=read("drc_c1_controller_vin.json")""")+')\n'
wrapper=wrapper.replace('exec(compile(base,',insert+'exec(compile(base,')
exec(compile(wrapper,'verify_c1_controller_vin','exec'))
import json
from copper_geometry import load
from shapely import union_all
from shapely.geometry import Point
o,state=load('copper_c1_controller_vin.json','pcb_c1_controller_vin.json','pads_c1_controller_vin.json')
audit=Path('design/audit_c1_joint_vin_offline.py').read_text(encoding='utf-8');exec(audit[audit.index("sw=[q for q in o"):audit.index('new=[q for q in o')])
path=Path('design/c1_controller_vin_verified.json');result=json.loads(path.read_text(encoding='utf-8'));result['native_C1_all_SW_layer_regions_connected']=True;path.write_text(json.dumps(result,indent=2),encoding='utf-8');print('Native C1 SW all layer regions connected')
