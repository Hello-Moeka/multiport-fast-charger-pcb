"""Electrical anchors plus conservative envelope placement, not a route/DRC signoff."""
import json, math
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parent
read=lambda n:json.loads((root/n).read_text(encoding='utf-8'))
pcb=read('pcb_compact_intermediate2.json')['result']['components']
parts={c['des']:c for c in pcb}
geometry=read('ntc_geometry_audit.json')['footprint_envelopes']
docs=read('ntc_export_documents.json')
placements={}

def box(des,x,y,angle):
    b=geometry[parts[des]['footprint']['uuid']]['bounds_mm']
    a=math.radians(angle); co=round(math.cos(a),9); si=round(math.sin(a),9)
    q=[(x+u*co-v*si,y+u*si+v*co) for u,v in [(b[0],b[1]),(b[0],b[3]),(b[2],b[1]),(b[2],b[3])]]
    return [min(t[0] for t in q),min(t[1] for t in q),max(t[0] for t in q),max(t[1] for t in q)]

def pins(des,x,y,angle):
    net={str(p['padNumber']):p['net'] for p in parts[des]['pads']}
    a=math.radians(angle);co=round(math.cos(a),9);si=round(math.sin(a),9)
    out=[]
    for r in docs[parts[des]['footprint']['uuid']]['records']:
        if r['header']['type']!='PAD':continue
        d=r['data'];u=d['centerX']*.0254;v=d['centerY']*.0254
        n=net.get(str(d['num']))
        if n and n not in ['GND','BUS_32V_FUSED']:
            out.append((n,x+u*co-v*si,y+u*si+v*co))
    return out

def put(des,x,y,a=0): placements[des]=[x,y,a]

def pack(group,bounds,anchors,preferred=None,step=.25,gap=.35,obstacles=None,extra_boxes=None,target_poses=None):
    local={d:list(p) for d,p in anchors.items()}
    def clashes(b,k,g=gap):
        return b[0]<k[2]+g-1e-7 and b[2]>k[0]-g+1e-7 and b[1]<k[3]+g-1e-7 and b[3]>k[1]-g+1e-7
    for d,p in local.items():
        b=box(d,*p)
        if any(b[i]<bounds[i]-1e-6 for i in [0,1]) or any(b[i]>bounds[i]+1e-6 for i in [2,3]):
            raise ValueError(('Anchor outside',d,b,bounds))
        for e,q in local.items():
            if d<e and clashes(b,box(e,*q),.25):raise ValueError(('Anchor clash',d,e,b,box(e,*q)))
    todo=[d for d in group if d not in local]
    # Larger unanchored parts first; passive placement prefers relevant IC pins.
    todo.sort(key=lambda d:-(box(d,0,0,0)[2]-box(d,0,0,0)[0])*(box(d,0,0,0)[3]-box(d,0,0,0)[1]))
    xs=np.arange(bounds[0],bounds[2]+.001,step);ys=np.arange(bounds[1],bounds[3]+.001,step)
    X,Y=np.meshgrid(xs,ys);X=X.ravel();Y=Y.ravel()
    for des in todo:
        best=None
        targets={}
        for d,p in {**(target_poses or {}),**local}.items():
            for n,x,y in pins(d,*p): targets.setdefault(n,[]).append((x,y,1 if d.startswith('U') else .25))
        for angle in [0,90,180,270]:
            b=box(des,0,0,angle)
            valid=(X+b[0]>=bounds[0])&(Y+b[1]>=bounds[1])&(X+b[2]<=bounds[2])&(Y+b[3]<=bounds[3])
            for d,p in {**(obstacles or {}),**local}.items():
                k=box(d,*p)
                valid &= ~((X+b[0]<k[2]+gap)&(X+b[2]>k[0]-gap)&(Y+b[1]<k[3]+gap)&(Y+b[3]>k[1]-gap))
            for k in (extra_boxes or []):
                valid &= ~((X+b[0]<k[2]+gap)&(X+b[2]>k[0]-gap)&(Y+b[1]<k[3]+gap)&(Y+b[3]>k[1]-gap))
            ix=np.flatnonzero(valid)
            if not len(ix):continue
            xx=X[ix];yy=Y[ix];score=np.zeros(len(ix))
            for n,u,v in pins(des,0,0,angle):
                ts=targets.get(n,[])
                if not ts:continue
                ic=[t for t in ts if t[2]==1]
                # Input/output bypasses stay with nearby power terminals; signals prefer IC.
                used=ic or ts
                if n.endswith(('_VIN','_VOUT','_VBUS','_SW')):used=ts
                distances=np.stack([(xx+u-t[0])**2+(yy+v-t[1])**2 for t in used])
                score+=np.sqrt(distances.min(axis=0))
            if preferred and des in preferred:
                tx,ty=preferred[des];score+=3*np.hypot(xx-tx,yy-ty)
            score+=.001*(xx+yy)+.005*(angle/90)
            i=int(np.argmin(score));candidate=(float(score[i]),float(xx[i]),float(yy[i]),angle)
            if best is None or candidate<best:best=candidate
        if best is None:raise ValueError(('No space',des,len(local),bounds))
        local[des]=list(best[1:])
    return local

