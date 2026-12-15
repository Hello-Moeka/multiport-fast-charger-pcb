import json
from pathlib import Path
from shapely import union_all,affinity
from shapely.geometry import Point,LineString,Polygon
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));plans=read('front_filter_quiet_links_proposal.json')['plans'];assert [r['des'] for r in plans]==['C513','C613'];o,state=load('copper_pre_filter_relayout.json','pcb_c34_output_cap_links.json','pads_c34_output_cap_links.json');positions={q['des']:q for q in read('pads_c34_output_cap_links.json')['result']};newfilters=[]
for r in plans:
 old=positions[r['des']];pads=[q for q in o if q['des']==r['des']];o=[q for q in o if q['des']!=r['des'] and q.get('id') not in r['remove_lines']]
 for q in pads:
  shape=affinity.translate(affinity.rotate(affinity.scale(affinity.rotate(affinity.translate(q['shape'],-old['x']*.0254,-old['y']*.0254),-old['rotation'],origin=(0,0)),xfact=1,yfact=-1,origin=(0,0)),r['rotation'],origin=(0,0)),r['x_mm'],r['y_mm']);o.append(dict(q,shape=shape,center=[shape.centroid.x,shape.centroid.y],layers=[1]))
 for k,f in enumerate(r['routes']):
  obs={'net':f['net'],'layers':[1],'des':'fill','id':r['des']+'filter'+str(k),'shape':Polygon(f['polygon_mm']).buffer(.00254)};newfilters.append(obs);o.append(obs)
reports=[];src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
for b in [500,600]:
 check(f'A{b//100-4}_VOUT',[f'R{b+1}.1',f'U{b+1}.9',f'C{b+13}.1']);check(f'A{b//100-4}_CSNA',[f'R{b+1}.2',f'U{b+1}.8',f'C{b+13}.2'])
oldquiet=set(read('six_kelvin_pair_route_ids.json'));filterids={q['id'] for q in newfilters};audit=[]
for r in read('six_kelvin_pair_plans.json'):
 pad=next(q for q in o if q['des']==r['target'] and q['net']==r['net']);area=0
 for layer in [1,15,16,17,18,2]:
  branches=union_all([q['shape'] for q in o if q['net']==r['net'] and layer in q['layers'] and ((q.get('id') in oldquiet and q['des'] in ['track','via']) or q.get('id') in filterids)]).difference(pad['shape'].buffer(.014));power=union_all([q['shape'] for q in o if q['net']==r['net'] and layer in q['layers'] and q['des']=='fill' and q.get('id') not in filterids]);area+=branches.intersection(power).area
 assert area<1e-6,(r['net'],'filter branch early power merge',area);audit.append({'net':r['net'],'early_power_merge_mm2':area})
(p/'a_front_filter_offline_verified.json').write_text(json.dumps({'connected':reports,'quiet_audit':audit},indent=2),encoding='utf-8')
header=(p/'apply_c123_vout_transition.js').read_text(encoding='utf-8').split('const plan=')[0].replace('!==421','!==427').replace('!==592','!==622').replace('!==162','!==171')
body="""const polygon=q=>eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]);for(const r of plan){const c=await eda.pcb_PrimitiveComponent.get(r.id);if(!c||c.getState_Designator()!==r.des||c.getState_Layer()!==2)throw Error('Cap guard');}await eda.pcb_Document.save();const filters=[];for(const r of plan){for(const id of r.remove_lines)if(!await eda.pcb_PrimitiveLine.delete(id))throw Error('Old branch');if(!await eda.pcb_PrimitiveComponent.modify(r.id,{layer:1,x:r.x_mm/.0254,y:r.y_mm/.0254,rotation:r.rotation}))throw Error('Filter placement');for(const f of r.routes){const z=await eda.pcb_PrimitiveFill.create(1,polygon(f.polygon_mm),f.net,0,0,false);if(!z)throw Error('Quiet filter');filters.push({id:z.getState_PrimitiveId(),net:f.net,des:r.des});}}for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('Pour');await eda.pcb_Document.save();return {caps:plan.map(r=>r.des),filters};"""
(p/'apply_a_front_filter.js').write_text(header+'const plan='+json.dumps(plans)+';\n'+body,encoding='utf-8');print('Two A front filters and twelve quiet stars qualified; mutator prepared')
