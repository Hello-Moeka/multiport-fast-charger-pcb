"""Prepare a guarded native update; do not create a duplicate schematic page."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
manifest = json.loads((root/'protection_component_manifest.json').read_text(encoding='utf8'))
placed = json.loads((root/'protection_placement_response.json').read_text(encoding='utf8'))['result']['placed']
by_des = {p['designator']:p for p in placed}
items = [dict(item=m, original=by_des[m['designator']]) for m in manifest
         if m['designator'] in ['R1007','R1107','R1207','R1307']]
code = """const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw new Error('Not working project');
const tab=await eda.dmt_EditorControl.openDocument('6989069574a28474');
await eda.dmt_EditorControl.activateDocument(tab);
const beforeSource=await eda.sys_FileManager.getDocumentSource();
const replacements=ITEMS;
const updates=[];
for(const entry of replacements){
 const m=entry.item;
 const old=await eda.sch_PrimitiveComponent.get(entry.original.id);
 if(!old||old.getState_Designator()!==m.designator)throw new Error('Original changed '+m.designator);
 const oldPins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(entry.original.id);
 const excluded=new Set(['Symbol','Footprint','3D Model','3D Model Title','3D Model Transform','Designator']);
 const otherProperty=Object.fromEntries(Object.entries(m.device.otherProperty).filter(([k])=>!excluded.has(k)));
 otherProperty.Name=m.value;
 const changed=await eda.sch_PrimitiveComponent.modify(old,{name:m.value,manufacturer:m.device.manufacturer,manufacturerId:m.device.manufacturerId,supplier:m.device.supplier,supplierId:m.device.supplierId,otherProperty});
 if(!changed)throw new Error('Cannot update resistor '+m.designator);
 const id=entry.original.id;
 const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(id);
 const samePinPositions=a=>a.length===oldPins.length&&a.every(p=>oldPins.some(q=>String(q.getState_PinNumber())===String(p.getState_PinNumber())&&Math.abs(q.getState_X()-p.getState_X())<1e-7&&Math.abs(q.getState_Y()-p.getState_Y())<1e-7));
 const rotation=old.getState_Rotation();
 const matches=samePinPositions(pins);
 if(!matches)throw new Error('Resistor geometry changed '+m.designator);
 updates.push({designator:m.designator,oldId:entry.original.id,id,lcsc:m.device.supplierId,value:m.value,rotation,pins});
}
let textsChanged=0;
for(const t of await eda.sch_PrimitiveText.getAll()){
 const content=t.getState_Content();
 let updated=content;
 if(content.startsWith('C3 输入保护')||content.startsWith('C4 输入保护'))updated=content.replace('100W','140W');
 if(content.startsWith('A1 输入保护')||content.startsWith('A2 输入保护'))updated=content.slice(0,2)+' 输入保护 / 默认配置，100W硬件预算';
 if(updated!==content){await eda.sch_PrimitiveText.modify(t,{content:updated});textsChanged++;}
}
const saved=await eda.sch_Document.save();
const file=await eda.sch_ManufactureData.getNetlistFile('protection_draft','EasyEDA');
const drc=await eda.sch_Drc.check(true,false,true);
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {saved,updates,textsChanged,drc,beforeSource,source:await eda.sys_FileManager.getDocumentSource(),netlist:file?await file.text():null};
""".replace('ITEMS',json.dumps(items,ensure_ascii=False))
(root/'update_protection_default.js').write_text(code,encoding='utf8')
print('Prepared',len(items),'native resistor value and procurement updates; retain existing 0805 geometry')
