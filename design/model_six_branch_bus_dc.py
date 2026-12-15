"""2-D finite-volume sheet conductor model; not a thermal or fabrication signoff."""
import json,math,sys
from pathlib import Path
import numpy as np
from shapely import union_all,contains_xy
from shapely.geometry import Polygon,Point
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));proposal=read('six_branch_bus_feeds_proposal.json');assert len(proposal['plans'])==6 and not proposal['failures']
obs,state=load('copper_main_bus_root.json','pcb_after_c34_cap_escape.json','pads_after_c34_cap_escape.json');h=float(sys.argv[1]) if len(sys.argv)>1 else .25;rho=1.724e-5*(1+.00393*(80-20));thickness=.03;g=thickness/rho
xx,yy=np.meshgrid(np.arange(h/2,96,h),np.arange(h/2,96,h));root=read('main_bus_root_applied_plan.json');sources=root['via_xy'];ports={r['fuse']:r['via_xy'] for r in proposal['plans']};holes=union_all([Point(xy).buffer(.15,quad_segs=16) for xy in sources+sum(ports.values(),[])])
regions={};grids={};names={};next_id=1;node_port={};electrodes={'ROOT':union_all([Point(xy).buffer(.301,quad_segs=16) for xy in sources])};electrodes.update({fd:union_all([Point(xy).buffer(.301,quad_segs=16) for xy in xylist]) for fd,xylist in ports.items()})
for layer in [16,17]:
 shapes=[x['shape'] for x in obs if x['net']=='BUS_32V_FUSED' and layer in x['layers']]
 shapes.extend(Polygon(r['polygon_mm']) for plan in proposal['plans'] for r in plan['routes'] if r['layer']==layer)
 region=union_all(shapes).difference(holes);mask=contains_xy(region,xx,yy);regions[layer]=region;grid=np.full(xx.shape,-1,dtype=np.int32)
 electrode_masks={fd:contains_xy(shape,xx,yy)&mask for fd,shape in electrodes.items()}
 for j,i in zip(*np.nonzero(mask)):
  port=next((fd for fd,em in electrode_masks.items() if em[j,i]),None)
  if port=='ROOT':idx=0
  elif port:
   if port not in node_port:node_port[port]=next_id;next_id+=1
   idx=node_port[port]
  else:idx=next_id;next_id+=1
  grid[j,i]=idx
 grids[layer]=grid
 assert all(np.any(em) for em in electrode_masks.values())
assert len(node_port)==6
rows=[];cols=[];data=[];edges=[];degree=np.zeros(next_id-1)
for layer,grid in grids.items():
 for dy,dx in [(0,1),(1,0)]:
  a=grid[:grid.shape[0]-dy or None,:grid.shape[1]-dx or None];b=grid[dy:,dx:];valid=(a>=0)&(b>=0)&(a!=b)
  for j,i in zip(*np.nonzero(valid)):
   u=int(a[j,i]);v=int(b[j,i]);edges.append((u,v,layer,int(j),int(i),dy,dx))
   if u:degree[u-1]+=g
   if v:degree[v-1]+=g
   if u and v:rows.extend([u-1,v-1]);cols.extend([v-1,u-1]);data.extend([-g,-g])
rows.extend(range(next_id-1));cols.extend(range(next_id-1));data.extend(degree)
mat=coo_matrix((data,(rows,cols)),shape=(next_id-1,next_id-1)).tocsr();rhs=np.zeros(next_id-1)
currents={fd:(140 if fd in ['F801','F901','F1001','F1101'] else 112 if fd=='F1201' else 100)/(.9*31) for fd in ports}
for fd,current in currents.items():rhs[node_port[fd]-1]=-current
v=np.r_[0,spsolve(mat,rhs)];assert np.all(np.isfinite(v));residual=float(np.max(np.abs(mat@v[1:]-rhs)));assert residual<1e-7
loss=0;root_current=0;layer_losses={16:0,17:0};max_interior_edge_current=0
for u,w,l,j,i,dy,dx in edges:
 current=g*(v[u]-v[w]);ploss=current*(v[u]-v[w]);loss+=ploss;layer_losses[l]+=ploss
 if u==0:root_current+=current
 if w==0:root_current-=current
 if u and w and u not in node_port.values() and w not in node_port.values():max_interior_edge_current=max(max_interior_edge_current,abs(current))
input_power=sum(currents[fd]*(-v[node_port[fd]]) for fd in ports);assert abs(loss-input_power)<1e-7;assert abs(root_current-sum(currents.values()))<1e-7
result={'model':'2-D finite-volume sheet copper with two30um layers and ideal via electrodes','temperature_C':80,'grid_mm':h,'rho_ohm_mm':rho,'nodes':next_id,'source_A':root_current,'port_results':[{'fuse':fd,'input_A':currents[fd],'bus_drop_V':-float(v[node_port[fd]])} for fd in ports],'sheet_power_loss_W':loss,'layer_loss_W':layer_losses,'max_interior_edge_current_A':max_interior_edge_current,'residual_A':residual,'limits':['Not a thermal model; grid ignores subcell corners and plated-barrel resistance','Ideal equipotential via arrays; separately estimate via and external rail loss','760W port hardware allowance +12W auxiliary at31V and90pct efficiency; A public protocol output remains firmware-dependent','No current limit or operating power reduction introduced']}
assert max(r['bus_drop_V'] for r in result['port_results'])<.15,'Bus voltage loss exceeds allocation'
assert loss<3,'Inner bus DC loss exceeds allocation'
(p/('six_branch_bus_dc_model.json' if h==.25 else 'six_branch_bus_dc_model_refined.json')).write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
