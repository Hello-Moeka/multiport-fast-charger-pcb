from __future__ import annotations
import sys,zipfile,math,collections,json,hashlib
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely.ops import unary_union
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import audit_psu_v2_2_independent as A
EPCB=ROOT/'project'/'高压功率板_850W_v2_2'/'pcb'/'PCB2.epcb2';GERBER=ROOT/'outputs'/'Gerber_V2_2_1_B1_CHECK.zip';OUT=ROOT/'revision'/'b1_required_moves.json'
LAYERS=(1,15,16,2);MASK_EXTS={1:'.GTS',2:'.GBS'};REQ=.35;MARGIN=.005;MINCU=.105;GRID=.0254;MAX=40
p=A.parse_epcb2(EPCB);z=zipfile.ZipFile(GERBER);mask={}
for lay,ext in MASK_EXTS.items():
 fn=next(n for n in z.namelist() if n.upper().endswith(ext));g=A.parse_gerber_geometry(z.read(fn).decode('utf-8',errors='replace'),mode='pads_mask');mask[lay]=unary_union(g['dark_geoms'])
cu=collections.defaultdict(list)
for x in p['poured_polys']:
 if x['layer'] in LAYERS:cu[(x['layer'],x['net'])].append(x['geom'])
for t in p['tracks']:
 if t['layer'] in LAYERS:cu[(t['layer'],t['net'])].append(LineString([(t['x1'],t['y1']),(t['x2'],t['y2'])]).buffer(t['w']/2,cap_style=2,join_style=2))
for c in p['components'].values():
 for pad in c['pads']:
  for lay in pad['layers']:
   if lay in LAYERS:cu[(lay,pad['net'])].append(pad['geom'])
for v in p['vias']:
 d=Point(v['x'],v['y']).buffer(v['dia']/2)
 for lay in LAYERS:cu[(lay,v['net'])].append(d)
cu={k:unary_union(gs) for k,gs in cu.items() if gs}
tr_by_v=collections.defaultdict(list)
for v in p['vias']:
 for t in p['tracks']:
  if t['net']==v['net'] and min(math.hypot(t['x1']-v['x'],t['y1']-v['y']),math.hypot(t['x2']-v['x'],t['y2']-v['y']))<.015:tr_by_v[v['id']].append(t)
results=[]
for v in p['vias']:
 old=Point(v['x'],v['y']);gap=min(mask[l].distance(old)-v['drill']/2 for l in mask)
 if gap>=REQ-MARGIN:continue
 direct=tr_by_v.get(v['id'],[]);layers=sorted({t['layer'] for t in direct}) or [l for l in LAYERS if (l,v['net']) in cu and cu[(l,v['net'])].buffer(.01).covers(old)]
 foreign={l:unary_union([g for (ll,n),g in cu.items() if ll==l and n!=v['net']]) for l in LAYERS}
 opts=[]
 for n in range(1,MAX+1):
  for ux,uy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
   dx=ux*GRID*n;dy=uy*GRID*n;nx=v['x']+dx;ny=v['y']+dy;pt=Point(nx,ny)
   mg=min(mask[l].distance(pt)-v['drill']/2 for l in mask)
   if mg<REQ+MARGIN:continue
   vc=min(foreign[l].distance(pt)-v['dia']/2 for l in LAYERS if not foreign[l].is_empty)
   if vc<MINCU:continue
   viable=[]
   for l in layers:
    width=max([t['w'] for t in direct if t['layer']==l] or [.17]);bridge=LineString([(v['x'],v['y']),(nx,ny)]).buffer(width/2,cap_style=2,join_style=2);bg=foreign[l].distance(bridge) if not foreign[l].is_empty else 999
    if bg>=MINCU:viable.append((bg,l,width))
   if viable:
    bg,l,w=max(viable);opts.append((math.hypot(dx,dy),nx,ny,mg,vc,bg,l,w,dx,dy))
  if opts:break
 if not opts:results.append({'id':v['id'],'net':v['net'],'x_mm':v['x'],'y_mm':v['y'],'drill_mm':v['drill'],'mask_gap_mm':gap,'status':'NO_SAFE_MOVE'});continue
 dist,nx,ny,mg,vc,bg,l,w,dx,dy=min(opts)
 results.append({'id':v['id'],'net':v['net'],'x_mm':v['x'],'y_mm':v['y'],'drill_mm':v['drill'],'mask_gap_before_mm':round(gap,4),'target_x_mm':round(nx,6),'target_y_mm':round(ny,6),'move_mm':round(dist,4),'mask_gap_after_mm':round(mg,4),'via_copper_gap_after_mm':round(vc,4),'bridge_copper_gap_after_mm':round(bg,4),'bridge_layer':l,'bridge_width_mm':w,'dx_mm':round(dx,6),'dy_mm':round(dy,6),'status':'CANDIDATE','adjacent_tracks':[t['id'] for t in direct]})
out={'epcb_sha256':hashlib.sha256(EPCB.read_bytes()).hexdigest(),'gerber_sha256':hashlib.sha256(GERBER.read_bytes()).hexdigest(),'minimum_mask_gap_mm':REQ,'planning_margin_mm':MARGIN,'minimum_copper_gap_mm':MINCU,'moves':results}
OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'count':len(results),'items':results,'output':str(OUT)},ensure_ascii=False,indent=2))
