from pathlib import Path
p=Path('design');src=(p/'verify_four_c_vout_transition.py').read_text(encoding='utf-8').replace('four_c_vout_transition','c34_output_cap_links')
addition="for b in [300,400]:\n check(f'C{b//100}_VOUT',[f'R{b+1}.1',f'C{b+9}.1',f'C{b+14}.1'])\n"
src=src.replace('src=src.replace(',f'extra+={addition!r}\nsrc=src.replace(',1)
exec(compile(src,'native_c34_output_cap_links_audit','exec'))
src=(p/'export_four_c_vout_checkpoint.js').read_text(encoding='utf-8').replace('four_c_vout_transition','c34_output_cap_links');(p/'export_c34_output_cap_links.js').write_text(src,encoding='utf-8')