c1=[d for d in parts if 100<=int(''.join(filter(str.isdigit,d)))<200]+['F801']
c_back=[f'C{i}' for i in range(113,123)]+['R103','R104','R105']
c_front=[d for d in c1 if d not in c_back and d!='J101']
c_anchors={
 'C101':[5.5,5.5,0],'C102':[16,5.5,0],'C106':[26.5,5.5,0],
 'F801':[2,16,90],
 'Q101':[7.5,14.9,0],'Q102':[13.5,14.85,180],
 'C103':[7.5,20.1,0],'C104':[14.5,20.1,0],
 'U101':[11.5,26.15,180],'C105':[5.7,23.5,90],'C112':[11.5,22.5,0],
 'C109':[15,26.15,90],'C110':[8,24.55,90],'C111':[6.8,27.75,0],
 'L101':[22.2,16.5,0], 'C107':[29.3,19.2,90],'C108':[29.3,14.1,90],
 'R101':[20,24.3,0],'R102':[28.15,24.3,0],
 'Q103':[20,30.2,0],'Q104':[28.6,30.2,0], 'RT101':[2.7,21.5,0]
}
c=pack(c_front,[0,0,32,34.5],c_anchors)
side={}
for index,(ox,oy) in enumerate([(.5,10.5),(32.8,10.5),(.5,45.5),(32.8,45.5)],1):
    for d,p in c.items():
        new='F'+str((index+7)*100+1) if d=='F801' else d.rstrip('0123456789')+str(index*100+int(''.join(filter(str.isdigit,d)))%100)
        put(new,p[0]+ox,p[1]+oy,p[2]);side[new]=1

# A channels use a wider inductor. Control and switch pair share the same face.
a1=[d for d in parts if 500<=int(''.join(filter(str.isdigit,d)))<600]+['F1201']
a_back=['C509','C513','C514','C515','C516','C517','C518','C520','C521','R503','R504']
a_front=[d for d in a1 if d not in a_back and d!='J501']
a_anchors={
 'C501':[5.5,5.5,0],'C502':[16,5.5,0],'C506':[26.5,5.5,0],
 'F1201':[2,16,90],
 'Q501':[7.5,14.9,0],'Q502':[13.5,14.85,180],
 'C503':[7.5,20.1,0],'C504':[13.9,20.1,0],
 'U501':[11.5,26.15,180],'C505':[5.7,23.5,90],
 'C510':[8,24.55,90],'C511':[6.8,27.75,0],'C512':[11.5,22.5,0],
 'L501':[24.3,19.4,180],
 'C507':[21.9,29.2,0],'C508':[27.6,29.2,0],
 'R501':[22.1,33.2,0],'R502':[20.55,37.1,0],
 'C519':[5.7,33.5,0], 'RT501':[2.7,21.5,0],
 'Q503':[28.2,41,90]
}
a=pack(a_front,[0,0,32,43.6],a_anchors)
for index,(ox,oy) in enumerate([(65.1,10.5),(65.1,54.5)],5):
    for d,p in a.items():
        new='F'+str((index+7)*100+1) if d=='F1201' else d.rstrip('0123456789')+str(index*100+int(''.join(filter(str.isdigit,d)))%100)
        put(new,p[0]+ox,p[1]+oy,p[2]);side[new]=1

