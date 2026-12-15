const PROJECT_ID = 'ac5ac2ddc95f7acb55cd30bc8da5ff1c73b3dad4c5d051d6f4fd869897336ed2';
const PAGES = [
  { name: 'P1_EMI_PFC', uuid: '98aa56cb72331ffc' },
  { name: 'P2_LLC_Power', uuid: '9423a8f11b5c4342' },
  { name: 'P3_SR_Output_OVP', uuid: '68e64f5c8d73aaf3' },
  { name: 'P4_Aux_Fan_Ctrl', uuid: '09f9e997a75aec3f' },
];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID, timeoutMs: 25000 });

// Open each page briefly (read-only! NEVER call save() after SourcePrimitive writes) so DRC & netlist read-model refreshes all 4 sheets
const openedTabs = [];
for (const pg of PAGES) {
  const tid = await eda.dmt_EditorControl.openDocument(pg.uuid);
  if (tid) openedTabs.push(tid);
  await sleep(600);
}
await sleep(1000);

// 1. Live Schematic DRC check (strict=true, userInterface=false, includeAllSchematicPages=true)
let drcRes = null;
try {
  drcRes = await eda.sch_Drc.check(true, false, true);
} catch (e) {
  drcRes = { err: String(e) };
}

// 2. Export JLCEDA Netlist
const nlRaw = await eda.sch_Netlist.getNetlist('JLCEDA');
const netlist = typeof nlRaw === 'string' ? JSON.parse(nlRaw) : nlRaw;

// 3. Render all 4 pages at 2400px width
const renders = [];
for (const pg of PAGES) {
  const res = await eda.sch_Document.renderRegion({
    projectId: PROJECT_ID,
    schematicName: 'Schematic2',
    pageName: pg.name,
    region: { minX: 0, minY: 0, maxX: 1655, maxY: 1170 },
    width: 2400,
    format: 'png',
  });
  if (!res || !res.ok || !res.value) {
    throw new Error(`renderRegion failed for ${pg.name}: ${JSON.stringify(res)}`);
  }
  const ab = await res.value.arrayBuffer();
  const bytes = new Uint8Array(ab);
  let bin = '';
  const CHUNK = 16384;
  for (let i = 0; i < bytes.length; i += CHUNK) {
    bin += String.fromCharCode(...bytes.subarray(i, i + CHUNK));
  }
  renders.push({ pageName: pg.name, size: bytes.length, base64: btoa(bin) });
}

for (const tid of openedTabs) {
  try { await eda.dmt_EditorControl.closeDocument(tid); } catch (_) {}
}
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID, timeoutMs: 20000 });
return { drcRes, netlist, renders };
