const p=await eda.dmt_Project.getCurrentProjectInfo();if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const cc=await eda.pcb_PrimitiveComponent.getAll();
const components=cc.map(c=>({id:c.getState_PrimitiveId(),des:c.getState_Designator(),uniqueId:c.getState_UniqueId(),x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation(),layer:c.getState_Layer(),footprint:c.getState_Footprint(),supplierId:c.getState_SupplierId(),manufacturerId:c.getState_ManufacturerId(),pads:c.getState_Pads()}));
const outlines=await eda.pcb_PrimitivePolyline.getAll(undefined,11);
return {components,outlines:outlines.map(o=>({id:o.getState_PrimitiveId(),source:o.getState_Polygon().getSource()})),layers:await eda.pcb_Layer.getAllLayers(),source:await eda.sys_FileManager.getDocumentSource()};
