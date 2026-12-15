from pathlib import Path
p=Path('design');s=(p/'plan_a_detect_ground_corridors.py').read_text(encoding='utf-8')
s=s.replace('import json,math','import json,math,itertools').replace('copper_six_output_mos.json','copper_six_output_mos_current.json')
start=s.index(' for x in (87,');end=s.index(' assert found,',start)
s=s[:start]+''' for x1,y1,x2,y2 in itertools.product((82.95,83.3,82.6),(32.5,32.,31.5),(86.8,87.2,86.4),(36.9,37.4,36.4)):
  ends=[[x1,y1+(i-5)*40.7],[x2,y2+(i-5)*40.7]];circles=[Point(xy).buffer(.3,quad_segs=64) for xy in ends];paths=[[a,ends[0]],[b,ends[1]]];stroke=union_all([LineString(q).buffer(.15) for q in paths]);vias=union_all(circles)
  if vias.distance(allobs)<.18 or vias.distance(fillobs)<.254 or stroke.distance(back)<.18:continue
  if any(math.dist(xy,[v['x']*.0254,v['y']*.0254])<.65 for xy in ends for v in state['vias']):continue
  fills=[]
  for net in nets:
   region=union_all([o['shape'] for o in old if o['net']==net]).difference(union_all([stroke,vias]).buffer(.275,quad_segs=4));pieces=[region] if region.geom_type=='Polygon' else list(region.geoms);selected=[q for q in pieces if all(q.covers(Point(t)) for t in targetmaps[net])]
   if len(selected)!=1:break
   fills.append({'net':net,'polygons':[[list(xy) for xy in q.exterior.coords] for q in noholes(selected[0])]})
  if len(fills)==2:found={'port':port,'ids':sorted(ids),'nets':nets,'paths':paths,'vias':ends,'fills':fills};break
''' + s[end:]
s=s.replace('a_detect_ground_corridor_proposal.json','a_separate_ground_exits_proposal.json').replace("r['via']","r['vias']").replace('apply_a_detect_ground_corridors.js','apply_a_separate_ground_exits.js')
s=s.replace("const v=await eda.pcb_PrimitiveVia.create('GND',r.via[0]/.0254,r.via[1]/.0254", "for(const xy of r.vias){const v=await eda.pcb_PrimitiveVia.create('GND',xy[0]/.0254,xy[1]/.0254")
s=s.replace('created.push(v.getState_PrimitiveId());for(let i=1;i<r.path.length;i++){const a=r.path[i-1],b=r.path[i];', 'created.push(v.getState_PrimitiveId());}for(const path of r.paths)for(let i=1;i<path.length;i++){const a=path[i-1],b=path[i];')
(p/'plan_a_separate_ground_exits.py').write_text(s,encoding='utf-8')
