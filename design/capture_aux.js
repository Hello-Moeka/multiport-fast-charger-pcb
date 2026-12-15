const project=await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const tab=await eda.dmt_EditorControl.openDocument('51634129074cf8ec');
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
const shot=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
let image=null;
if (shot) {
 const bytes=new Uint8Array(await shot.arrayBuffer());
 let binary='';
 for (let i=0;i<bytes.length;i+=16384) binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
 image={type:shot.type,base64:btoa(binary)};
}
return {project:{uuid:project.uuid,name:project.friendlyName},document:await eda.dmt_SelectControl.getCurrentDocumentInfo(),image};
