import json
from pathlib import Path
from shapely.geometry import Point,Polygon
from shapely import union_all
from copper_geometry import load
p=Path('design')
plan=json.loads((p/'c_vout_power_via_proposal.json').read_text(encoding='utf-8'))['plans'][:3]
assert all(not r['conflicts'] for r in plan)
o,state=load('copper_pre_output_before.json','pcb_four_c_sense_complete.json','pads_four_c_sense_complete.json')
for r in plan:
 for xy in r['vias']:o.append({'des':'via','net':r['net'],'layers':[1,2,15,16,17,18],'shape':Point(xy).buffer(.3),'id':'proposed'})
 for f in r['fills']:o.append({'des':'fill','net':r['net'],'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254),'id':'proposed'})
reports=[]
src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
for b in [100,200,300]:check(f'C{b//100}_VOUT',[f'L{b+1}.2',f'R{b+1}.1',f'C{b+6}.1',f'C{b+7}.1',f'C{b+8}.1'])
src=(p/'audit_six_kelvin_pair_pickups.py').read_text(encoding='utf-8');src=src[src.index("plans=read("):];src=src.replace("(p/'six_kelvin_pair_pickup_audit.json')","(p/'c123_vout_offline_kelvin_audit.json')");obs=o;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));exec(src)
(p/'c123_vout_offline_verified.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
header="""const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('PCB');if((await eda.pcb_PrimitiveLine.getAll()).length!==421||(await eda.pcb_PrimitiveVia.getAll()).length!==592||(await eda.pcb_PrimitiveFill.getAll()).length!==162)throw Error('Copper changed');
"""
body="""const polygon=q=>eda.pcb_MathPolygon.createPolygon([q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))]);await eda.pcb_Document.save();
for(const r of plan){for(const xy of r.vias)if(!await eda.pcb_PrimitiveVia.create(r.net,xy[0]/.0254,xy[1]/.0254,.3/.0254,.6/.0254,0,null,{topSolderMask:-.4/.0254,bottomSolderMask:-.4/.0254},false))throw Error('Power via');for(const f of r.fills)if(!await eda.pcb_PrimitiveFill.create(f.layer,polygon(f.polygon_mm),f.net,0,0,false))throw Error('Power fill');}
for(const p of await eda.pcb_PrimitivePour.getAll())if(!await p.rebuildCopperRegion())throw Error('Pour');await eda.pcb_Document.save();return {connected_inductor_to_shunt:plan.map(r=>r.net),added_vias:24,added_fills:6};
"""
(p/'apply_c123_vout_transition.js').write_text(header+'const plan='+json.dumps(plan)+';\n'+body,encoding='utf-8')
print('C123 transition connectivity and quiet pickups qualified; mutator prepared')
