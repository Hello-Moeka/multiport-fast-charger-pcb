import json
from pathlib import Path
from shapely.geometry import LineString
from shapely import union_all
from copper_geometry import load
p=Path('design');objects,state=load('copper_six_output_ground_returns.json','pcb_a_output_corrected_verified.json','pads_a_output_corrected_verified.json');props=json.loads((p/'output_ground_return_proposal.json').read_text(encoding='utf-8'))['plans'];rows=[]
for r in props:
 i=int(r['port'][1])+(4 if r['port'].startswith('A') else 0);caps=[next(o['center'] for o in objects if o['des']==f'C{i*100+n}' and o.get('number')=='2') for n in [7,8]];foreign=union_all([o['shape'] for o in objects if o['net']!='GND' and 2 in o['layers']]);fobs=union_all([o['shape'] for o in objects if o['net']!='GND' and 2 in o['layers'] and o['des']=='fill'])
 segments=[{'start':caps[0],'end':caps[1],'width_mm':.8},{'start':caps[1] if i<=4 else caps[0],'end':r['ground_vias_mm'][2 if i<=4 else 0],'width_mm':.6}]
 for s in segments:
  shape=LineString([s['start'],s['end']]).buffer(s['width_mm']/2);gap=shape.distance(foreign);fgap=shape.distance(fobs);assert gap>=.18 and fgap>=.254,(r['port'],gap,fgap);s['foreign_clearance_mm']=gap
 rows.append({'port':r['port'],'segments':segments})
(p/'output_ground_explicit_links_proposal.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
code="const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');const plan="+json.dumps(rows)+";const created=[];for(const r of plan)for(const s of r.segments){const l=await eda.pcb_PrimitiveLine.create('GND',2,s.start[0]/.0254,s.start[1]/.0254,s.end[0]/.0254,s.end[1]/.0254,s.width_mm/.0254,false);if(!l)throw Error('Line failed');created.push({port:r.port,id:l.getState_PrimitiveId()});}for(const p of await eda.pcb_PrimitivePour.getAll())await p.rebuildCopperRegion();await eda.pcb_Document.save();return {created};"
(p/'apply_output_ground_explicit_links.js').write_text(code,encoding='utf-8');print('explicit ground paths',len(rows)*2)
