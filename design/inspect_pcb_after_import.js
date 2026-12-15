const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
await eda.dmt_EditorControl.activateDocument(tab);
const components=await eda.pcb_PrimitiveComponent.getAll();
const shot=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
let base64=null;if(shot){const bytes=new Uint8Array(await shot.arrayBuffer());let s='';for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));base64=btoa(s);}
return {count:components.length,source:await eda.sys_FileManager.getDocumentSource(),base64};
