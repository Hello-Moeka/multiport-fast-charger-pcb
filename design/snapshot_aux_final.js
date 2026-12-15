const tab='51634129074cf8ec@90cd93fd22eb4eec8737e57b1e9c960c';
const shot=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
if (!shot) throw new Error('No rendered image');
const bytes=new Uint8Array(await shot.arrayBuffer());
let binary='';
for (let i=0;i<bytes.length;i+=16384) binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
const f=await eda.sch_ManufactureData.getNetlistFile('auxiliary_draft','EasyEDA');
return {base64:btoa(binary),source:await eda.sys_FileManager.getDocumentSource(),netlist:f?await f.text():null};
