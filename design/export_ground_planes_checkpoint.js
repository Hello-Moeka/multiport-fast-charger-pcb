const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');
await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
await eda.pcb_Document.save();
const file=await eda.sys_FileManager.getProjectFileByProjectUuid(d.parentProjectUuid,'six_port_rotated_usb_98x96_ground_planes',undefined,'epro2');
if(!file)throw Error('No export');
const bytes=new Uint8Array(await file.arrayBuffer());let s='';
for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));
return {name:file.name,size:file.size,base64:btoa(s),source:await eda.sys_FileManager.getDocumentSource()};

