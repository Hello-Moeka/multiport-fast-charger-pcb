from pathlib import Path
p=Path('design');src=(p/'verify_a_front_filter.py').read_text(encoding='utf-8')
src=src.replace("'verify_controller_supply_stage.py','a_front_filter'","'verify_controller_supply_stage.py','passive_rc_links'")
src=src.replace('pads_a_front_filter.json','pads_passive_rc_links.json')
addition="for r in read('passive_rc_links_proposal.json')['rows']:\n check(r['net'],r['pads'])\n"
src=src.replace('src=src.replace(',f'extra+={addition!r}\nsrc=src.replace(',1)
src=src.replace('a_front_filter_native_quiet_star_audit.json','passive_rc_links_native_quiet_star_audit.json').replace('a_front_filter_six_main_current_verified.json','passive_rc_links_six_main_current_verified.json')
src=src.replace(".replace('c34_output_cap_links','a_front_filter')",".replace('c34_output_cap_links','passive_rc_links')").replace("p/'export_a_front_filter.js'","p/'export_passive_rc_links.js'")
exec(compile(src,'native_passive_rc_links_audit','exec'))
