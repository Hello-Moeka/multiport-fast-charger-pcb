const current = await eda.dmt_Project.getCurrentProjectInfo();
if (current?.uuid !== '9738253053884a1583b39f06d1abb31a') throw new Error('Reference project is not active.');
const tab = await eda.dmt_EditorControl.openDocument('723282c7eb247d06');
if (!tab) throw new Error('Reference schematic did not open.');
const source = await eda.sys_FileManager.getDocumentSource();
let exported;
try {
  const file = await eda.sys_FileManager.getProjectFileByProjectUuid(current.uuid, 'reference_four_port', undefined, 'epro2');
  if (file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = '';
    for (let i = 0; i < bytes.length; i += 16384) binary += String.fromCharCode(...bytes.subarray(i, i + 16384));
    exported = { name: file.name, size: file.size, base64: btoa(binary) };
  }
} catch (error) { exported = { error: String(error) }; }
return { source, exported };
