const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const cs=await eda.pcb_PrimitiveComponent.getAll();
return {components:cs.map(c=>({id:c.getState_PrimitiveId(),des:c.getState_Designator(),uniqueId:c.getState_UniqueId(),x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation(),layer:c.getState_Layer(),footprint:c.getState_Footprint(),supplierId:c.getState_SupplierId(),manufacturerId:c.getState_ManufacturerId(),pads:c.getState_Pads()})),source:await eda.sys_FileManager.getDocumentSource(),layers:await eda.pcb_Layer.getAllLayers()};
