const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const created=[];
for(const [layer,name] of [[1,'GND_TOP_98X96'],[2,'GND_BOTTOM_98X96']]){
 let pour=(await eda.pcb_PrimitivePour.getAll()).find(p=>p.getState_Net()==='GND'&&p.getState_Layer()===layer&&p.getState_PourName().toUpperCase()===name);
 if(!pour){const polygon=eda.pcb_MathPolygon.createPolygon([.5/.0254,.5/.0254,'L',97.5/.0254,.5/.0254,97.5/.0254,95.5/.0254,.5/.0254,95.5/.0254,.5/.0254,.5/.0254]);pour=await eda.pcb_PrimitivePour.create('GND',layer,polygon,'solid',false,name,1,.16/.0254,false);if(!pour)throw Error('Outer ground pour failed');created.push(pour.getState_PrimitiveId());}
 const rebuilt=await pour.rebuildCopperRegion();if(!rebuilt)throw Error('No native poured copper returned');
}
await eda.pcb_Document.save();return {created,borders:(await eda.pcb_PrimitivePour.getAll()).map(p=>({id:p.getState_PrimitiveId(),name:p.getState_PourName(),net:p.getState_Net(),layer:p.getState_Layer()})),poured:(await eda.pcb_PrimitivePoured.getAll()).map(q=>({id:q.getState_PrimitiveId(),borderId:q.getState_PourPrimitiveId(),positiveContours:q.getState_PourFills().filter(r=>r.fill).length,totalContours:q.getState_PourFills().length}))};
