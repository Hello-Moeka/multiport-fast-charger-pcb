import json,math
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point,LineString,Polygon
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_c_sense_before.json','pcb_c4_controller_vin.json','pads_c4_controller_vin.json');r=read('complete_four_c_sense_plan.json');o=[q for q in o if q.get('id') not in r['remove']]
for t in r['trims']:
 q=next(q for q in o if q.get('id')==t['id']);q['shape']=Polygon(t['polygon_mm']).buffer(.00254)
 for i,poly in enumerate(t['extra_polygons_mm']):o.append({'des':'fill','id':t['id']+'-piece'+str(i),'net':t['net'],'layers':[t['layer']],'shape':Polygon(poly).buffer(.00254)})
for l in r['gate_lines']:o.append({'des':'newtrack','net':l['net'],'layers':[l['layer']],'shape':LineString(l['points']).buffer(l['width_mm']/2)})
for s in r['rows']:
 o.extend([{'des':'fill','id':s['net']+'-top','net':s['net'],'layers':[1],'shape':Polygon(s['top_polygon_mm']).buffer(.00254)},{'des':'newtrack','net':s['net'],'layers':[2],'shape':LineString(s['stub']).buffer(.09)}])
 for v in s['vias']:o.append({'des':'newvia','net':v['net'],'center':v['xy'],'layers':[1,2,15,16,17,18],'shape':Point(v['xy']).buffer(.25)})
 for f in s['paths']:o.append({'des':'fill','id':s['net']+'-inner','net':s['net'],'layers':[f['layer']],'shape':Polygon(f['polygon_mm']).buffer(.00254)})
reports=[];src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")]);check('MAIN_IN_RAW',['J1401.3','F1401.1']);check('BUS_32V_FUSED',['F1401.2']+[d+'.1' for d in ['F801','F901','F1001','F1101','F1201','F1301']]);swreports=[]
for b,fd in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101'),(500,'F1201'),(600,'F1301')]:
 port=f'C{b//100}' if b<500 else f'A{b//100-4}';check(port+'_VIN',[fd+'.2',f'U{b+1}.{22 if b<500 else 19}',f'C{b+5}.1',f'Q{b+1}.8']);check(port+'_VBUS',[f'Q{b+3 if b<500 else b+4}.1',f'J{b+1}.A4' if b<500 else f'J{b+1}.1']+([f'R{b+4}.1'] if b<500 else [f'U{b+1}.11']));check(port+'_BST',[f'U{b+1}.{19 if b<500 else 15}',f'C{b+12}.1']);check(port+'_HG',[f'U{b+1}.{21 if b<500 else 17}',f'Q{b+1}.4']);check(port+'_SW',[f'U{b+1}.{20 if b<500 else 18}',f'Q{b+1}.1',f'Q{b+2}.8',f'L{b+1}.1',f'C{b+12}.2'])
 if b<500:check(port+'_GATE',[f'U{b+1}.23',f'Q{b+3}.4']);check(port+'_VBUS_SENSE',[f'U{b+1}.24',f'R{b+4}.2'])
 a=(p/'audit_c1_joint_vin_offline.py').read_text(encoding='utf-8');exec(a[a.index('sw=[q for q in o'):a.index('new=[q for q in o')].replace('C1_SW',port+'_SW').replace("'Q101'",repr(f'Q{b+1}')));swreports.append(port)
new=[q for q in o if q['des'] in ['newvia','newtrack'] or (q['des']=='fill' and q['id'].endswith(('-top','-inner')))];bad=[]
for q in new:
 for t in o:
  if q is t or q['net']==t['net'] or not set(q['layers'])&set(t['layers']):continue
  margin=.1524 if t['des']!='fill' or t['net'].endswith(('_HG','_GATE','_VBUS_SENSE','_NTC')) else .254
  if q['shape'].distance(t['shape'])<margin-1e-5:bad.append([q['net'],t['net'],t.get('id',t.get('number')),q['shape'].distance(t['shape'])])
assert not bad,bad
vias=[q for q in o if q['des'] in ['via','newvia']]
for q in [q for q in o if q['des']=='newvia']:
 for t in vias:
  if q is t:continue
  xy=t.get('center') or [t['shape'].centroid.x,t['shape'].centroid.y];assert math.dist(q['center'],xy)>.6-1e-5,('Hole spacing',q['net'],t.get('id'))
(p/'four_c_sense_offline_verified.json').write_text(json.dumps({'status':'OFFLINE_NOT_APPLIED','network_checks':reports,'all_six_SW_layer_regions_connected':swreports,'new_copper_conflicts':bad,'native_drc_pending':True},indent=2),encoding='utf-8');print('Qualified offline',len(reports),'net checks; all six SW power regions connected')

