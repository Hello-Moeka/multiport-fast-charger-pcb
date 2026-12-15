import json
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point,Polygon
from copper_geometry import load
p=Path('design');read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_a_input_caps_relocated.json','pcb_a_input_caps_relocated.json','pads_a_input_caps_relocated.json');reports=[]
def check(net,names):
 objects=[x for x in o if x['net']==net];regions={};parent={}
 for layer in [1,15,16,17,18,2]:
  m=union_all([x['shape'].buffer(.00001) for x in objects if layer in x['layers']]);regions[layer]=[m] if m.geom_type=='Polygon' else list(m.geoms)
  for j,g in enumerate(regions[layer]):parent[(layer,j)]=(layer,j)
 def find(k):
  while parent[k]!=k:parent[k]=parent[parent[k]];k=parent[k]
  return k
 def node(l,xy):
  keys=[(l,j) for j,g in enumerate(regions[l]) if g.covers(Point(xy))];assert len(keys)==1,(net,l,xy,keys);return keys[0]
 for x in objects:
  if len(x['layers'])<2:continue
  xy=x.get('center') or [x['shape'].centroid.x,x['shape'].centroid.y];keys=[node(l,xy) for l in x['layers']]
  for k in keys[1:]:parent[find(k)]=find(keys[0])
 nodes=[]
 for name in names:
  des,num=name.split('.');candidates=[x for x in objects if x['des']==des and x.get('number')==num];assert candidates,name;x=max(candidates,key=lambda x:x['shape'].area);nodes.append(find(node(x['layers'][0],x['center'])))
 assert len(set(nodes))==1,(net,'Disconnected required pads',names,nodes)
 floating=[]
 for x in objects:
  if x['des']!='fill':continue
  key=find(node(x['layers'][0],[x['shape'].representative_point().x,x['shape'].representative_point().y]))
  if key!=nodes[0]:floating.append(x['id'])
 assert not floating,(net,'Floating power fills',floating)
 reports.append({'net':net,'verified_connected_pads':names,'floating_power_fills':floating})
check('MAIN_IN_RAW',['J1401.3','F1401.1'])
check('BUS_32V_FUSED',['F1401.2','C1402.1','C1403.1','C1404.1','C1405.1','D1401.2','R1401.1']+[fd+'.1' for fd in ['F801','F901','F1001','F1101','F1201','F1301']])
for b,fd in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101'),(500,'F1201'),(600,'F1301')]:
 net=f'C{b//100}_VIN' if b<500 else f'A{b//100-4}_VIN';names=[fd+'.2',f'Q{b+1}.8']+[f'C{b+k}.1' for k in ([1,2,3,4] if b<500 else [1,3])];check(net,names)

for b in [100,200,300,400]:
 check(f"C{b//100}_VBUS",[f"J{b+1}.{n}" for n in ["A4","A9","B4","B9"]]+[f"C{b+21}.1"])

for b in [100,200,300,400]:
 check(f"C{b//100}_GATE",[f"U{b+1}.23",f"Q{b+3}.4"])
check("C2_VBUS",["Q203.1","Q203.2","Q203.3","J201.A4","J201.A9","J201.B4","J201.B9","C221.1"])
check("C1_VBUS",["Q103.1","Q103.2","Q103.3","J101.A4","J101.A9","J101.B4","J101.B9","C121.1"])

for b in [300,400]:
 check(f"C{b//100}_VBUS",[f"Q{b+3}.{n}" for n in ["1","2","3"]]+[f"J{b+1}.{n}" for n in ["A4","A9","B4","B9"]]+[f"C{b+21}.1"])

for b in [100,200,300,400]:
 check(f"C{b//100}_VBUS",[f"R{b+4}.1",f"J{b+1}.A4",f"Q{b+3}.1"])

for b in [500,600]:
 check(f"A{b//100-4}_VBUS",[f"Q{b+4}.{n}" for n in ["1","2","3"]]+[f"J{b+1}.1",f"C{b+19}.1"])

for b,fd in [(500,"F1201"),(600,"F1301")]:
 check(f"A{b//100-4}_VIN",[fd+".2",f"Q{b+1}.8",f"C{b+3}.1",f"C{b+4}.1"])
d=read("drc_a_input_caps_relocated.json")["result"];assert [g["name"] for g in d["errors"]]==["Connection Error"];n=sum(len(x["list"]) for g in d["errors"] for x in g["list"]);counts={k:len(state[k]) for k in state};(p/"a_input_caps_relocated_verified.json").write_text(json.dumps({"counts":counts,"connection_error_entries":n,"verified":reports},indent=2));print(counts,"connection entries",n,"all main bus and four C local VBUS connected")
