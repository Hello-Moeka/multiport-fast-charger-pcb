from pathlib import Path
base=Path('design/verify_a_input_caps_relocated.py').read_text(encoding='utf-8').replace('a_input_caps_relocated','a_controller_vin')
base=base.replace('d=read("drc_a_controller_vin.json")', '''for b,fd in [(500,'F1201'),(600,'F1301')]:
 port=f'A{b//100-4}'
 check(port+'_VIN',[fd+'.2',f'U{b+1}.19',f'C{b+5}.1',f'C{b+4}.1',f'Q{b+1}.8'])
 check(port+'_VBUS',[f'U{b+1}.11',f'J{b+1}.1',f'Q{b+4}.1'])
 check(port+'_VDRV',[f'U{b+1}.14',f'C{b+11}.1'])
 check(port+'_SW',[f'U{b+1}.18',f'Q{b+1}.1',f'Q{b+2}.8',f'L{b+1}.1',f'C{b+12}.2'])
 check(port+'_BST',[f'U{b+1}.15',f'C{b+12}.1'])
d=read("drc_a_controller_vin.json")''')
exec(compile(base,'a_controller_vin_native_topology','exec'))
