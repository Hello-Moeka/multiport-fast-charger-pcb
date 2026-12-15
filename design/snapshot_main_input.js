const tab=await eda.dmt_EditorControl.openDocument('bc7077736ad0e819');
await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(d?.uuid!=='bc7077736ad0e819'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong main input document');
const f=await eda.sch_ManufactureData.getNetlistFile('six_port_with_main_input','EasyEDA');
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
const shot=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
let image=null;
if(shot){const bytes=new Uint8Array(await shot.arrayBuffer());let s='';for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));image={type:shot.type,base64:btoa(s)};}
return {page:d.uuid,pages:await eda.dmt_Schematic.getAllSchematicPagesInfo(),netlist:f?await f.text():null,source:await eda.sys_FileManager.getDocumentSource(),image};
