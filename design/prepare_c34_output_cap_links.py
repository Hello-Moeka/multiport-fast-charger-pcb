import json
from pathlib import Path
from shapely.geometry import LineString,Point
from shapely import union_all
from copper_geometry import load
p=Path('design');rows=[r['candidates'][0] for r in json.loads((p/'c_output_cap_via_candidates.json').read_text(encoding='utf-8')) if r['candidates']];assert [r['net'] for r in rows]==['C3_VOUT','C4_VOUT'];o,state=load('copper_four_c_vout_transition.json','pcb_four_c_vout_transition.json','pads_four_c_vout_transition.json')
for r in rows:
 o.append({'net':r['net'],'layers':[1,2,15,16,17,18],'des':'via','id':'proposed','shape':Point(r['xy']).buffer(.25)})
 for key,layer in [('top_points',1),('back_points',2)]:o.append({'net':r['net'],'layers':[layer],'des':'track','id':'proposed','shape':LineString(r[key]).buffer(.125)})
reports=[];src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
for b in [300,400]:check(f'C{b//100}_VOUT',[f'R{b+1}.1',f'C{b+9}.1',f'C{b+14}.1'])
(p/'c34_output_cap_links_offline_verified.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
header=(p/'apply_c123_vout_transition.js').read_text(encoding='utf-8').split('const plan=')[0].replace('!==592','!==620').replace('!==162','!==171')
body="""await eda.pcb_Document.save();for(const r of rows){if(!await eda.pcb_PrimitiveVia.create(r.net,r.xy[0]/.0254,r.xy[1]/.0254,.3/.0254,.5/.0254,0,null,{topSolderMask:-.3/.0254,bottomSolderMask:-.3/.0254},false))throw Error('Bypass via');for(const [key,layer] of [['top_points',1],['back_points',2]]){const [a,b]=r[key];if(!await eda.pcb_PrimitiveLine.create(r.net,layer,a[0]/.0254,a[1]/.0254,b[0]/.0254,b[1]/.0254,.25/.0254,false))throw Error('Bypass branch');}}for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('Pour');await eda.pcb_Document.save();return {bypass_caps_connected:['C314','C414'],via_count:2};"""
(p/'apply_c34_output_cap_links.js').write_text(header+'const rows='+json.dumps(rows)+';\n'+body,encoding='utf-8');print('C314/C414 offline connected; mutator prepared')
