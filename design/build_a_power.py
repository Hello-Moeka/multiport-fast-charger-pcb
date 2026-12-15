"""SW3516H A-only drafts, from manufacturer's DS029 v1.7 page 11."""
import json
from pathlib import Path

root=Path(__file__).resolve().parent
devices={}
for filename in ['candidate_search.json','c_power_search.json','c_remaining_search.json','a_power_search.json']:
    for q in json.loads((root/filename).read_text(encoding='utf-8'))['result']:
        for d in q['matches']: devices.setdefault(d.get('supplierId'),d)
for filename in ['c_exact_search.json','a_exact_search.json']:
    result=json.loads((root/filename).read_text(encoding='utf-8'))['result']
    for q in result['searches']:
        for d in q['matches']: devices[d['supplierId']]=d
    for d in result['exact']: devices[d['supplierId']]=d

base=[
 ('U501','C406808',450,580,0,'SW3516H 公版默认固件'),
 ('Q501','C86513',850,260,0,'CSD18540Q5B / 高侧'),
 ('Q502','C86513',850,490,0,'CSD18540Q5B / 低侧'),
 ('L501','C3911658',1190,390,0,'22uH / 125kHz 参考'),
 ('Q503','C86513',1700,820,0,'CSD18540Q5B / 未引出C口'),
 ('Q504','C86513',1780,280,0,'CSD18540Q5B / A口输出开关'),
 ('C522','C77102',1640,440,90,'10uF 50V / A口CSNA旁路'),
 ('R501','C323768',1460,280,0,'5mΩ 1% / A口Kelvin采样'),
 ('R502','C323768',1460,750,0,'5mΩ 1% / 未引出C口'),
 ('R503','C114566',640,1060,90,'20kΩ 1%'),
 ('R504','C114572',330,1130,0,'2kΩ 1% / NTC串联'),
 ('RT501','C5346323',100,1130,0,'103AT-2 / 10kΩ B3435'),
 ('C501','C46550451',80,180,90,'220uF 50V 固态 / 输入'),
 ('C502','C46550451',200,180,90,'220uF 50V 固态 / 输入'),
 ('C503','C77102',320,180,90,'10uF 50V X7R / 1210'),
 ('C504','C77102',440,180,90,'10uF 50V X7R / 1210'),
 ('C505','C49678',560,180,90,'100nF 50V / VIN就近'),
 ('C506','C46550451',1060,630,90,'220uF 50V 固态 / 输出'),
 ('C507','C77102',1180,630,90,'10uF 50V X7R / 1210'),
 ('C508','C77102',1300,630,90,'10uF 50V X7R / 1210'),
 ('C509','C49678',1420,630,90,'100nF 50V / 输出'),
 ('C510','C28323',100,850,90,'1uF 50V / VDD'),
 ('C511','C28323',220,850,90,'1uF 50V / VDRV'),
 ('C512','C49678',820,80,0,'100nF 50V / Bootstrap'),
 ('C513','C49678',1460,140,0,'100nF 50V / CSPA-CSNA'),
 ('C514','C49678',1460,550,0,'100nF 50V / CSPC-CSNC'),
 ('C515','C107146',640,890,90,'2.2nF 50V / 补偿'),
 ('C516','C62768',790,940,90,'100pF 50V NP0 / 补偿'),
 ('C517','C107116',100,1300,90,'330pF 50V / 未用CC1'),
 ('C518','C107116',220,1300,90,'330pF 50V / 未用CC2'),
 ('C519','C77102',2010,500,90,'10uF 50V / A口VBUS'),
 ('C520','C77102',1940,700,90,'10uF 50V / 内部C口采样'),
 ('C521','C77102',1940,940,90,'10uF 50V / 内部C口VBUS'),
 ('J501','C22394177',2240,280,0,'USB-125-W-CU-5A / 30V 5A 立式'),
]
for channel in (1,2):
    shift=(channel-1)*100
    manifest=[]
    for des,cid,x,y,rot,value in base:
        prefix='RT' if des.startswith('RT') else des[0]
        des=prefix+str(int(des[len(prefix):])+shift)
        d=devices[cid]
        assert not any(t in d.get('footprintName','') for t in ['0201','0402','0603'])
        manifest.append(dict(designator=des,device=d,x=x,y=y,rotation=rot,value=value))
    (root/f'a{channel}_component_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    template=(root/'create_c1_page.js').read_text(encoding='utf-8')
    begin=template.index('const manifest=')
    end=template.index(';\nconst placed=[];',begin)
    template=template[:begin]+'const manifest='+json.dumps(manifest,ensure_ascii=False)+template[end:]
    template=template.replace('01_C1_140W_功率级草稿',f'0{channel+4}_A{channel}_公版功率级草稿')
    begin=template.index('await eda.sch_PrimitiveText.create(20,-80,')
    end=template.index('const saved=',begin)
    notes=[(-80,f'A{channel}：独立SW3516H公版A口；32V支路输入，按DS029 v1.7参考。默认协议档位与热性能待实测。'),
           (1470,'A口按DS029 v1.7第11页：VOUT→5mΩ→CSNA→外接NMOS→VBUSA；GATEA驱动A口输出开关。'),
           (1530,'NTC采用103AT-2 10kΩ，串联2kΩ。C口SW3566H的104AT不可混用；感温头贴近功率级。'),
           (1590,'22uH对应125kHz；输出陶瓷以2x10uF代参考22uF，需实测直流偏置与环路。USB-A不支持PD/PPS。')]
    text=''
    for y,note in notes:
        text+=f"await eda.sch_PrimitiveText.create(20,{y},{json.dumps(note,ensure_ascii=False)},0,undefined,undefined,14,false,false,false,1);\n"
    template=template[:begin]+text+template[end:]
    (root/f'create_a{channel}_page.js').write_text(template,encoding='utf-8')
    print(f'A{channel}: {len(manifest)} devices prepared')
