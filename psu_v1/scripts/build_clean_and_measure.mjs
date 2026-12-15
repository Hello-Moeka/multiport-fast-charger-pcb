import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const LCEDA_EXE = 'C:\\Program Files\\lceda-pro\\lceda-pro.exe';
const PROJ_DIR = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/高压功率板_850W_v1';
const META_PATH = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/project_meta.json';
const DIMS_OUT = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/verified_key_footprints.json';

const EDITOR_SCRIPT = `
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const r2 = (v) => Math.round(v * 100) / 100;

// 1. Delete auto-generated empty Board1 so only our 4-page Board2 remains
await eda.dmt_Board.deleteBoard('Board1').catch(() => false);
await sleep(800);

const proj = await eda.dmt_Project.getCurrentProjectInfo();
const boards = await eda.dmt_Board.getAllBoardsInfo();
const b = boards?.[0];
const schUuid = b?.schematic?.uuid;
const pcbUuid = b?.pcb?.uuid;
const sch = schUuid ? await eda.dmt_Schematic.getSchematicInfo(schUuid) : null;

// 2. Search 220uF/180uF 450V caps & PQ2620 / PQ3535 / Toroid bases in local library
const extraSearch = {};
for (const q of ['220uF 450V', '180uF 450V', 'PQ2620', 'PQ-2620', 'PQ-3535', 'CS330', 'T130']) {
  const sr = await eda.lib_Device.search(q, undefined, undefined, undefined, 8).catch(() => []);
  extraSearch[q] = (sr || []).map((d) => ({
    name: d.name,
    lcsc: d.otherProperty?.['Supplier Part'] || '',
    fp: d.footprint?.displayTitle || d.footprintName || '',
    model3d: d.otherProperty?.['3D Model Title'] || '',
    supplierFp: d.otherProperty?.['Supplier Footprint'] || '',
  }));
}

// 3. Temporarily place key mechanical/magnetic/isolation parts onto P1_EMI_PFC, import into PCB, read exact pad coordinates (mm), then clean back to 0 components!
const sampleCodes = [
  'C2976783',   // HF115F relay
  'C5142780',   // FC-HLF2018 CMC
  'C601208',    // WJ35C-B-8.25-3P
  'C8426',      // WJ35C-A-8.25-2P
  'C601223',    // WJ45C-A-9.5-3P
  'C8398',      // WJ45C-A-9.5-2P
  'C8416',      // WJ45C-B-9.5-4P
  'C79882',     // EL1018 SOP-4L wide opto
  'C3008368',   // PC817C DIP-4
  'C390163',    // KP333J1000VP15 33nF/1000V
  'C5318',      // VIPER22ADIP-E
  'C9900304480',// EE19(5+5)
  'C55199154',  // PQ-3220A(6+6P)
  'C41432874',  // PQ35-100M
  'C2984755',   // GBJ2510
  'C502881',    // NCE65TF099F TO-220F
  'C464168',    // FFSP1065A TO-220-2 P5.08
  'C341726',    // NCEP15T14 TO-220
  'C1582964',   // 150uF 450V D22x35
  'C48084',     // 3296W-1-104LF
];

const pageName = sch?.page?.[0]?.name || 'P1_EMI_PFC';
const schName = sch?.name || 'Schematic2';
const projectId = proj.uuid;

const placedIds = [];
for (let i = 0; i < sampleCodes.length; i++) {
  const c = sampleCodes[i];
  const r = await eda.lib_Device.getByLcscIds(c);
  const dev = Array.isArray(r) ? r[0] : r;
  if (!dev) continue;
  const addRes = await eda.sch_SourcePrimitiveComponent.add({
    projectId,
    schematicName: schName,
    pageName,
    libraryUuid: dev.libraryUuid,
    name: dev.name,
    x: 200 + (i % 5) * 220,
    y: 900 - Math.floor(i / 5) * 180,
    designator: 'TMP' + (i + 1),
    rotation: 0,
    mirror: false,
  });
  if (addRes?.ok && addRes.value?.primitiveId) {
    placedIds.push({ code: c, devName: dev.name, primId: addRes.value.primitiveId, des: 'TMP' + (i + 1) });
  }
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 15000 });
await sleep(800);

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(800);
await eda.pcb_Document.importChanges(schUuid, true);
await sleep(1800);

const pcbComps = await eda.pcb_PrimitiveComponent.getAll();
const fpMeasured = {};
for (const c of pcbComps) {
  const des = c.getState_Designator ? c.getState_Designator() : '';
  const meta = placedIds.find((x) => x.des === des);
  if (!meta) continue;
  const cx = c.getState_X();
  const cy = c.getState_Y();
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  const pinList = pins.map((p) => ({
    num: String(p.getState_PadNumber()),
    dx_mm: r2((p.getState_X() - cx) * MIL_TO_MM),
    dy_mm: r2((p.getState_Y() - cy) * MIL_TO_MM),
    layer: p.getState_Layer(),
    pad_mm: Array.isArray(p.getState_Pad?.()) ? p.getState_Pad().slice(0, 3).map((v) => typeof v === 'number' ? r2(v * MIL_TO_MM) : v) : null,
    hole_mm: Array.isArray(p.getState_Hole?.()) ? p.getState_Hole().slice(0, 3).map((v) => typeof v === 'number' ? r2(v * MIL_TO_MM) : v) : null,
  }));
  const xs = pinList.map((p) => p.dx_mm);
  const ys = pinList.map((p) => p.dy_mm);
  fpMeasured[meta.code] = {
    devName: meta.devName,
    fpName: c.getState_FootprintName ? c.getState_FootprintName() : '',
    pinCount: pinList.length,
    spanX_mm: xs.length ? r2(Math.max(...xs) - Math.min(...xs)) : 0,
    spanY_mm: ys.length ? r2(Math.max(...ys) - Math.min(...ys)) : 0,
    pins: pinList,
  };
}

// Clean temporary components from schematic and PCB so project returns to pristine blank state
for (const item of placedIds) {
  await eda.sch_SourcePrimitiveComponent.remove({
    projectId,
    schematicName: schName,
    pageName,
    primitiveId: item.primId,
    withWires: true,
  });
}
await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 15000 });
await sleep(600);
const compIdsToDel = pcbComps.map((c) => c.getState_PrimitiveId());
if (compIdsToDel.length) await eda.pcb_PrimitiveComponent.delete(compIdsToDel);
await eda.pcb_Document.save();
await sleep(800);

return {
  projectUuid: proj.uuid,
  boardName: b?.name,
  sch: {
    uuid: sch?.uuid,
    name: sch?.name,
    pages: (sch?.page || []).map((p) => ({
      uuid: p.uuid,
      name: p.name,
      width: Number(p.titleBlockData?.Width?.value || 1655),
      height: Number(p.titleBlockData?.Height?.value || 1170),
    })),
  },
  pcb: { uuid: pcbUuid, name: b?.pcb?.name },
  extraSearch,
  fpMeasured,
};
`;

