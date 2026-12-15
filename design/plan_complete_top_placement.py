"""Electrical anchors plus conservative envelope placement, not a route/DRC signoff."""
import json, math
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parent
read=lambda n:json.loads((root/n).read_text(encoding='utf-8'))
pcb=read('pcb_after_c1_silkscreen.json')['result']['components']
parts={c['des']:c for c in pcb}
geometry=read('pcb_geometry_audit.json')['footprint_envelopes']
docs=read('fused_export_documents.json')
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

def pack(group,bounds,anchors,preferred=None,step=.25,gap=.35,obstacles=None):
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
        for d,p in local.items():
            for n,x,y in pins(d,*p): targets.setdefault(n,[]).append((x,y,1 if d.startswith('U') else .25))
        for angle in [0,90,180,270]:
            b=box(des,0,0,angle)
            valid=(X+b[0]>=bounds[0])&(Y+b[1]>=bounds[1])&(X+b[2]<=bounds[2])&(Y+b[3]<=bounds[3])
            for d,p in {**(obstacles or {}),**local}.items():
                k=box(d,*p)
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

c1=[d for d in parts if (d.endswith('101') or d.startswith(('C1','R1','Q1','U1','L1','J1'))) and 100<=int(''.join(filter(str.isdigit,d)))<200]+['F801']
c_anchors={
 'C101':[5.5,5.5,0],'C102':[16,5.5,0],'C106':[26.5,5.5,0],
 'F801':[6,12.35,0],
 'Q101':[7.5,18,0],'Q102':[13.5,18,180],
 'C103':[8,23.4,0],'C104':[13.9,23.4,0],
 'U101':[11.5,29.1,180],'C105':[5.7,26.8,90],'C112':[11.5,25.725,0],
 'L101':[22.2,18.7,0], 'C107':[29.3,26,0],'C108':[29.3,30.1,90],
 'R101':[20.5,27.3,0],'R102':[23,31.2,0],
 'Q103':[20,36.6,90],'Q104':[28,36.6,90],'J101':[7.5,37.4,0]
}
c=pack(c1,[0,0,33,40],c_anchors)
for index,(ox,oy) in enumerate([(0.5,.5),(33.5,.5),(.5,40.8),(33.5,40.8)],1):
    for d,p in c.items():
        new='F'+str((index+7)*100+1) if d=='F801' else d[0]+str(index*100+int(d[2:]))
        put(new,p[0]+ox,p[1]+oy,p[2])

# A channels use a wider inductor. Control and switch pair share the same face.
a1=[d for d in parts if 500<=int(''.join(filter(str.isdigit,d)))<600]+['F1201']
a_anchors={
 'C501':[5.5,5.5,0],'C502':[16,5.5,0],'C506':[26.5,5.5,0],
 'F1201':[6,12.35,0],
 'Q501':[7.5,18,0],'Q502':[13.5,18,180],
 'C503':[7.5,23.4,0],'C504':[13.5,23.4,0],
 'U501':[11.5,29.1,180],'C505':[5.7,26.8,90],
 'L501':[24.7,22,180],
 'C507':[21.9,32,0],'C508':[27.6,32,0],
 'R501':[22.1,36,0],'R502':[22.1,40.1,0],
 'Q503':[28.7,44.6,0],'J501':[9.5,44,0]
}
a=pack(a1,[0,0,33,49],a_anchors)
for index,(ox,oy) in enumerate([(66.5,.5),(66.5,49.8)],5):
    for d,p in a.items():
        new='F'+str((index+7)*100+1) if d=='F1201' else d.rstrip('0123456789')+str(index*100+int(''.join(filter(str.isdigit,d)))%100)
        put(new,p[0]+ox,p[1]+oy,p[2])

remaining=[d for d in parts if d not in placements]
input_anchors={
 'J1401':[8.5,86.1,0], 'F1401':[27,83.6,0],
 'C1404':[26,93.1,0], 'C1405':[39,93.1,0],
 'C1402':[18,89.7,90], 'C1403':[18,94.9,90],
 'D1401':[40.1,83.52,0],
 'J701':[82,12.85,0],
}
fan_anchors={
 'U701':[49.9,84,0], 'L701':[59,93.5,0],
 'C701':[55,85.1,0], 'C702':[60.2,85.1,0],
 'C703':[49.9,92.1,0],'C704':[49.9,96.5,0], 'C705':[49.9,89.3,0]
 ,'R703':[54.35,81.1,0],'R702':[58,81.1,0],'C707':[54.5,82.8,0]
}
fan=[d for d in parts if 700<=int(''.join(filter(str.isdigit,d)))<800 and d!='J701']
fan_layout=pack(fan,[45.5,80.1,66,99.5],fan_anchors,step=.1,gap=.3,obstacles={**placements,**input_anchors})
# Broad search across whole board for input strip passives, respecting six cells.
all_anchors={**placements,**input_anchors,**fan_layout}
full=pack(list(parts),[.5,.5,99.5,99.5],all_anchors,preferred={'R1401':(18,82),'R1402':(18,82)},step=.25)
placements=full
rows=[{'des':d,'x_mm':p[0],'y_mm':p[1],'rotation':p[2],'layer':1} for d,p in placements.items()]
out={'parts':len(rows),'outline_limit_mm':[100,100],'stage':'top_side_initial_placement_unrouted','plan':rows,'limitations':['Conservative footprint envelopes only; routing, thermal and tool access checks remain','Silkscreen deferred until placement complete','Final rectangular size not frozen']}
(root/'complete_top_placement_plan.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 104 104" width="1040" height="1040"><rect width="100" height="100" fill="white" stroke="black"/>']
for d,p in placements.items():
 b=box(d,*p);color='red' if d.startswith(('Q','U')) else 'blue' if d.startswith('L') else 'orange' if d.startswith('J') else 'green' if d.startswith('F') else 'gray'
 svg.append(f'<rect x="{b[0]}" y="{100-b[3]}" width="{b[2]-b[0]}" height="{b[3]-b[1]}" fill="none" stroke="{color}" stroke-width=".08"/><text x="{p[0]}" y="{100-p[1]}" text-anchor="middle" font-size=".9">{d}</text>')
svg.append('</svg>');(root/'complete_top_placement_plan.svg').write_text(''.join(svg),encoding='utf-8')
from PIL import Image,ImageDraw,ImageFont
im=Image.new('RGB',(1240,1240),'white');dr=ImageDraw.Draw(im);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',11)
for d,p in placements.items():
 b=box(d,*p);color='red' if d.startswith(('Q','U')) else 'blue' if d.startswith('L') else 'orange' if d.startswith('J') else 'green' if d.startswith('F') else 'gray'
 dr.rectangle([20+b[0]*12,20+(100-b[3])*12,20+b[2]*12,20+(100-b[1])*12],outline=color,width=1);dr.text((20+p[0]*12,20+(100-p[1])*12),d,font=font,fill=color,anchor='mm')
dr.rectangle((20,20,1220,1220),outline='black',width=2);im.save(root/'complete_top_placement_plan.png')
print('Planned',len(rows),'parts on top, conservative envelopes. Not routed.')