remaining=[d for d in parts if d not in placements]
input_anchors={
 'J1401':[8.5,76.5,0], 'F1401':[27,73.6,0],
 'C1404':[26,83.1,0], 'C1405':[39,83.1,0],
 'C1402':[18,79.7,90], 'C1403':[18,84.9,90],
 'D1401':[40.1,73.52,0],
 'J701':[60.2,71,0],
}
fan_anchors={
 'U701':[49.9,74,0], 'L701':[59,83.5,0],
 'C701':[55,75.1,0], 'C702':[60.2,75.1,0],
 'C703':[49.9,82.1,0],'C704':[49.9,86.5,0], 'C705':[49.9,79.3,0]
}
input_anchors={d:[p[0],p[1]+10,p[2]] for d,p in input_anchors.items()};fan_anchors={d:[p[0],p[1]+10,p[2]] for d,p in fan_anchors.items()}
placements.update(input_anchors);placements.update(fan_anchors)
for d,x in zip(['J101','J201','J301','J401','J501','J601'],[7.5,22.5,37.5,52.5,69,89]):put(d,x,5,0);side[d]=1
for d in input_anchors|fan_anchors:side[d]=1
# Through-hole copper and thermal-via landing windows must stay clear on back.
def bottom_keepouts(front):
 out=[]
 for d,p in front.items():
  x,y,angle=p;a=math.radians(angle);co=math.cos(a);si=math.sin(a)
  for r in docs[parts[d]['footprint']['uuid']]['records']:
   if r['header']['type']!='PAD':continue
   t=r['data'];hole=t.get('hole') or {}
   if hole.get('width',0)<=0:continue
   u=t['centerX']*.0254;v=t['centerY']*.0254;cx=x+u*co-v*si;cy=y+u*si+v*co
   w=t['defaultPad'].get('width',0)*.0254;h=t['defaultPad'].get('height',0)*.0254
   q=math.radians(angle+t.get('padAngle',0));dx=(abs(w*math.cos(q))+abs(h*math.sin(q)))/2;dy=(abs(w*math.sin(q))+abs(h*math.cos(q)))/2
   out.append([cx-dx-.1,cy-dy-.1,cx+dx+.1,cy+dy+.1])
  if d.startswith(('U','Q')):
   for r in docs[parts[d]['footprint']['uuid']]['records']:
    if r['header']['type']!='PAD':continue
    t=r['data'];w=t['defaultPad'].get('width',0)*.0254;h=t['defaultPad'].get('height',0)*.0254
    if w<2 or h<2:continue
    u=t['centerX']*.0254;v=t['centerY']*.0254;cx=x+u*co-v*si;cy=y+u*si+v*co
    q=math.radians(angle+t.get('padAngle',0));dx=(abs(w*math.cos(q))+abs(h*math.sin(q)))/2;dy=(abs(w*math.sin(q))+abs(h*math.cos(q)))/2
    out.append([cx-dx-.25,cy-dy-.25,cx+dx+.25,cy+dy+.25])
 return out
keepouts=bottom_keepouts(placements)
def back_preferences(back,front):
 out={}
 for d in back:
  nets={n for n,x,y in pins(d,0,0,0)};found=[]
  for f,p in front.items():
   if f.startswith('U'):
    found.extend((x,y) for n,x,y in pins(f,*p) if n in nets)
  if not found:
   for f,p in front.items():
    found.extend((x,y) for n,x,y in pins(f,*p) if n in nets)
  if found:out[d]=(sum(t[0] for t in found)/len(found),sum(t[1] for t in found)/len(found))
 return out
for index,(ox,oy) in enumerate([(.5,10.5),(32.8,10.5),(.5,45.5),(32.8,45.5)],1):
 back=[d.rstrip('0123456789')+str(index*100+int(''.join(filter(str.isdigit,d)))%100) for d in c_back]
 front={d:p for d,p in placements.items() if 100*index<=int(''.join(filter(str.isdigit,d)))<100*(index+1)}
 b=pack(back,[ox+.25,oy+11,ox+31.75,oy+34.25],{},preferred=back_preferences(back,front),extra_boxes=keepouts,target_poses=front,step=.2)
 for d,p in b.items():put(d,*p);side[d]=2
