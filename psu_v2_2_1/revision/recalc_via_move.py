import sys,zipfile,math,json,collections
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely.ops import unary_union
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'));import audit_psu_v2_2_independent as A
EPCB=ROOT/'project'/'高压功率板_850W_v2_2'/'pcb'/'PCB2.epcb2';GERBER=ROOT/'outputs'/'Gerber_V2_2_1_B1_POST_RESIZE.zip';OUT=ROOT/'revision'/'b1_required_moves_actual_drills.json'
LAYERS=(1,15,16,2);MASK_EXTS={1:'.GTS',2:'.GBS'};REQ=.35;MARGIN=.01;MINCU=.12;GRID=.0254;MAX=60
p=A.parse_epcb2(EPCB);z=zipfile.ZipFile(GERBER);mask={}
for lay,ext in MASK_EXTS.items():
 fn=next(n for n in z.namelist() if n.upper().endswith(ext));g=A.parse_gerber_geometry(z.read(fn).decode('utf-8',errors='replace'),mode='pads_mask');mask[lay]=unary_union(g['dark_geoms'])
cu=collections.defaultdict(list)
for x in p['poured_polys']:
 if x['layer'] in LAYERS:cu[(x['layer'],x['net'])].append(x['geom'])
for t in p['tracks']:
 if t['layer'] in LAYERS:cu[(t['layer'],t['net'])].append(LineString([(t['x1'],t['y1']),(t['x2'],t['y2'])]).buffer(t['w']/2,cap_style=2,join_style=2))
for c in p['components'].values():
 for pd in c['pads']:
  for lay in pd['layers']:
   if lay in LAYERS:cu[(lay,pd['net'])].append(pd['geom'])
for v in p['vias']:
 d=Point(v['x'],v['y']).buffer(v['dia']/2)
 for lay in LAYERS:cu[(lay,v['net'])].append(d)
cu={k:unary_union(gs) for k,gs in cu.items() if gs};tr=collections.defaultdict(list)
for v in p['vias']:
 for t in p['tracks']:
  if t['net']==v['net'] and min(math.hypot(t['x1']-v['x'],t['y1']-v['y']),math.hypot(t['x2']-v['x'],t['y2']-v['y']))<.015:tr[v['id']].append(t)
viol=[]
for v in p['vias']:
 pt=Point(v['x'],v['y']);drill=v['drill'];gap=min(mask[l].distance(pt)-drill/2 for l in mask)
 if gap<REQ+MARGIN-1e-6:viol.append((v,gap,drill))
results=[]
for v,g0,drill in viol:
 old=Point(v['x'],v['y']);direct=tr[v['id']];layers=sorted({t['layer'] for t in direct}) or [l for l in LAYERS if (l,v['net']) in cu and cu[(l,v['net'])].buffer(.01).covers(old)]
 foreign={l:unary_union([g for (ll,net),g in cu.items() if ll==l and net!=v['net']]) for l in LAYERS};opts=[]
 for n in range(1,MAX+1):
  for ux,uy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
   dx=ux*GRID*n;dy=uy*GRID*n;nx=v['x']+dx;ny=v['y']+dy;pt=Point(nx,ny);mg=min(mask[l].distance(pt)-drill/2 for l in mask)
   if mg<REQ+MARGIN:continue
   vc=min(foreign[l].distance(pt)-v['dia']/2 for l in LAYERS if not foreign[l].is_empty)
   if vc<MINCU:continue
   valid=[]
   for l in layers:
    ts=[t for t in direct if t['layer']==l];w=max([t['w'] for t in ts] or [.17]);bridge=LineString([(v['x'],v['y']),(nx,ny)]).buffer(w/2,cap_style=2,join_style=2);bg=foreign[l].distance(bridge) if not foreign[l].is_empty else 999
    if bg>=MINCU:valid.append((bg,l,w))
   if valid:
    bg,l,w=max(valid);opts.append((math.hypot(dx,dy),-min(mg,vc,bg),dx,dy,mg,vc,bg,l,w))
  if opts:break
 if not opts:results.append({'id':v['id'],'net':v['net'],'x_mm':v['x'],'y_mm':v['y'],'drill_mm':drill,'mask_gap_mm':round(g0,6),'status':'NO_SAFE_MOVE'});continue
 dist,neg,dx,dy,mg,vc,bg,l,w=min(opts)
 results.append({'id':v['id'],'net':v['net'],'x_mm':v['x'],'y_mm':v['y'],'drill_mm':drill,'mask_gap_before_mm':round(g0,6),'dx_mm':round(dx,6),'dy_mm':round(dy,6),'move_mm':round(dist,6),'mask_gap_after_mm':round(mg,6),'via_copper_gap_after_mm':round(vc,6),'bridge_copper_gap_after_mm':round(bg,6),'bridge_layer':l,'bridge_width_mm':w,'status':'CANDIDATE','adjacent_tracks':[t['id'] for t in direct]})
out={'epcb_sha256':__import__('hashlib').sha256(EPCB.read_bytes()).hexdigest(),'gerber_sha256':__import__('hashlib').sha256(GERBER.read_bytes()).hexdigest(),'assumption':'current as-designed drill diameters (0.3 mm and 0.401 mm), no hypothetical resizing','minimum_mask_gap_mm':REQ,'planning_margin_mm':MARGIN,'minimum_copper_gap_mm':MINCU,'moves':results};OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
from collections import Counter
print(json.dumps({'violations':len(viol),'status':dict(Counter(x['status'] for x in results)),'items':[x for x in results if x['status']!='CANDIDATE'],'output':str(OUT)},ensure_ascii=False,indent=2))


