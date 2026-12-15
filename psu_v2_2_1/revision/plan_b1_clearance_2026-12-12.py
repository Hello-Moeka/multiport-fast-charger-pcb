from __future__ import annotations
import sys, json, zipfile, math, collections
from pathlib import Path
from shapely.geometry import Point, LineString
from shapely.ops import unary_union, nearest_points

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import audit_psu_v2_2_independent as A
EPCB=ROOT/'project'/'高压功率板_850W_v2_2'/'pcb'/'PCB2.epcb2'
GERBER=ROOT/'outputs'/'Gerber_PSU_V2_2_850W_4L.zip'
OUT=ROOT/'revision'/'b1_clearance_plan.json'
LAYERS=(1,15,16,2)
MASK_EXTS={1:'.GTS',2:'.GBS'}
TARGET_MASK_GAP=0.40 # mm: 0.35 required + 0.05 margin
MIN_CU_GAP=0.12      # mm: conservative candidate screen; final DRC remains authoritative
GRID=0.127           # 5 mil

p=A.parse_epcb2(EPCB)
z=zipfile.ZipFile(GERBER)
mask={}
for lay,ext in MASK_EXTS.items():
    fn=next(n for n in z.namelist() if n.upper().endswith(ext))
    gj=A.parse_gerber_geometry(z.read(fn).decode('utf-8',errors='replace'),mode='pads_mask')
    mask[lay]=unary_union(gj['dark_geoms'])

cu=collections.defaultdict(list)
for x in p['poured_polys']:
    if x['layer'] in LAYERS: cu[(x['layer'],x['net'])].append(x['geom'])
for t in p['tracks']:
    if t['layer'] in LAYERS:
        cu[(t['layer'],t['net'])].append(LineString([(t['x1'],t['y1']),(t['x2'],t['y2'])]).buffer(t['w']/2,cap_style=2,join_style=2))
for d,c in p['components'].items():
    for pad in c['pads']:
        for lay in pad['layers']:
            if lay in LAYERS: cu[(lay,pad['net'])].append(pad['geom'])
for v in p['vias']:
    disk=Point(v['x'],v['y']).buffer(v['dia']/2)
    for lay in LAYERS: cu[(lay,v['net'])].append(disk)
cu={k:unary_union(gs) for k,gs in cu.items() if gs}

# Track endpoints directly attached to each via, used to select a layer for a short bridge.
tracks_by_via=collections.defaultdict(list)
for v in p['vias']:
    for t in p['tracks']:
        if t['net']!=v['net']: continue
        if min(math.hypot(t['x1']-v['x'],t['y1']-v['y']),math.hypot(t['x2']-v['x'],t['y2']-v['y'])) < 0.015:
            tracks_by_via[v['id']].append(t)

viol=[]
for v in p['vias']:
    pt=Point(v['x'],v['y'])
    ds={lay:mask[lay].distance(pt)-v['drill']/2 for lay in mask}
    minlay=min(ds,key=ds.get)
    if ds[minlay] < .35-1e-6:
        viol.append((v,minlay,ds))

plan=[]
for v,nearest_layer,ds in viol:
    old=Point(v['x'],v['y'])
    foreign_by_layer={lay:unary_union([g for (ll,net),g in cu.items() if ll==lay and net!=v['net']]) for lay in LAYERS}
    direct=tracks_by_via.get(v['id'],[])
    candidate_layers=sorted({t['layer'] for t in direct})
    if not candidate_layers:
        candidate_layers=[lay for lay in LAYERS if (lay,v['net']) in cu and cu[(lay,v['net'])].buffer(.01).covers(old)]
    options=[]
    # Search octilinear offsets in 5 mil increments, favour shortest then largest actual clearance.
    for n in range(1,17):
        for dxu,dyu in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
            dx=dxu*GRID*n; dy=dyu*GRID*n
            newx=v['x']+dx; newy=v['y']+dy; new=Point(newx,newy)
            mg=min(mask[lay].distance(new)-v['drill']/2 for lay in mask)
            if mg<TARGET_MASK_GAP: continue
            via_cu_gap=min(foreign_by_layer[lay].distance(new)-v['dia']/2 for lay in LAYERS if not foreign_by_layer[lay].is_empty)
            if via_cu_gap<MIN_CU_GAP: continue
            viable=[]
            for lay in candidate_layers:
                width=max([t['w'] for t in direct if t['layer']==lay] or [.17])
                bridge=LineString([(v['x'],v['y']),(newx,newy)]).buffer(width/2,cap_style=2,join_style=2)
                bg=foreign_by_layer[lay].distance(bridge) if not foreign_by_layer[lay].is_empty else 999.
                if bg>=MIN_CU_GAP: viable.append((bg,lay,width))
            if not viable: continue
            bg,lay,width=max(viable)
            options.append((math.hypot(dx,dy),-min(mg,via_cu_gap,bg),newx,newy,mg,via_cu_gap,bg,lay,width,dx,dy))
        if options: break
    if not options:
        plan.append({'id':v['id'],'net':v['net'],'x_mm':v['x'],'y_mm':v['y'],'drill_mm':v['drill'],'diameter_mm':v['dia'],'mask_gap_mm':round(min(ds.values()),4),'status':'NO_SAFE_OCTILINEAR_MOVE','candidate_layers':candidate_layers,'adjacent_track_count':len(direct)})
        continue
    q=sorted(options)[0]
    dist,negmargin,nx,ny,mg,vg,bg,lay,width,dx,dy=q
    plan.append({'id':v['id'],'net':v['net'],'x_mm':round(v['x'],6),'y_mm':round(v['y'],6),'drill_mm':v['drill'],'diameter_mm':v['dia'],'mask_gap_before_mm':round(min(ds.values()),4),'target_x_mm':round(nx,6),'target_y_mm':round(ny,6),'move_mm':round(dist,4),'mask_gap_after_mm':round(mg,4),'via_copper_gap_after_mm':round(vg,4),'bridge_copper_gap_after_mm':round(bg,4),'bridge_layer':lay,'bridge_width_mm':width,'dx_mm':round(dx,6),'dy_mm':round(dy,6),'status':'CANDIDATE','adjacent_track_count':len(direct)})

out={'source_epcb2_sha256':__import__('hashlib').sha256(EPCB.read_bytes()).hexdigest(),'source_gerber_sha256':__import__('hashlib').sha256(GERBER.read_bytes()).hexdigest(),'via_count':len(p['vias']),'mask_opening_gap_requirement_mm':.35,'planning_margin_mm':.05,'minimum_copper_gap_screen_mm':MIN_CU_GAP,'violations':len(viol),'planned':sum(x['status']=='CANDIDATE' for x in plan),'unresolved':sum(x['status']!='CANDIDATE' for x in plan),'moves':plan}
OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:out[k] for k in ('source_epcb2_sha256','source_gerber_sha256','via_count','violations','planned','unresolved')},ensure_ascii=False))
for x in plan:
 print(x['status'],x['id'],x['net'],x.get('mask_gap_before_mm'),(x.get('x_mm'),x.get('y_mm')),'->',(x.get('target_x_mm'),x.get('target_y_mm')),'gap',x.get('mask_gap_after_mm'),'cu',x.get('via_copper_gap_after_mm'),x.get('bridge_copper_gap_after_mm'),'layer',x.get('bridge_layer'),'tracks',x.get('adjacent_track_count'))
