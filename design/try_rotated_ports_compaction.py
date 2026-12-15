"""A reversible placement proposal: rotate the six USBs and reuse freed front area."""
import json,math
from pathlib import Path
p=Path(__file__).resolve().parent
ns={'__file__':str(p/'plan_electrical_core_placement.py')}
exec((p/'plan_electrical_core_placement.py').read_text(encoding='utf-8').split('c1=[')[0],ns)
box,pack,keepout=None,ns['pack'],None
parts=ns['parts'];geom=ns['geometry'];docs=ns['docs']
rows=json.loads((p/'electrical_core_placement_plan.json').read_text(encoding='utf-8'))['plan']
poses={r['des']:[r['x_mm'],r['y_mm'],r['rotation']] for r in rows};sides={r['des']:r['layer'] for r in rows}
box=ns['box']
for d,q in poses.items():
 n=int(''.join(filter(str.isdigit,d)))
 if 300<=n<400:q[1]-=.75
 if 400<=n<500:q[1]-=.75
 if 600<=n<700:q[1]-=3.3
for d,dy in [('F1001',-.75),('F1101',-.75),('F1301',-3.3)]:poses[d][1]+=dy
for i in [1,2]:
 for suffix in [1,2]:poses[f'C{i*100+suffix}'][1]+=.5
 poses[f'F{(i+7)*100+1}'][1]+=.5
 poses[f'C{i*100+4}'][0]+=.45;poses[f'C{i*100+4}'][2]=0
 poses[f'C{i*100+9}'][0]+=2.3;poses[f'C{i*100+9}'][1]-=.1
 poses[f'Q{i*100+4}'][1]+=4.4
for i in [5,6]:
 ox,oy=(65.1,10.5 if i==5 else 51.2)
 poses[f'R{i*100+2}']=[ox+26.2,oy+10.3,0]
poses['R402']=[58.4,55.0,0]
for d,x,y in [('J101',6,5.2),('J201',16.5,5.2),('J301',38.3,5.2),('J401',48.8,5.2),('J501',26.75,9.5),('J601',59.05,9.5)]:poses[d]=[x,y,90]
# Port-side capacitors follow each connector and retain their electrical net.
for i in range(1,5):
 q=poses[f'J{i*100+1}'];poses[f'C{i*100+21}']=[q[0]-3.0,q[1],90]
for i in [5,6]:
 q=poses[f'J{i*100+1}'];poses[f'C{i*100+19}']=[q[0]-3.1,q[1],0]
poses.update({'J1401':[13.15,87.5,90],'F1401':[21.5,87.21,90],
 'C1404':[31,86.9,0],'C1405':[44,86.9,0],'D1401':[37.25,77.4,0],
 'U701':[78.35,7.5,180],'L701':[88,6.5,0],
 'C701':[78.35,1.85,180],'C702':[73.35,1.85,0],'C705':[80.5,8,0],'J701':[65.8,5.6,90]})
sides['C705']=2

def keepouts():
 out=[]
 for d,q in poses.items():
  if sides[d]!=1:continue
  x,y,angle=q;a=math.radians(angle);co=math.cos(a);si=math.sin(a)
  for r in docs[parts[d]['footprint']['uuid']]['records']:
   if r['header']['type']!='PAD':continue
   t=r['data'];w=t['defaultPad'].get('width',0)*.0254;h=t['defaultPad'].get('height',0)*.0254
   through=(t.get('hole') or {}).get('width',0)>0
   thermal=d.startswith(('U','Q')) and w>=2 and h>=2
   if not through and not thermal:continue
   u=t['centerX']*.0254;v=t['centerY']*.0254;cx=x+u*co-v*si;cy=y+u*si+v*co
   a2=math.radians(angle+t.get('padAngle',0));dx=(abs(w*math.cos(a2))+abs(h*math.sin(a2)))/2;dy=(abs(w*math.sin(a2))+abs(h*math.cos(a2)))/2
   g=.25 if thermal else .1;out.append([cx-dx-g,cy-dy-g,cx+dx+g,cy+dy+g])
 return out
kp=keepouts()
repack=[d for d in poses if d.startswith(('C7','R7','C14','R14')) and sides[d]==2]
repack+=['C1402','C1403'];sides['C1402']=sides['C1403']=2
# Include any displaced bottom passive that now obstructs a thermal/through-hole window.
for d,q in poses.items():
 if sides[d]!=2 or d in repack:continue
 b=box(d,*q)
 if any(b[0]<k[2]+.25 and b[2]>k[0]-.25 and b[1]<k[3]+.25 and b[3]>k[1]-.25 for k in kp):repack.append(d)
fixed={d:q for d,q in poses.items() if sides[d]==2 and d not in repack}
preferred={d:tuple(poses[d][:2]) for d in repack}
preferred.update({'C703':(88,6),'C704':(88,9),'C705':(80.5,8),'R701':(79,8),'R702':(80,8),'R703':(79,8),'R704':(83,8),'C706':(79,8),'C707':(79,8),'C1402':(20,86),'C1403':(23,88)})
poses.update(pack(repack,[.5,.5,97.5,95.5],{},preferred=preferred,obstacles=fixed,extra_boxes=kp,target_poses={d:q for d,q in poses.items() if sides[d]==1},step=.2))
fail=[];boxes={d:box(d,*q) for d,q in poses.items()}
for d,b in boxes.items():
 if b[0]<.499 or b[1]<.499 or b[2]>97.501 or b[3]>95.501:fail.append(['outside',d,b])
for i,(d,b) in enumerate(boxes.items()):
 for e,k in list(boxes.items())[i+1:]:
  if sides[d]==sides[e] and b[0]<k[2]+.25 and b[2]>k[0]-.25 and b[1]<k[3]+.25 and b[3]>k[1]-.25:fail.append(['same-side gap',d,e])
for i in range(1,7):
 d=f'J{i*100+1}';x,y,a=poses[d];w,h=(8,12) if i<5 else (10,18);b=[x-w/2,y-h/2,x+w/2,y+h/2]
 for e,k in boxes.items():
  if e==d or sides[e]!=1:continue
  if not (e.startswith(('J','L')) or geom[parts[e]['footprint']['uuid']]['has_through_hole']):continue
  if b[0]<k[2] and b[2]>k[0] and b[1]<k[3] and b[3]>k[1]:fail.append(['plug/tall',d,e])
out={'status':'offline rotated-USB size trial; not applied','outline_mm':[98,96],'parts':len(poses),'top_parts':sum(s==1 for s in sides.values()),'thermal_windows_mm':kp,'failures':fail,'plan':[{'des':d,'x_mm':q[0],'y_mm':q[1],'rotation':q[2],'layer':sides[d]} for d,q in poses.items()],'limitations':['Nominal connector boot envelopes; physical plug samples still required','Fan converter moved to port-side free area; local decoupling and switching loop need fresh audit','Existing gate lines must follow translated channels; all previously prepared decoupling scripts are invalid for this layout']}
(p/'rotated_usb_compaction_trial.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('trial',out['outline_mm'],'parts',len(poses),'repacked',len(repack),'failures',fail)
