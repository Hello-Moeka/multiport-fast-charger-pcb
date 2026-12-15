import sys,json
from pathlib import Path
sys.argv=['verify_controller_supply_stage.py','four_c_vout_transition','1','2','3','4']
p=Path('design');src=(p/'verify_controller_supply_stage.py').read_text(encoding='utf-8')
extra="""for b in [100,200,300,400]:
 check(f'C{b//100}_VBUS_SENSE',[f'U{b+1}.24',f'R{b+4}.2'])
for b in [100,200,300,400]:
 check(f'C{b//100}_VOUT',[f'L{b+1}.2',f'R{b+1}.1',f'C{b+6}.1',f'C{b+7}.1',f'C{b+8}.1'])
"""
src=src.replace("d=read('drc_'+stage",extra+"d=read('drc_'+stage");exec(compile(src,'native_c123_vout_audit','exec'))
src=(p/'audit_six_kelvin_pair_pickups.py').read_text(encoding='utf-8').replace("copper_six_kelvin_pairs.json","copper_four_c_vout_transition.json").replace("pcb_after_c34_cap_escape.json","pcb_four_c_vout_transition.json").replace("pads_after_c34_cap_escape.json","pads_four_c_vout_transition.json").replace("six_kelvin_pair_pickup_audit.json","four_c_vout_native_kelvin_audit.json")
exec(compile(src,'native_quiet_pickups','exec'))
