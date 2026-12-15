import json,math
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely import union_all
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,s=load('copper_c_vin_before.json','pcb_a_controller_vin.json','pads_a_controller_vin.json');r=read('c_joint_fanout_proposal.json')[0];base=[q for q in o if q.get('id') not in r['remove'] and q['des']!='C112'];base=[q for q in base if q['des']!='fill' or q['net']!='C1_SW'];sources={n:next(q for q in o if q['des']=='U101' and q.get('number')==str(num))['center'] for n,num in [('HG',21),('GATE',23),('VIN',22)]};candidates={}
for n,src in sources.items():
 net='C1_'+n;foreign=[q for q in base if q['net']!=net and q['shape'].distance(Point(src))<6];via_block=union_all([q['shape'].buffer(.25+(.254 if q['des']=='fill' else .1524)+.006) for q in foreign]);line_block=union_all([q['shape'].buffer(.08+.00254+(.254 if q['des']=='fill' else .1524)+.006) for q in foreign if 1 in q['layers']]);rows=[]
 for ix,iy in [(ix,iy) for ix in range(180,230) for iy in range(520,615)]:
  xy=[ix*.05,iy*.05]
  if via_block.covers(Point(xy)):continue
  possible=[[src,xy]]
  for escape in [11.25,11.15,11.05,10.95,10.75]:
   possible.extend([[src,[escape,src[1]],xy],[src,[escape,src[1]],[escape,xy[1]],xy]])
  for pts in possible:
   if LineString(pts).intersects(line_block):continue
   shape=LineString(pts).buffer(.08).buffer(.00254);v=Point(xy).buffer(.25);rows.append({'net':net,'via':xy,'path':pts,'length':LineString(pts).length,'shape':shape,'vshape':v});break
 rows.sort(key=lambda x:x['length']);candidates[n]=rows;print(n,'candidates',len(rows),flush=True)
solutions=[]
for g in candidates['GATE'][:120]:
 for v in candidates['VIN'][:200]:
  if g['vshape'].distance(v['vshape'])<.16 or g['shape'].distance(v['shape'])<.16 or g['vshape'].distance(v['shape'])<.16 or v['vshape'].distance(g['shape'])<.16:continue
  for h in candidates['HG'][:200]:
   if any(h['vshape'].distance(q['vshape'])<.16 or h['shape'].distance(q['shape'])<.16 or h['vshape'].distance(q['shape'])<.16 or q['vshape'].distance(h['shape'])<.16 for q in [g,v]):continue
   solutions.append([g,v,h]);break
  if solutions:break
 if solutions:break
serial=[[{k:v for k,v in q.items() if k not in ['shape','vshape']} for q in sol] for sol in solutions];print('Solutions',json.dumps(serial),flush=True);(p/'c1_joint_source_search.json').write_text(json.dumps({'status':'offline_not_applied','solutions':serial,'counts':{k:len(v) for k,v in candidates.items()}},indent=2),encoding='utf-8')
