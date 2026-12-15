const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
await eda.dmt_EditorControl.zoomTo(12/.0254,25.5/.0254,12,tab);
const f=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);if(!f)throw Error('No capture');
const bytes=new Uint8Array(await f.arrayBuffer());let s='';for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));
return {base64:btoa(s),type:f.type};
