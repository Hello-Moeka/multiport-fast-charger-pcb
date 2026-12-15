const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!=='fbf1394b3f9c5b81')throw Error('Wrong PCB');
await eda.dmt_EditorControl.zoomTo(49/.0254,48/.0254,1.5,tab);
const shot=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);if(!shot)throw Error('No native capture');
const bytes=new Uint8Array(await shot.arrayBuffer());let s='';for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));
return {base64:btoa(s),mime:shot.type};
