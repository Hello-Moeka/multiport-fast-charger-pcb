from pathlib import Path
exec(Path('design/plan_a_bootstrap_vin.py').read_text(encoding='utf-8-sig').split('for r in rows:')[0])
obs,state=load('copper_c_vin_before.json','pcb_a_controller_vin.json','pads_a_controller_vin.json');rows=read('c_input_bypass_escape_candidates.json');plans=[]
for r in rows[:2]:
 net=r['net'];xy=r['candidates'][0]['xy'];pad=r['pad'];g=Point(xy).buffer(.25);assert not failures(g,[1,2,15,16,17,18],net,'via');stub=LineString([xy,pad]).buffer(.125);assert not failures(stub,[2],net,'line');f=[]
 for ly in [17,18,15,16]:
  own=union_all([q['shape'] for q in obs if q['net']==net and ly in q['layers']]);ep=nearest_points(Point(xy),own.buffer(-.15))[1]
  try:f=route(net,ly,xy,[ep.x,ep.y],.25);break
  except (ValueError,AssertionError):continue
 assert f,(net,'No path')
 plans.append({'net':net,'cap':r['cap'],'via':xy,'stub':[xy,pad],'route':f});obs.append({'net':net,'des':'newvia','layers':[1,2,15,16,17,18],'shape':g});obs.append({'net':net,'des':'newtrack','layers':[2],'shape':stub});obs.append({'net':net,'des':'newfill','layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)});print(net,'back stub',LineString([xy,pad]).length,'route',f['layer'],f['length_mm'])
(p/'c12_input_bypass_plan.json').write_text(json.dumps(plans,indent=2),encoding='utf-8')