async function run() {
  const child = spawn(LCEDA_EXE, ['--mcp', 'stdio'], { stdio: ['pipe', 'pipe', 'pipe'] });
  let nextId = 1;
  const pending = new Map();
  let buf = '';
  child.stdout.on('data', (chunk) => {
    buf += chunk.toString('utf8');
    const lines = buf.split('\n');
    buf = lines.pop();
    for (const line of lines) {
      if (!line.trim()) continue;
      try {
        const msg = JSON.parse(line);
        const cb = pending.get(msg.id);
        if (cb) {
          pending.delete(msg.id);
          cb(msg);
        }
      } catch {}
    }
  });
  const rpc = (method, params) =>
    new Promise((resolve, reject) => {
      const id = nextId++;
      pending.set(id, (m) => (m.error ? reject(new Error(JSON.stringify(m.error))) : resolve(m.result)));
      child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
    });
  const call = async (p, input = {}) => {
    const r = await rpc('tools/call', { name: 'lceda-pro.call', arguments: { path: p, input } });
    return JSON.parse(r.content[0].text);
  };

  await rpc('initialize', {
    protocolVersion: '2024-11-05',
    capabilities: {},
    clientInfo: { name: 'psu_v1_measure', version: '1.0.0' },
  });
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');

  const sl = await call('session.list');
  const mainSess = (sl.data || []).find((s) => s.status === 'alive' && s.origin === 'user') || sl.data?.[0];

  const tmpFile = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/scripts/_tmp_measure.js';
  fs.writeFileSync(tmpFile, EDITOR_SCRIPT, 'utf8');
  let resData;
  try {
    const res = await call('invoke', {
      session: mainSess.sessionId,
      codeFile: tmpFile,
      timeout: 90000,
    });
    resData = res.data?.result ?? res.data;
  } finally {
    try { fs.unlinkSync(tmpFile); } catch {}
  }

  // Validate remaining .esch2 / .epcb2 files with lenient=true (standard for editor-saved files)
  const filesToValidate = [];
  const walk = (dir) => {
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = `${dir}/${ent.name}`;
      if (ent.isDirectory()) walk(full);
      else if (/\.(esch2|epcb2)$/i.test(ent.name)) filesToValidate.push(full);
    }
  };
  walk(PROJ_DIR);

  const validations = [];
  for (const f of filesToValidate) {
    const vRes = await call('format.validate', { file: f, lenient: true });
    validations.push({
      file: path.relative(PROJ_DIR, f).replace(/\\/g, '/'),
      ok: vRes.data?.ok ?? vRes.ok,
      summary: vRes.data?.summary,
    });
  }

  fs.writeFileSync(DIMS_OUT, JSON.stringify({ extraSearch: resData.extraSearch, fpMeasured: resData.fpMeasured }, null, 2), 'utf8');
  fs.writeFileSync(
    META_PATH,
    JSON.stringify(
      {
        projectUuid: resData.projectUuid,
        projectName: '高压功率板_850W_v1',
        projectPath: 'e:\\OpenCode\\多口快充模块pcb设计\\psu_v1\\project\\高压功率板_850W_v1\\高压功率板_850W_v1.eprj3',
        sessionId: mainSess.sessionId,
        boardName: resData.boardName,
        schematic: resData.sch,
        pcb: resData.pcb,
        formatValidation: validations,
      },
      null,
      2
    ),
    'utf8'
  );
  console.log('Measured footprints:', Object.keys(resData.fpMeasured || {}).length);
  console.log('Format validations:', JSON.stringify(validations, null, 2));
  child.stdin.end();
}

run().catch((e) => {
  console.error(e);
  process.exit(1);
});
