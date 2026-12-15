import sys,json,re
from pathlib import Path
sys.argv=['verify_controller_supply_stage.py','four_c_sense_complete','1','2','3','4']
src=Path('design/verify_controller_supply_stage.py').read_text(encoding='utf-8')
extra="""for b in [100,200,300,400]:
 check(f'C{b//100}_VBUS_SENSE',[f'U{b+1}.24',f'R{b+4}.2'])
"""
src=src.replace("d=read('drc_'+stage",extra+"d=read('drc_'+stage")
exec(compile(src,'native_four_C_sense_audit','exec'))
path=Path('design/four_c_sense_complete_verified.json');result=json.loads(path.read_text(encoding='utf-8'));parts=json.loads(Path('design/six_port_a_output_fixed.net.json').read_text(encoding='utf-8'))['components'];values=[]
for b in [100,200,300,400]:
 c=next(q for q in parts.values() if q['props'].get('Designator')==f'R{b+4}');value=c['props']['Value'];assert re.fullmatch(r'510[^\d]*',value);values.append({'des':f'R{b+4}','value':value,'source_netlist':'six_port_a_output_fixed.net.json','device_supplier_part':c['props']['Supplier Part']})
result['all_four_C_IC24_to_sense_resistors_connected']=True;result['reference_netlist_sense_resistor_values']=values;path.write_text(json.dumps(result,indent=2),encoding='utf-8');print('All four IC24 sense chains connected; reference resistor values 510 ohm')
