import json
from pathlib import Path

root=Path(__file__).resolve().parent
searches=[]
for name in ['candidate_search.json','aux_exact_search.json','aux_remaining_search.json','aux_final_search.json']:
    searches.extend(json.loads((root/name).read_text(encoding='utf-8'))['result'])
devices={d['supplierId']:d for query in searches for d in query['matches']}

# 12 V / 0.5 A target. Only this auxiliary circuit is ready to draft;
# the six fast-charge channels still require the exact silicon/firmware documents.
components=[
    ('U701','C477928',500,400,0,None),
    ('L701','C22398298',750,260,0,None),
    ('C701','C6112656',140,320,90,None),
    ('C702','C6112656',260,320,90,None),
    ('C703','C2168048',1100,380,90,None),
    ('C704','C2168048',1220,380,90,None),
    ('C705','C107146',640,220,90,None),
    ('C706','C107149',850,480,0,None),
    ('C707','C113831',760,580,90,None),
    ('R701',None,350,560,90,'RC0805FR-0760K4L'),
    ('R702','C276305',1000,500,90,None),
    ('R703','C114540',1000,650,90,None),
    ('R704',None,700,480,0,'RC0805FR-07220KL'),
    ('J701','C492403',1150,160,0,None),
]
configs=[]
for des, lcsc, x, y, rot, query in components:
    if lcsc is None:
        candidates=next(q['matches'] for q in searches if q['query']==query)
        if len(candidates)!=1: raise RuntimeError(f'Ambiguous query: {query}')
        d=candidates[0]
    else: d=devices[lcsc]
    configs.append({'designator':des,'device':d,'x':x,'y':y,'rotation':rot})
(root/'aux_component_manifest.json').write_text(json.dumps(configs,ensure_ascii=False,indent=2),encoding='utf-8')
code='''const project = await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
if (pages.some(p => p.name === '07_12V风扇辅助电源_草稿')) throw new Error('Auxiliary page already exists; inspect it before rerunning');
const page = await eda.dmt_Schematic.createSchematicPage('af6e4dffceb39746');
if (!page) throw new Error('Failed to create auxiliary sheet');
await eda.dmt_Schematic.modifySchematicPageName(page,'07_12V风扇辅助电源_草稿');
const tab=await eda.dmt_EditorControl.openDocument(page);
await eda.dmt_Schematic.modifySchematicPageTitleBlock(false);
const manifest = MANIFEST;
const placed=[];
for (const item of manifest) {
  const primitive=await eda.sch_PrimitiveComponent.create(item.device,item.x,item.y,undefined,item.rotation,false,true,true);
  if (!primitive) throw new Error('Failed to place '+item.designator);
  primitive.setState_Designator(item.designator);
  await primitive.done();
  const id=primitive.getState_PrimitiveId();
  placed.push({designator:item.designator,id,pins:await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(id)});
}
await eda.sch_PrimitiveText.create(60,40,'12V风扇辅助电源：32V母线输入，12V/0.5A目标；工程草稿，未通过实物验证',0,'#AA2222',undefined,16,true,false,false,1);
await eda.sch_Document.save();
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page,tab,placed};
'''.replace('MANIFEST',json.dumps(configs,ensure_ascii=False))
(root/'create_aux_page.js').write_text(code,encoding='utf-8')
print('Prepared',len(configs),'matched auxiliary components')
