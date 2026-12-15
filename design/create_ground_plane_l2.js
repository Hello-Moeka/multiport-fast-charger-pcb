const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const layer=(await eda.pcb_Layer.getAllLayers()).find(l=>l.id===15);if(!layer||layer.layerStatus!==1)throw Error('L2 not enabled');
const all=await eda.pcb_PrimitivePour.getAll();let pour=all.find(p=>p.getState_Net()==='GND'&&p.getState_Layer()===15&&p.getState_PourName().toUpperCase()==='GND_L2_98X96');
if(!pour){const polygon=eda.pcb_MathPolygon.createPolygon([.5/.0254,.5/.0254,'L',97.5/.0254,.5/.0254,97.5/.0254,95.5/.0254,.5/.0254,95.5/.0254,.5/.0254,.5/.0254]);pour=await eda.pcb_PrimitivePour.create('GND',15,polygon,'solid',false,'GND_L2_98x96',1,.16/.0254,false);if(!pour)throw Error('Pour border failed');}
let returned=null,error=null;
try{const r=await pour.rebuildCopperRegion();returned=r?{id:r.getState_PrimitiveId(),regions:r.getState_PourFills().length}:null;}catch(e){error=String(e?.message??e);}
await eda.pcb_Document.save();return {pourBorderId:pour.getState_PrimitiveId(),returned,error,poured:(await eda.pcb_PrimitivePoured.getAll()).map(q=>({id:q.getState_PrimitiveId(),borderId:q.getState_PourPrimitiveId(),regions:q.getState_PourFills().length}))};
