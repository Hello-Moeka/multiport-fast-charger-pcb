const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const file=await eda.sys_FileManager.getProjectFileByProjectUuid(p.uuid,'six_port_power_draft',undefined,'epro2');
if(!file)throw Error('No project file');
const bytes=new Uint8Array(await file.arrayBuffer());
let s='';for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));
return {name:file.name,size:file.size,base64:btoa(s),project:p.uuid,pages:await eda.dmt_Schematic.getAllSchematicPagesInfo()};
