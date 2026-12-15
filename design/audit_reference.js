const project = await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '9738253053884a1583b39f06d1abb31a') throw new Error('Not reference project');
const tab = await eda.dmt_EditorControl.openDocument('723282c7eb247d06');
const netFile = await eda.sch_ManufactureData.getNetlistFile('reference_main', 'EasyEDA');
const netlist = netFile ? await netFile.text() : null;
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
const shot = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
let screenshot = null;
if (shot) {
  const bytes = new Uint8Array(await shot.arrayBuffer());
  let binary = '';
  for (let offset=0; offset<bytes.length; offset+=16384) binary += String.fromCharCode(...bytes.subarray(offset,offset+16384));
  screenshot = {type:shot.type, base64:btoa(binary)};
}
return {netlist,screenshot};
