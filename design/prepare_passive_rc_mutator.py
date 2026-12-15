import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point,Polygon
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));rows=read('passive_rc_links_proposal.json')['rows'];assert len(rows)==5;o,state=load('copper_pre_c_filter_joint.json','pcb_a_front_filter.json','pads_a_front_filter.json')
for r in rows:o.append({'net':r['net'],'layers':[2],'des':'fill','id':'proposed','shape':Polygon(r['polygon_mm']).buffer(.00254)})
reports=[];src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
for r in rows:check(r['net'],r['pads'])
(p/'passive_rc_links_offline_verified.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
header=(p/'apply_a_front_filter.js').read_text(encoding='utf-8').split('const plan=')[0].replace('!==171','!==175')
body="""const polygon=q=>eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]);await eda.pcb_Document.save();const created=[];for(const r of plan){const f=await eda.pcb_PrimitiveFill.create(2,polygon(r.polygon_mm),r.net,0,0,false);if(!f)throw Error('Passive RC route');created.push({id:f.getState_PrimitiveId(),net:r.net});}for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('Pour');await eda.pcb_Document.save();return {created};"""
(p/'apply_passive_rc_links.js').write_text(header+'const plan='+json.dumps(rows)+';\n'+body,encoding='utf-8');print('Five passive routes qualified; mutator prepared')
