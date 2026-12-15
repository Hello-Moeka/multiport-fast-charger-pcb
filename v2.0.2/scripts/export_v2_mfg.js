const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pcbUuid = '79e1dd1d493ba9a1';
await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(800);

function abToBase64(buf) {
  const bytes = new Uint8Array(buf);
  let binary = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

const outDir = 'e:\\OpenCode\\多口快充模块pcb设计\\v2.0.2\\outputs\\';
const gerberFile = await eda.pcb_ManufactureData.getGerberFile('FastCharger_V2_6L_Gerber');
const cplCsvFile = await eda.pcb_ManufactureData.getPickAndPlaceFile('FastCharger_V2_CPL_raw', 'csv', 'mm');
const cplXlsxFile = await eda.pcb_ManufactureData.getPickAndPlaceFile('FastCharger_V2_CPL', 'xlsx', 'mm');

const res = { gerberSaved: false, cplCsvSaved: false, cplXlsxSaved: false };

if (gerberFile) {
  res.gerberSize = gerberFile.size;
  try {
    res.gerberSaved = await eda.sys_FileSystem.saveFileToFileSystem(outDir + 'FastCharger_V2_6L_Gerber.zip', gerberFile);
  } catch (e) {
    res.gerberErr = String(e);
  }
  if (!res.gerberSaved) {
    res.gerberB64 = abToBase64(await gerberFile.arrayBuffer());
  }
}

if (cplCsvFile) {
  res.cplCsvSize = cplCsvFile.size;
  try {
    res.cplCsvSaved = await eda.sys_FileSystem.saveFileToFileSystem(outDir + 'FastCharger_V2_CPL_raw.tsv', cplCsvFile);
  } catch (e) {
    res.cplCsvErr = String(e);
  }
  if (!res.cplCsvSaved) {
    res.cplCsvB64 = abToBase64(await cplCsvFile.arrayBuffer());
  }
}

if (cplXlsxFile) {
  res.cplXlsxSize = cplXlsxFile.size;
  try {
    res.cplXlsxSaved = await eda.sys_FileSystem.saveFileToFileSystem(outDir + 'FastCharger_V2_CPL.xlsx', cplXlsxFile);
  } catch (e) {
    res.cplXlsxErr = String(e);
  }
  if (!res.cplXlsxSaved) {
    res.cplXlsxB64 = abToBase64(await cplXlsxFile.arrayBuffer());
  }
}

return res;
