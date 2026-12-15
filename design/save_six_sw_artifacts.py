import json,base64
from pathlib import Path
p=Path('design');r=json.loads((p/'six_sw_power_checkpoint_export.json').read_text(encoding='utf-8'))['result'];data=base64.b64decode(r['base64']);(p/'six_port_98x96_six_sw_power.epro2').write_bytes(data);print('checkpoint bytes',len(data));r=json.loads((p/'six_sw_power_native_capture.json').read_text(encoding='utf-8'))['result'];(p/'six_sw_power_native_board.png').write_bytes(base64.b64decode(r['base64']))
for name in ['plan_ground_residual_stitches.py','plan_ground_after_sw_stitches.py']:
 f=p/name;s=f.read_text(encoding='utf-8');s=s.replace("plans.append({'source':e['obj1']['suffix'],'layer':layer,'start':target,'end':dest,'newVia':new,'clearance':gap});break", "plans.append({'source':e['obj1']['suffix'],'layer':layer,'start':target,'end':dest,'newVia':new,'clearance':gap})\n  if new:state['vias'].append({'id':f'planned-ground-{len(plans)}','net':'GND','x':dest[0]/.0254,'y':dest[1]/.0254})\n  break");f.write_text(s,encoding='utf-8')
