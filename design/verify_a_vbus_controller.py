from pathlib import Path
base=Path('design/verify_a_input_caps_relocated.py').read_text(encoding='utf-8').replace('a_input_caps_relocated','a_vbus_controller')
base=base.replace('d=read("drc_a_vbus_controller.json")', '''for b in [500,600]:
 check(f"A{b//100-4}_VBUS",[f"U{b+1}.11",f"J{b+1}.1",f"Q{b+4}.1"])
 check(f"A{b//100-4}_VDRV",[f"U{b+1}.14",f"C{b+11}.1"])
 check(f"A{b//100-4}_SW",[f"U{b+1}.18",f"Q{b+1}.1",f"Q{b+2}.8",f"L{b+1}.1"])
d=read("drc_a_vbus_controller.json")''')
exec(compile(base,'a_vbus_controller_topology','exec'))
