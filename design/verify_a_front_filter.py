import sys,json,math
from pathlib import Path
from shapely import union_all
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));sys.argv=['verify_controller_supply_stage.py','a_front_filter','1','2','3','4'];src=(p/'verify_controller_supply_stage.py').read_text(encoding='utf-8')
extra="""for b in [100,200,300,400]:
 check(f'C{b//100}_VBUS_SENSE',[f'U{b+1}.24',f'R{b+4}.2'])
 check(f'C{b//100}_VOUT',[f'L{b+1}.2',f'R{b+1}.1',f'C{b+6}.1',f'C{b+7}.1',f'C{b+8}.1'])
for b in [300,400]:
 check(f'C{b//100}_VOUT',[f'R{b+1}.1',f'C{b+9}.1',f'C{b+14}.1'])
for b in [500,600]:
 check(f'A{b//100-4}_VOUT',[f'R{b+1}.1',f'U{b+1}.9',f'C{b+13}.1'])
 check(f'A{b//100-4}_CSNA',[f'R{b+1}.2',f'U{b+1}.8',f'C{b+13}.2'])
"""
src=src.replace("d=read('drc_'+stage",extra+"d=read('drc_'+stage");exec(compile(src,'native_a_front_filter_audit','exec'))
plans=read('front_filter_quiet_links_proposal.json')['plans'];pos={q['des']:q for q in read('pads_a_front_filter.json')['result']};assert [r['des'] for r in plans]==['C513','C613']
for r in plans:
 c=pos[r['des']];assert c['layer']==1
 for q in r['pads']:
  pad=next(z for z in o if z['des']==r['des'] and z.get('number')==q['number']);assert math.dist(pad['center'],q['center'])<.005,(r['des'],'native pad mismatch',pad['center'],q['center'])
filterids={q['id'] for q in read('a_front_filter_apply.json')['result']['filters']};src=(p/'prepare_a_front_filter_mutator.py').read_text(encoding='utf-8');src=src[src.index("oldquiet=set("):src.index("(p/'a_front_filter_offline_verified.json')")];src=src.replace("filterids={q['id'] for q in newfilters};",'');exec(compile(src,'native_filter_quiet_star_audit','exec'));(p/'a_front_filter_native_quiet_star_audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
src=(p/'finalize_c34_output_cap_progress.py').read_text(encoding='utf-8');src=src[src.index('for b in [100,200,300,400,500,600]:'):src.index('e=read(')];src=src.replace('six_pre_output_main_current_native_verified.json','a_front_filter_six_main_current_verified.json');exec(compile(src,'native_six_main_current_audit','exec'))
src=(p/'export_c34_output_cap_links.js').read_text(encoding='utf-8').replace('c34_output_cap_links','a_front_filter');(p/'export_a_front_filter.js').write_text(src,encoding='utf-8');print('Native cap positions, 12 quiet stars and six main current paths verified')
