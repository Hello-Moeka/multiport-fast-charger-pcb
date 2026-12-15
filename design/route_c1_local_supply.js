const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
const selected=['C1_BST','C1_VDD3V3','C1_VDD5'];
const nets=new Set((await eda.pcb_PrimitiveComponent.getAll()).flatMap(c=>c.getState_Pads().map(p=>p.net)).filter(Boolean));
const before={source:await eda.sys_FileManager.getDocumentSource(),lines:(await eda.pcb_PrimitiveLine.getAll()).map(l=>l.getState_PrimitiveId()),vias:(await eda.pcb_PrimitiveVia.getAll()).map(v=>v.getState_PrimitiveId())};
const result=await eda.pcb_Document.autoRouting({RoutingNets:selected,ignoreNets:[...nets].filter(n=>!selected.includes(n)),layers:[1,2],existingPrimitiveMode:'keep',optimization:1,cornerStyle:0});
await eda.pcb_Document.save();
return {before,result,lineCountAfter:(await eda.pcb_PrimitiveLine.getAll()).length,viaCountAfter:(await eda.pcb_PrimitiveVia.getAll()).length};
