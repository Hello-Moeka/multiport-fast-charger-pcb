const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.pcb_PrimitivePolyline.getAll()).length||(await eda.pcb_PrimitiveLine.getAll()).length)throw Error('Outline already present');
let id=null,error=null;const size=100/0.0254;
try{const polygon=eda.pcb_MathPolygon.createPolygon([0,0,'L',size,0,size,size,0,size,0,0]);const line=await eda.pcb_PrimitivePolyline.create('',11,polygon,5,false);id=line?.getState_PrimitiveId()??null;}catch(e){error=String(e);}
return {id,error,polylines:(await eda.pcb_PrimitivePolyline.getAll()).length};
