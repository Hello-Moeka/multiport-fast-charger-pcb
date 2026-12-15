import json,math,base64
from collections import Counter
from shapely.geometry import Polygon
from shapely import affinity,union_all
from pathlib import Path
p=Path(__file__).resolve().parent;read=lambda n:json.loads((p/n).read_text(encoding='utf-8'))
plan=read('rigid_width_compaction_proposal.json')
old={c['des']:c for c in read('pcb_before_width_compaction.json')['result']['components']}
native=read('pcb_after_width_compaction.json')['result'];new={c['des']:c for c in native['components']}
assert set(old)==set(new) and len(new)==235
targets={r['des']:r for r in plan['component_translations']}
for d,c in new.items():
 a=old[d];delta=targets.get(d,{}).get('dx_mm',0)/.0254
 assert a['uniqueId']==c['uniqueId'] and a['footprint']==c['footprint'] and a['layer']==c['layer'] and a['rotation']==c['rotation'],d
 assert abs(a['x']+delta-c['x'])<.01 and abs(a['y']-c['y'])<.01,d
 assert sorted((q['padNumber'],q.get('net')) for q in a['pads'])==sorted((q['padNumber'],q.get('net')) for q in c['pads']),d
for d in ['J101','J201','J301','J401','J501','J601']:assert new[d]['rotation']==90
outline=next(o for o in native['outlines'] if o['id']=='461e85ccaeb417f5')['source'];xy=outline[:2]+outline[3:];assert abs(max(xy[::2])*.0254-96)<.001 and abs(max(xy[1::2])*.0254-96)<.001
oldc=read('copper_kelvin_four_pairs.json')['result'];newc=read('copper_after_width_compaction.json')['result']
assert [len(newc[k]) for k in ['lines','vias','fills']]==[353,414,75]
move={r['id']:r['dx_mm']/.0254 for r in plan['copper_translations']};repair={r['id'] for r in plan['fill_repairs']}
viaids={}
trackids={}
for name in read('width_recovery_create_track_batches.json'):
 for r in read(Path(name).stem+'_response.json')['result']['created']:trackids[r['oldId']]=r['newId']
for name in read('width_via_geometry_repair_batches.json'):
 for r in read(Path(name).stem+'_response.json')['result']['replaced']:viaids[r['oldId']]=r['newId']
repairrows={r['id']:r for r in plan['fill_repairs']};fill_deviations=[]
def polygon(r):
 s=r['polygon'];v=s[:2]+s[3:];return Polygon([(v[i]*.0254,v[i+1]*.0254) for i in range(0,len(v),2)])
def near(a,b):
 if isinstance(a,(int,float)) and isinstance(b,(int,float)):return abs(a-b)<.0001
 if isinstance(a,dict) and isinstance(b,dict):return set(a)==set(b) and all(near(a[k],b[k]) for k in a)
 return a==b
for key in ['lines','vias','fills']:
 if key=='lines':
  byid={q['id']:q for q in newc[key]};assert set(byid)==set(trackids.values())
  for a in oldc[key]:
   b=byid[trackids[a['id']]];delta=move.get(a['id'],0)
   assert a['net']==b['net'] and a['layer']==b['layer'] and abs(a['width']-b['width'])<.0001
   assert all(abs(a[k]+(delta if k.startswith('x') else 0)-b[k])<.0001 for k in ['x1','x2','y1','y2']),a['id']
  continue
 byid={q['id']:q for q in newc[key]};assert set(byid)=={viaids.get(q['id'],q['id']) if key=='vias' else q['id'] for q in oldc[key]}
 for a in oldc[key]:
  b=byid[viaids.get(a['id'],a['id']) if key=='vias' else a['id']];delta=move.get(a['id'],0);assert a['net']==b['net']
  if key=='lines':assert a['layer']==b['layer'] and abs(a['width']-b['width'])<.01 and all(abs(a[k]+(delta if k.startswith('x') else 0)-b[k])<.01 for k in ['x1','x2','y1','y2']),a['id']
  elif key=='vias':assert abs(a['x']+delta-b['x'])<.01 and abs(a['y']-b['y'])<.01 and near(a['diameter'],b['diameter']) and near(a['holeDiameter'],b['holeDiameter']) and near(a['mask'],b['mask']),(a['id'],a,b)
  else:
   expected=union_all([Polygon(q) for q in repairrows[a['id']]['polygons_mm']]) if a['id'] in repair else affinity.translate(polygon(a),delta*.0254,0)
   actual=polygon(b);error=expected.hausdorff_distance(actual)
   fill_deviations.append({'id':a['id'],'hausdorff_mm':error})
   assert a['layer']==b['layer'] and abs(a['width']-b['width'])<.01 and error<.0001,(a['id'],error)
drc=read('drc_after_width_compaction.json')['result'];groups={g['name']:sum(len(n['list']) for n in g['list']) for g in drc['errors']}
assert set(groups)<= {'Connection Error'},groups
active=['GND']+[f'{x}_{n}' for x in ['C1','C2','C3','C4','A1','A2'] for n in ['HG','GATE']]+['C1_CSN','C2_CSN']
errors=[n['name'] for g in drc['errors'] for n in g['list'] if n['name'] in active];assert not errors,errors
out={'outline_mm':[96,96],'components':235,'top':sum(c['layer']==1 for c in new.values()),'bottom':sum(c['layer']==2 for c in new.values()),'ports_rotated_90':True,'component_identity_footprint_layer_rotation_padnets_unchanged':True,'component_positions_verified':True,'existing_tracks_vias_fills_translations_verified':True,'max_fill_geometry_deviation_mm':max(r['hausdorff_mm'] for r in fill_deviations),'native_DRC_groups':groups,'active_gate_HG_C12_CSN_ground_errors':errors,'limitations':['Other nets still require routing.','Not final fabrication/thermal/current/firmware qualification.','Actual plug and enclosure samples remain to be checked.']}
(p/'width_compaction_verified.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');print(out)
