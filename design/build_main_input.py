import json
from pathlib import Path

root=Path(__file__).resolve().parent
devices={}
for name in ['main_input_search.json','main_protection_exact_search.json','input_capacity_search.json','low_cost_priority_search.json','main_fet_value_search.json','main_final_search.json']:
    for q in json.loads((root/name).read_text(encoding='utf-8'))['result']:
        for d in q['matches']:
            devices[d.get('supplierId')]=d

items=[
    ('J1401','C428722',140,220,0,'XT60PW-F / 卧式输入'),
    ('F1401','C720195',370,180,0,'40A / 0456040.DR'),
    ('Q1401','C110667',650,230,0,'HY4008P / 80V'),
    ('Q1402','C110667',650,430,0,'HY4008P / 80V'),
    ('U1401','C2941042',620,760,0,'LM74700-Q1'),
    ('C1401','C28323',950,750,0,'1u / 50V / VCAP'),
    ('C1402','C6112656',180,460,90,'2.2u / 100V'),
    ('D1401','C356786',1060,230,90,'SMCJ33A / 单向'),
    ('C1403','C6112656',1060,460,90,'2.2u / 100V'),
    ('C1404','C407954',1240,460,90,'470u / 63V'),
    ('C1405','C407954',1420,460,90,'470u / 63V'),
    ('R1401','C84376',1240,740,90,'10k / 0805'),
    ('R1402','C84376',1240,890,90,'10k / 0805'),
]
manifest=[dict(designator=des,device=devices[sku],x=x,y=y,rotation=rot,value=value) for des,sku,x,y,rot,value in items]
(root/'main_input_component_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
code='''const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
if(pages.some(p=>p.name==='主输入与反接保护'))throw Error('Main input sheet already exists; inspect before rerunning');
const globalParts=await eda.sch_PrimitiveComponent.getAll('part',true);
if(globalParts.some(c=>c.getState_Designator()==='U1401'))throw Error('Main input parts already exist');
const page=await eda.dmt_Schematic.createSchematicPage('af6e4dffceb39746');
if(!page)throw Error('Failed to create main input sheet');
await eda.dmt_Schematic.modifySchematicPageName(page,'主输入与反接保护');
await new Promise(r=>setTimeout(r,1800));
const tab=await eda.dmt_EditorControl.openDocument(page);
await eda.dmt_EditorControl.activateDocument(tab);
await eda.dmt_Schematic.modifySchematicPageTitleBlock(false);
const manifest=MANIFEST;
const placed=[];
for(const item of manifest){
 const c=await eda.sch_PrimitiveComponent.create(item.device,item.x,item.y,undefined,item.rotation,false,true,true);
 if(!c)throw Error('Failed to place '+item.designator);
 c.setState_Designator(item.designator);c.setState_Name(item.value);await c.done();
 const pp=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 placed.push({designator:item.designator,id:c.getState_PrimitiveId(),pins:pp.map(p=>({number:p.getState_PinNumber(),name:p.getState_PinName(),x:p.getState_X(),y:p.getState_Y(),rotation:p.getState_Rotation()}))});
}
const frames=await eda.sch_PrimitiveComponent.getAll('sheet');
if(frames.length>1)throw Error('Unexpected sheet frames');
if(frames.length===1)await eda.sch_PrimitiveComponent.delete(frames[0].getState_PrimitiveId());
await eda.sch_PrimitiveText.create(60,40,'主输入：32V 标称，板端稳态范围31–33V；四C各140W / 两A默认公版，独立支路。',0,'#AA2222',undefined,16,true,false,false,1);
await eda.sch_Document.save();
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page,tab,placed};
'''.replace('MANIFEST',json.dumps(manifest,ensure_ascii=False))
(root/'create_main_input_page.js').write_text(code,encoding='utf-8')
print('Main input manifest:',len(manifest),'parts')
