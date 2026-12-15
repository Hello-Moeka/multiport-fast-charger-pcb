const EPCB_LayerId={BOARD_OUTLINE:11};
const EDMT_EditorDocumentType={PCB:3};
const document=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(document?.uuid!=='fbf1394b3f9c5b81'||document.documentType!==EDMT_EditorDocumentType.PCB)throw new Error('Wrong active PCB');
const before=await eda.sys_FileManager.getDocumentSource();
if(before.split('\n').some(l=>/^\{"type":"(LINE|PAD|VIA|COMPONENT|POLY|FILL|REGION|POUR|STRING|ARC)"/.test(l)))throw new Error('PCB contains primitives');
const edges=[];
for(const coords of [[0,0,100,0],[100,0,100,100],[100,100,0,100],[0,100,0,0]]){
 const item=await eda.pcb_PrimitiveLine.create('',EPCB_LayerId.BOARD_OUTLINE,...coords.map(x=>x/0.0254),10,false);
 if(!item)throw new Error('Outline edge unavailable');
 edges.push(item.getState_PrimitiveId());
}
const saved=await eda.pcb_Document.save();
const all=await eda.pcb_PrimitiveLine.getAll(undefined,EPCB_LayerId.BOARD_OUTLINE);
await eda.dmt_EditorControl.zoomToAllPrimitives(document.tabId);
return {saved,edges,count:all.length,source:await eda.sys_FileManager.getDocumentSource()};
