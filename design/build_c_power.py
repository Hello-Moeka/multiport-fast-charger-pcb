"""Generate the guarded C1 draft from matched public-library devices.

Reference: SW3566 Schematic Guide v1.1.1, pages 1-3. The unused second
power path is retained without a connector, rather than inventing analogue
pin terminations. Its removal remains a later bench-verified optimisation.
"""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
devices = {}
for name in ['candidate_search.json', 'c_power_search.json', 'c_remaining_search.json']:
    for q in json.loads((root/name).read_text(encoding='utf-8'))['result']:
        for d in q['matches']:
            devices.setdefault(d.get('supplierId'), d)
exact = json.loads((root/'c_exact_search.json').read_text(encoding='utf-8'))['result']
for q in exact['searches']:
    for d in q['matches']:
        devices.setdefault(d.get('supplierId'), d)
for d in exact['exact']:
    devices[d['supplierId']] = d
protection = json.loads((root/'protection_component_manifest.json').read_text(encoding='utf-8'))
devices['C124375'] = next(x['device'] for x in protection if x['device'].get('supplierId')=='C124375')

entries = [
 ('U101','C5444674',450,580,0,'SW3566H 默认固件'),
 ('Q101','C86513',850,260,0,'CSD18540Q5B / 高侧'),
 ('Q102','C86513',850,490,0,'CSD18540Q5B / 低侧'),
 ('L101','C6358489',1190,390,0,'10uH / 180kHz 待样片确认'),
 ('Q103','C86513',1700,460,0,'CSD18540Q5B / C1输出开关'),
 ('Q104','C86513',1700,800,0,'CSD18540Q5B / 未引出第二口'),
 ('R101','C323766',1460,280,0,'3mΩ 1% / Kelvin采样'),
 ('R102','C323766',1460,750,0,'3mΩ 1% / 内部第二支路'),
 ('R103','C114566',640,1060,90,'20kΩ 1%'),
 ('R104','C114563',1810,210,0,'510Ω 1%'),
 ('R105','C114563',1810,1050,0,'510Ω 1%'),
 ('C101','C46550451',80,180,90,'220uF 50V 固态 / 输入'),
 ('C102','C46550451',200,180,90,'220uF 50V 固态 / 输入'),
 ('C103','C77102',320,180,90,'10uF 50V X7R / 1210'),
 ('C104','C77102',440,180,90,'10uF 50V X7R / 1210'),
 ('C105','C49678',560,180,90,'100nF 50V / VIN就近'),
 ('C106','C46550451',1060,630,90,'220uF 50V 固态 / 输出'),
 ('C107','C77102',1180,630,90,'10uF 50V X7R / 1210'),
 ('C108','C77102',1300,630,90,'10uF 50V X7R / 1210'),
 ('C109','C49678',1420,630,90,'100nF 50V / 输出'),
 ('C110','C28323',100,850,90,'1uF 50V / VDD3V3'),
 ('C111','C17024',220,850,90,'10uF 10V / VDD5V'),
 ('C112','C49678',820,80,0,'100nF 50V / Bootstrap'),
 ('C113','C17024',1460,140,0,'10uF 10V / CSP1-CSN1'),
 ('C114','C17024',1460,550,0,'10uF 10V / CSP2-CSN2'),
 ('C115','C107146',640,890,90,'2.2nF 50V / 补偿'),
 ('C116','C62768',790,940,90,'100pF 50V NP0 / 补偿'),
 ('C117','C107116',2010,100,90,'330pF 50V NP0 / CC1'),
 ('C118','C107116',2130,100,90,'330pF 50V NP0 / CC2'),
 ('C119','C107116',100,1130,90,'330pF 50V / 未用CC12'),
 ('C120','C107116',220,1130,90,'330pF 50V / 未用CC22'),
 ('C121','C28323',2060,700,90,'1uF 50V / C1 VBUS'),
 ('C122','C28323',1940,940,90,'1uF 50V / 内部第二支路'),
 ('J101','C5291559',2180,410,0,'USB4145-03-0230-C / 48V 5A 立式'),
 ('J102','C124375',440,1060,0,'外接104AT-2 NTC / 不短接'),
]
manifest=[]
for des,cid,x,y,rot,value in entries:
    d=devices[cid]
    footprint=d.get('footprintName','')
    if any(s in footprint for s in ['0201','0402','0603']):
        raise ValueError(f'Forbidden small package {des}: {footprint}')
    manifest.append(dict(designator=des,device=d,x=x,y=y,rotation=rot,value=value))
(root/'c1_component_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
code="""const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
if(pages.some(p=>p.name==='01_C1_140W_功率级草稿'))throw Error('C1 already exists; inspect before rerun');
const page=await eda.dmt_Schematic.createSchematicPage('af6e4dffceb39746');
if(!page)throw Error('No new page');
await eda.dmt_Schematic.modifySchematicPageName(page,'01_C1_140W_功率级草稿');
const tab=await eda.dmt_EditorControl.openDocument(page);
await eda.dmt_EditorControl.activateDocument(tab);
await eda.dmt_Schematic.modifySchematicPageTitleBlock(false);
const manifest=MANIFEST;
const placed=[];
for(const item of manifest){
 const c=await eda.sch_PrimitiveComponent.create(item.device,item.x,item.y,undefined,item.rotation,false,true,true);
 if(!c)throw Error('Placement failed '+item.designator);
 c.setState_Designator(item.designator);c.setState_Name(item.value);await c.done();
 const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 placed.push({designator:item.designator,id:c.getState_PrimitiveId(),pins:pins.map(p=>({number:p.getState_PinNumber(),name:p.getState_PinName(),x:p.getState_X(),y:p.getState_Y(),rotation:p.getState_Rotation()}))});
}
await eda.sch_PrimitiveText.create(20,-80,'C1：独立140W，32V支路输入；按SW3566设计指南v1.1.1绘制，尚未验证默认固件/稳定性/ESD。',0,'#AA2222',undefined,16,true,false,false,1);
await eda.sch_PrimitiveText.create(20,1320,'仅引出芯片1口；保留内部第二功率检测支路，不装第二插座。CC12/CC22只有滤波电容，无受电端。',0,undefined,undefined,13,false,false,false,1);
await eda.sch_PrimitiveText.create(20,1380,'J102接厂家参考104AT-2外置NTC，贴近本路功率级测温；不能用短接帽替代。门限取决于实购固件。',0,undefined,undefined,13,false,false,false,1);
await eda.sch_PrimitiveText.create(20,1440,'10uH对应180kHz；输入2x220uF+2x10uF，输出220uF+2x10uF。需实测偏置、环路、纹波与热。',0,undefined,undefined,13,false,false,false,1);
const saved=await eda.sch_Document.save();
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page,tab,saved,placed};
""".replace('MANIFEST',json.dumps(manifest,ensure_ascii=False))
(root/'create_c1_page.js').write_text(code,encoding='utf-8')
print(f'Prepared {len(manifest)} C1 devices')
