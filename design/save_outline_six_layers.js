const p=await eda.dmt_Project.getCurrentProjectInfo();if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const outlines=await eda.pcb_PrimitivePolyline.getAll(undefined,11);
if(outlines.length!==1)throw Error('Expected one outline');
const source=outlines[0].getState_Polygon().getSource();
const layers=await eda.pcb_Layer.setTheNumberOfCopperLayers(6);
const saved=await eda.pcb_Document.save();
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {source,layer11:outlines[0].getState_Layer(),layers,saved,allLayers:await eda.pcb_Layer.getAllLayers()};
