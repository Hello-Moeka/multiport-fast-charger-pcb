const project=await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
const before=await eda.sys_FileManager.getDocumentSource();
if (!before) throw new Error('No PCB source');
const editableTypes=new Set(['LINE','PAD','VIA','COMPONENT','POLY','FILL','REGION','POUR','STRING','ARC']);
for (const line of before.split('\n')) {
 const header=JSON.parse(line.split('||')[0]);
 if (editableTypes.has(header.type)) throw new Error('Existing PCB content found; do not overwrite it');
}
const mmToMil=x=>x/0.0254;
const outline=[];
for (const [x1,y1,x2,y2] of [[0,0,100,0],[100,0,100,100],[100,100,0,100],[0,100,0,0]]) {
 const edge=await eda.pcb_PrimitiveLine.create('',11,mmToMil(x1),mmToMil(y1),mmToMil(x2),mmToMil(y2),10,false);
 if (!edge) throw new Error('Board outline creation failed');
 outline.push(edge.getState_PrimitiveId());
}
const fourLayers=await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
const saved=await eda.pcb_Document.save();
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {outline,mm:[100,100],fourLayers,saved,source:await eda.sys_FileManager.getDocumentSource()};
