from copper_geometry import load
from pathlib import Path
import matplotlib.pyplot as plt
objects,state=load('copper_before_sw_power.json')
fig,axs=plt.subplots(1,2,figsize=(14,9))
for ax,idx in zip(axs,[1,5]):
 names=[f'Q{idx*100+1}',f'Q{idx*100+2}',f'L{idx*100+1}']
 targets=[o for o in objects if o['des'] in names]
 bounds=[o['shape'].bounds for o in targets];xmin=min(b[0] for b in bounds)-3;xmax=max(b[2] for b in bounds)+3;ymin=min(b[1] for b in bounds)-3;ymax=max(b[3] for b in bounds)+3
 for o in objects:
  if 1 not in o['layers']:continue
  shape=o['shape'];b=shape.bounds
  if b[2]<xmin or b[0]>xmax or b[3]<ymin or b[1]>ymax:continue
  col='green' if o['net'].endswith('_SW') else 'gray' if o['net']=='GND' else 'red'
  geoms=[shape] if shape.geom_type=='Polygon' else shape.geoms
  for q in geoms:ax.fill(*q.exterior.xy,color=col,alpha=.45)
  if o.get('number'):ax.text(*o['center'],o['des']+'.'+o['number'],fontsize=6)
 ax.set(xlim=(xmin,xmax),ylim=(ymin,ymax),aspect='equal',title=f'channel {idx}');ax.grid()
fig.savefig(Path('design/sw_power_geometry.png'),dpi=160)
for o in objects:
 if o['des'] in ['Q101','Q102','L101','Q501','Q502','L501']:print(o['des'],o.get('number'),o['net'],o.get('center'),o['shape'].bounds)
