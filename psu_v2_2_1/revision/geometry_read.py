from pathlib import Path
import sys,zipfile,collections,shapely,math
from shapely.geometry import Point
from shapely.ops import unary_union
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'scripts'))
import audit_psu_v2_2_independent as A
pcb=next((root/'project').glob('*v2_2/pcb/PCB2.epcb2')); p=A.parse_epcb2(pcb); z=zipfile.ZipFile(next((root/'outputs').glob('Gerber*zip')))
def mask(ext):
 s=A.parse_gerber_geometry(z.read(next(n for n in z.namelist() if n.upper().endswith(ext))).decode(),'pads_mask');return unary_union(s['dark_geoms']).difference(unary_union(s['clear_geoms']))
masks=unary_union([mask('.GBS'),mask('.GTS')]); print('board',p['board_poly'].bounds,'mask',masks.bounds)
for d in ['J401','R410','R411','Q401','Q402','Q403','Q404','C401','C402','C403','C404','C416','T301','R601','F601','PS601','C303','D202','HS1B','RT201','D201','D202','L201','C201']:
 c=p['components'].get(d);print(d,('no' if not c else (c['fp_title'],c['body_geom'].bounds,[(a['num'],a['net'],[round(v,2) for v in a['geom'].centroid.coords[0]],a.get('hole_w_mm'),a.get('hole_d'),a['is_tht']) for a in c['pads']])))
vs=p['vias'];print('bad count',sum(masks.distance(Point(v['x'],v['y']))-v['drill']/2<.35 for v in vs)); print(vs[0],p['tracks'][0]);print(p['components']['J401']['pads'][0]);print('parts copper',[(s['net'],s['layer'],round(s['geom'].area,2)) for s in p['poured_polys'] if s['net'] in ('VOUT_31V5','SGND','VOUT_RET_NEG','PFC_SW','V_PFC_400V')]);print('manual mask',[(k,[g.bounds for g in gs]) for k,gs in p['mask_openings'].items()]);print('pcb via max mill',max(v['drill'] for v in vs));print(z.namelist());
