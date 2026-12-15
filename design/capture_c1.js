const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('7a63fffd1e96f4ee');
await eda.dmt_EditorControl.activateDocument(tab);
const shot=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
if(!shot)throw Error('No native capture');
const bytes=new Uint8Array(await shot.arrayBuffer());
let binary='';for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
return {page:'7a63fffd1e96f4ee',base64:btoa(binary),mime:shot.type};
