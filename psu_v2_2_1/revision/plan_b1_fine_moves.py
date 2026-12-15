from __future__ import annotations
import sys,zipfile,math,json
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely.ops import unary_union
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import audit_psu_v2_2_independent as A
EPCB=ROOT/'project'/'高压功率板_850W_v2_2'/'pcb'/'PCB2.epcb2';GERBER=ROOT/'outputs'/'Gerber_V2_2_1_B1_CHECK.zip'
IDS={'39960a63e8a8ed9e','01e878391faf7469','ce6db5e04f73768d','ffac0c4887ce8b01'}
LAYERS=(1,15,16,2);targetDrill=.2;targetGap=.36;minCu=.102;grid=.00254;steps=100
p=A.parse_epcb2(EPCB);z=zipfile.ZipFile(GERBER);mask={}
for l,e in {1:'.GTS',2:'.GBS'}.items():
 g=A.parse_gerber_geometry(z.read(next(n for n in z.namelist() if n.upper().endswith(e))).decode('utf-8',errors='replace'),mode='pads_mask');mask[l]=unary_union(g['dark_geoms'])
cu={}
for v in p['vias']:
 cu.setdefault((None,None),[])
# per layer union copper by net
by={}
for l in LAYERS:
 for net in set([x['net'] for x in p['vias']]+[x['net'] for x in p['tracks']]+[x['net'] for x in p['poured_polys']]+[pd['net'] for c in p['components'].values() for pd in c['pads']]):
  gs=[]
  gs += [x['geom'] for x in p['poured_polys'] if x['layer']==l and x['net']==net]
  gs += [LineString([(x['x1'],x['y1']),(x['x2'],x['y2'])]).buffer(x['w']/2,cap_style=2,join_style=2) for x in p['tracks'] if x['layer']==l and x['net']==net]
  gs += [pd['geom'] for c in p['components'].values() for pd in c['pads'] if l in pd['layers'] and pd['net']==net]
  gs += [Point(x['x'],x['y']).buffer(x['dia']/2) for x in p['vias'] if x['net']==net]
  if gs:by[(l,net)]=unary_union(gs)
trby={}
for v in p['vias']:
 trby[v['id']]=[t for t in p['tracks'] if t['net']==v['net'] and min(math.hypot(t['x1']-v['x'],t['y1']-v['y']),math.hypot(t['x2']-v['x'],t['y2']-v['y']))<.015]
out=[]
for v in p['vias']:
 if v['id'] not in IDS:continue
 old=Point(v['x'],v['y']);direct=trby[v['id']];layers=sorted(set(t['layer'] for t in direct));foreign={l:unary_union([g for (ll,n),g in by.items() if ll==l and n!=v['net']]) for l in LAYERS};opts=[]
 initial=min(mask[l].distance(old)-targetDrill/2 for l in mask)
 for n in range(1,steps+1):
  for ux,uy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
   dx=ux*grid*n;dy=uy*grid*n;pt=Point(v['x']+dx,v['y']+dy);mg=min(mask[l].distance(pt)-targetDrill/2 for l in mask)
   if mg<targetGap:continue
   vc=min(foreign[l].distance(pt)-v['dia']/2 for l in LAYERS if not foreign[l].is_empty)
   if vc<minCu:continue
   for l in layers:
    ts=[t for t in direct if t['layer']==l];w=max([t['w'] for t in ts] or [.17]);bridge=LineString([(v['x'],v['y']),(v['x']+dx,v['y']+dy)]).buffer(w/2,cap_style=2,join_style=2);bg=foreign[l].distance(bridge) if not foreign[l].is_empty else 999
    if bg>=minCu:opts.append((math.hypot(dx,dy),-min(mg,vc,bg),dx,dy,mg,vc,bg,l,w))
  if opts:break
 if opts:
  dist,neg,dx,dy,mg,vc,bg,l,w=min(opts)
  out.append({'id':v['id'],'net':v['net'],'initial_gap_after_drill_mm':round(initial,6),'dx_mm':round(dx,6),'dy_mm':round(dy,6),'move_mm':round(dist,6),'gap_mm':round(mg,6),'copper_gap_mm':round(vc,6),'bridge_gap_mm':round(bg,6),'layer':l,'width_mm':w,'line_ids':[t['id'] for t in direct],'status':'CANDIDATE'})
 else:out.append({'id':v['id'],'net':v['net'],'initial_gap_after_drill_mm':round(initial,6),'status':'NO_SAFE_MOVE'})
print(json.dumps(out,indent=2))
