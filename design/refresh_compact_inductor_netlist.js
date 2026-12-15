const tab=await eda.dmt_EditorControl.openDocument('5aaa1f0dca3305ce');await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='5aaa1f0dca3305ce')throw Error('Wrong schematic');
const c=(await eda.sch_PrimitiveComponent.getAll('part')).find(c=>c.getState_Designator()==='L601');
const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
await eda.sch_Document.save();const file=await eda.sch_ManufactureData.getNetlistFile('compact_inductor_verified','EasyEDA');
return {netlist:await file.text(),pins:pins.map(p=>({n:p.getState_PinNumber(),x:p.getState_X(),y:p.getState_Y(),a:p.getState_Rotation()})),wires:(await eda.sch_PrimitiveWire.getAll()).map(w=>({net:w.getState_Net(),line:w.getState_Line()}))};
