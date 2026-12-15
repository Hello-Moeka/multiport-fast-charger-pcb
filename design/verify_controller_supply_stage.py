import json,sys
from pathlib import Path
from shapely import union_all
from shapely.geometry import Point
from copper_geometry import load
p=Path('design');stage=sys.argv[1];c_complete=[int(x) for x in sys.argv[2:]];read=lambda n:json.loads((p/n).read_text(encoding='utf-8'));o,state=load('copper_'+stage+'.json','pcb_'+stage+'.json','pads_'+stage+'.json');reports=[]
src=(p/'verify_a_input_caps_relocated.py').read_text(encoding='utf-8');exec(src[src.index('def check('):src.index("check('MAIN_IN_RAW'")])
check('MAIN_IN_RAW',['J1401.3','F1401.1']);check('BUS_32V_FUSED',['F1401.2','C1402.1','C1403.1','C1404.1','C1405.1','D1401.2','R1401.1']+[d+'.1' for d in ['F801','F901','F1001','F1101','F1201','F1301']])
sw_audits=[]
for b,fd in [(100,'F801'),(200,'F901'),(300,'F1001'),(400,'F1101'),(500,'F1201'),(600,'F1301')]:
 port=f'C{b//100}' if b<500 else f'A{b//100-4}';supply=[fd+'.2',f'Q{b+1}.8']+[f'C{b+k}.1' for k in ([1,2,3,4] if b<500 else [1,3,4])]
 if b>=500 or b//100 in c_complete:supply+=[f'U{b+1}.{19 if b>=500 else 22}',f'C{b+5}.1']
 elif b==200:supply+=[f'C{b+5}.1']
 check(port+'_VIN',supply)
 names=[f'Q{b+3 if b<500 else b+4}.{n}' for n in ['1','2','3']]
 names+=([f'J{b+1}.{n}' for n in ['A4','A9','B4','B9']]+[f'C{b+21}.1',f'R{b+4}.1']) if b<500 else [f'J{b+1}.1',f'C{b+19}.1',f'U{b+1}.11']
 check(port+'_VBUS',names)
 if b<500:check(port+'_GATE',[f'U{b+1}.23',f'Q{b+3}.4'])
 if b>=500:check(port+'_VDRV',[f'U{b+1}.14',f'C{b+11}.1'])
 check(port+'_HG',[f'U{b+1}.{21 if b<500 else 17}',f'Q{b+1}.4'])
 check(port+'_BST',[f'U{b+1}.{19 if b<500 else 15}',f'C{b+12}.1'])
 check(port+'_SW',[f'U{b+1}.{20 if b<500 else 18}',f'Q{b+1}.1',f'Q{b+2}.8',f'L{b+1}.1',f'C{b+12}.2'])
 audit=(p/'audit_c1_joint_vin_offline.py').read_text(encoding='utf-8');audit=audit[audit.index('sw=[q for q in o'):audit.index('new=[q for q in o')].replace('C1_SW',port+'_SW').replace("'Q101'",repr(f'Q{b+1}'));exec(audit);sw_audits.append({'net':port+'_SW','all_layer_regions_connected':True})
local_ground=[]
for b in [3,4]:
 if b not in c_complete:continue
 plan=read(f'c{b}_complete_vin_joint_plan.json');xy=plan['extra_vias'][0]['xy'];v=min([q for q in o if q['des']=='via' and q['net']=='GND'],key=lambda q:Point(xy).distance(q['shape'].centroid));center=[v['shape'].centroid.x,v['shape'].centroid.y];assert Point(xy).distance(Point(center))<.005
 gp=next(q for q in o if q['des']==f'C{b}05' and q.get('number')=='2');g=union_all([q['shape'].buffer(.00001) for q in o if q['net']=='GND' and 2 in q['layers']]);regions=[g] if g.geom_type=='Polygon' else list(g.geoms);assert any(r.covers(Point(gp['center'])) and r.covers(Point(center)) for r in regions);local_ground.append({'cap':gp['des'],'native_via':v['id'],'back_copper_connected':True})
d=read('drc_'+stage+'.json')['result'];assert [g['name'] for g in d['errors']]==['Connection Error'];n=sum(len(x['list']) for g in d['errors'] for x in g['list']);counts={k:len(state[k]) for k in state};result={'counts':counts,'verified':reports,'SW_all_layer_regions':sw_audits,'bypass_local_ground_returns':local_ground,'connection_error_entries':n,'controller_C_VIN_connected':c_complete,'overall_complete':False};(p/(stage+'_verified.json')).write_text(json.dumps(result,indent=2),encoding='utf-8');print('Native stage',stage,counts,'nets',len(reports),'all six SW regions connected; DRC connection entries',n)
