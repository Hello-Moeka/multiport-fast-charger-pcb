const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const p=await eda.pcb_PrimitivePolyline.get('461e85ccaeb417f5');if(!p||p.getState_Layer()!==11)throw Error('Outline changed');
const polygon=eda.pcb_MathPolygon.createPolygon([0,0,'L',0,100/.0254,98/.0254,100/.0254,98/.0254,0,0,0]);
if(!await eda.pcb_PrimitivePolyline.modify(p.getState_PrimitiveId(),{polygon}))throw Error('Outline modification failed');
await eda.pcb_Document.save();return {width_mm:98,height_mm:100,source:await eda.sys_FileManager.getDocumentSource()};
