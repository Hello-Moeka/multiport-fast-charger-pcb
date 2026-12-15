const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
if((await eda.pcb_PrimitiveComponent.getAll()).length!==231)throw Error('Part count');
const plan=[{"des": "C410", "x_mm": 42.5, "y_mm": 67.25, "rotation": 180, "layer": 2, "id": "78e79d1a862ed7ac", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C411", "x_mm": 46.4, "y_mm": 67.5, "rotation": 0, "layer": 2, "id": "83feb239d8fb5815", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C412", "x_mm": 43.449999999999996, "y_mm": 64.1, "rotation": 270, "layer": 2, "id": "1c6e8a43c237e4ec", "expectedFootprint": "79fbb29513a9eae8"}, {"des": "C407", "x_mm": 52.4, "y_mm": 74.3, "rotation": 270, "layer": 2, "id": "2c15d66bd055045f", "expectedFootprint": "b525d74978469cce"}, {"des": "C408", "x_mm": 49.3, "y_mm": 74.3, "rotation": 270, "layer": 2, "id": "fdc347c5d978b2c4", "expectedFootprint": "b525d74978469cce"}, {"des": "R401", "x_mm": 50.3, "y_mm": 66.8, "rotation": 270, "layer": 2, "id": "54a49b7572c2df5b", "expectedFootprint": "0dbdfafbe9148de9"}];
const updated=[];
for(const p of plan){
 let c=await eda.pcb_PrimitiveComponent.get(p.id);if(!c||c.getState_Designator()!==p.des||c.getState_Footprint()?.uuid!==p.expectedFootprint)throw Error('Part changed '+p.des);
 if(c.getState_Layer()===p.layer&&Math.abs(c.getState_X()*.0254-p.x_mm)<.001&&Math.abs(c.getState_Y()*.0254-p.y_mm)<.001&&Math.abs(c.getState_Rotation()-p.rotation)<.001)continue;
 if(c.getState_Layer()!==p.layer){c.setState_Layer(p.layer);await c.done();await new Promise(r=>setTimeout(r,220));c=await eda.pcb_PrimitiveComponent.get(p.id);}
 c.setState_X(p.x_mm/.0254);c.setState_Y(p.y_mm/.0254);c.setState_Rotation(p.rotation);await c.done();await new Promise(r=>setTimeout(r,220));updated.push(p.des);
}
await eda.pcb_SelectControl.clearSelected();await eda.pcb_Document.save();await eda.dmt_EditorControl.zoomTo(49/.0254,50/.0254,1.7,tab);return {updated,status:'electrical_core_back_orientation_corrected_unrouted'};
