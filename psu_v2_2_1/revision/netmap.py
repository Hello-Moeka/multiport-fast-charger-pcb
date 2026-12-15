import sys,zipfile
from pathlib import Path
import matplotlib.pyplot as plt
from shapely.geometry import LineString
from shapely.ops import unary_union
r=Path(__file__).resolve().parents[1];sys.path.insert(0,str(r/'scripts'));import audit_psu_v2_2_independent as A
p=A.parse_epcb2(next((r/'project').glob('*v2_2/pcb/PCB2.epcb2')))
fig,ax=plt.subplots(figsize=(12,8),dpi=200)
colors={'VOUT_31V5':'#d62728','VOUT_RET_NEG':'#2ca02c','SGND':'#1f77b4','SR_DRAIN_A':'#ff7f0e','SR_DRAIN_B':'#9467bd'}
for pp in p['poured_polys']:
 if pp['layer']==2 and pp['net'] in colors:
  g=pp['geom'];geoms=list(g.geoms) if hasattr(g,'geoms') else [g]
  for q in geoms:
   x,y=q.exterior.xy;ax.fill(x,y,color=colors[pp['net']],alpha=.30)
for t in p['tracks']:
 if t['layer']==2 and t['net'] in colors:
  ax.plot([t['x1'],t['x2']],[t['y1'],t['y2']],color=colors[t['net']],linewidth=max(.35,t['w']*1.2),alpha=.75)
for v in p['vias']:
 if v['net'] in colors: ax.scatter(v['x'],v['y'],s=8,c=colors[v['net']],edgecolors='black',linewidths=.2)
for d in ['J401','R410','R411','C401','C402','C403','C404','C416','T301']:
 c=p['components'].get(d)
 if c: ax.text(c['x_mm'] if 'x_mm' in c else c['body_geom'].centroid.x,c['y_mm'] if 'y_mm' in c else c['body_geom'].centroid.y,d,fontsize=6)
ax.set_xlim(108,150);ax.set_ylim(0,100);ax.set_aspect('equal');ax.invert_yaxis();ax.grid(True,alpha=.2);ax.legend(handles=[plt.Line2D([0],[0],color=v,lw=4,label=k) for k,v in colors.items()],fontsize=6,loc='upper left');ax.set_title('V2.2 bottom copper nets (read-only parse)');fig.tight_layout();out=r/'revision'/'bottom_output_netmap.png';fig.savefig(out);print(out)
