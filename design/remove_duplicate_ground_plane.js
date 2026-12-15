const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const original=await eda.pcb_PrimitivePour.get('2d5140e93d92172f');const duplicate=await eda.pcb_PrimitivePour.get('d3e2a20561cbac1d');
if(duplicate){if(!original||duplicate.getState_Net()!=='GND'||duplicate.getState_Layer()!==15||JSON.stringify(duplicate.getState_ComplexPolygon().getSource())!==JSON.stringify(original.getState_ComplexPolygon().getSource()))throw Error('Not an identical plane');await eda.pcb_PrimitivePour.delete(duplicate.getState_PrimitiveId());}
await eda.pcb_Document.save();return {borders:(await eda.pcb_PrimitivePour.getAll()).map(p=>({id:p.getState_PrimitiveId(),name:p.getState_PourName(),layer:p.getState_Layer()}))};