for index,(ox,oy) in enumerate([(65.1,10.5),(65.1,54.5)],5):
 back=[d.rstrip('0123456789')+str(index*100+int(''.join(filter(str.isdigit,d)))%100) for d in a_back]
 front={d:p for d,p in placements.items() if 100*index<=int(''.join(filter(str.isdigit,d)))<100*(index+1) and side[d]==1}
 b=pack(back,[ox+.25,oy+19,ox+31.75,oy+43.35],{},preferred=back_preferences(back,front),extra_boxes=keepouts,target_poses=front,step=.2)
 for d,p in b.items():put(d,*p);side[d]=2
other_back=[d for d in parts if d not in placements]
b=pack(other_back,[18,78,65,98.8],{},preferred=back_preferences(other_back,{d:p for d,p in placements.items() if side[d]==1}),extra_boxes=keepouts,target_poses={d:p for d,p in placements.items() if side[d]==1},obstacles={d:p for d,p in placements.items() if side[d]==2},step=.2)
for d,p in b.items():put(d,*p);side[d]=2
# Final same-side envelope check before producing mutation scripts.
for i,(d,p) in enumerate(placements.items()):
 for e,q in list(placements.items())[i+1:]:
  if side[d]!=side[e]:continue
  z=box(d,*p);k=box(e,*q)
  if z[0]<k[2]+.25 and z[2]>k[0]-.25 and z[1]<k[3]+.25 and z[3]>k[1]-.25:raise ValueError(('Full-board clash',d,e,z,k))
rows=[{'des':d,'x_mm':p[0],'y_mm':p[1],'rotation':p[2],'layer':side[d]} for d,p in placements.items()]
out={'parts':len(rows),'provisional_outline_mm':[98,100],'stage':'two_sided_compact_initial_placement_unrouted','top_parts':sum(r['layer']==1 for r in rows),'bottom_parts':sum(r['layer']==2 for r in rows),'plan':rows,'thermal_windows_mm':keepouts,'limitations':['Routing, thermal and hand tool access checks remain','Small 0805/1210 signal passives on back; QFN and high current power parts on front','Provisional 98x100 rectangular size; not a production freeze','Silkscreen deferred until placement complete']}
(root/'compact_edge_ports_plan.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 104 104" width="1040" height="1040"><rect width="100" height="100" fill="white" stroke="black"/>']
for d,p in placements.items():
 b=box(d,*p);color='purple' if side[d]==2 else 'red' if d.startswith(('Q','U')) else 'blue' if d.startswith('L') else 'orange' if d.startswith('J') else 'green' if d.startswith('F') else 'gray'
 svg.append(f'<rect x="{b[0]}" y="{100-b[3]}" width="{b[2]-b[0]}" height="{b[3]-b[1]}" fill="none" stroke="{color}" stroke-width=".08"/><text x="{p[0]}" y="{100-p[1]}" text-anchor="middle" font-size=".9">{d}</text>')
svg.append('</svg>');(root/'compact_edge_ports_plan.svg').write_text(''.join(svg),encoding='utf-8')
from PIL import Image,ImageDraw,ImageFont
im=Image.new('RGB',(1240,1240),'white');dr=ImageDraw.Draw(im);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',11)
for d,p in placements.items():
 b=box(d,*p);color='purple' if side[d]==2 else 'red' if d.startswith(('Q','U')) else 'blue' if d.startswith('L') else 'orange' if d.startswith('J') else 'green' if d.startswith('F') else 'gray'
 dr.rectangle([20+b[0]*12,20+(100-b[3])*12,20+b[2]*12,20+(100-b[1])*12],outline=color,width=1);dr.text((20+p[0]*12,20+(100-p[1])*12),d,font=font,fill=color,anchor='mm')
dr.rectangle((20,20,1196,1220),outline='black',width=2);im.save(root/'compact_edge_ports_plan.png')
print('Planned',len(rows),'parts, top',out['top_parts'],'bottom',out['bottom_parts'],'98x100 provisional. Not routed.')









