from pathlib import Path
base=Path('design/verify_a_input_caps_relocated.py').read_text(encoding='utf-8').replace('a_input_caps_relocated','c12_input_bypass').replace('pcb_c12_input_bypass.json','pcb_a_controller_vin.json').replace('pads_c12_input_bypass.json','pads_a_controller_vin.json')
latest=Path('design/verify_a_controller_vin.py').read_text(encoding='utf-8');extra=latest.split("'''for b,fd")[1].split('d=read(')[0];extra='for b,fd'+extra
base=base.replace('d=read("drc_c12_input_bypass.json")',extra+'''for b,fd in [(100,'F801'),(200,'F901')]:
 check(f'C{b//100}_VIN',[fd+'.2',f'C{b+5}.1',f'Q{b+1}.8'])
d=read("drc_c12_input_bypass.json")''')
exec(compile(base,'native_c12_input_bypass_audit','exec'))
