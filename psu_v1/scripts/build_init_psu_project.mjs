import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const LCEDA_EXE = 'C:\\Program Files\\lceda-pro\\lceda-pro.exe';
const ROOT_DIR = 'e:/OpenCode/多口快充模块pcb设计/psu_v1';
const PROJ_PARENT = `${ROOT_DIR}/project`;
const PROJ_NAME = '高压功率板_850W_v1';
const PROJ_DIR = `${PROJ_PARENT}/${PROJ_NAME}`;
const EPRJ3_PATH = `${PROJ_DIR}/${PROJ_NAME}.eprj3`;
const META_PATH = `${PROJ_PARENT}/project_meta.json`;

class LcedaMcpClient {
  constructor() {
    this.child = spawn(LCEDA_EXE, ['--mcp', 'stdio'], { stdio: ['pipe', 'pipe', 'pipe'] });
    this.nextId = 1;
    this.pending = new Map();
    let buf = '';
    this.child.stdout.on('data', (chunk) => {
      buf += chunk.toString('utf8');
      const lines = buf.split('\n');
      buf = lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        try {
          const msg = JSON.parse(line);
          const cb = this.pending.get(msg.id);
          if (cb) {
            this.pending.delete(msg.id);
            cb(msg);
          }
        } catch {}
      }
    });
  }
  rpc(method, params) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, (msg) => (msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result)));
      this.child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
    });
  }
  async init() {
    await this.rpc('initialize', {
      protocolVersion: '2024-11-05',
      capabilities: {},
      clientInfo: { name: 'psu_v1_init', version: '1.0.0' },
    });
    this.child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');
  }
  async call(cmdPath, input = {}) {
    const res = await this.rpc('tools/call', { name: 'lceda-pro.call', arguments: { path: cmdPath, input } });
    const text = res?.content?.[0]?.text;
    const parsed = text ? JSON.parse(text) : res;
    if (parsed && parsed.ok === false) throw new Error(`lceda-pro.call(${cmdPath}) failed: ${JSON.stringify(parsed)}`);
    return parsed;
  }
  close() {
    try { this.child.stdin.end(); } catch {}
  }
}

const INIT_IN_MAIN_SESSION = `
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MM_TO_MIL = 1.0 / 0.0254;

const projectUuid = await eda.dmt_Project.createProject(
  '高压功率板_850W_v1',
  'hv-psu-850w-v1',
  undefined,
  undefined,
  '850W (31.5V/27A) CCM Boost PFC + Half-Bridge LLC + Dual SR Power Supply v1.0',
  undefined,
  EDMT_ProjectFileFormat.EPRJ3
);
if (!projectUuid) throw new Error('createProject returned undefined');

await sleep(1200);
await eda.dmt_Project.waitForReady(projectUuid).catch(() => {});

const opened = await eda.dmt_Project.openProject(projectUuid);
if (!opened) throw new Error('openProject returned false');
await sleep(1200);

const schUuid = await eda.dmt_Schematic.createSchematic();
if (!schUuid) throw new Error('createSchematic returned undefined');
await sleep(800);
await eda.dmt_Schematic.modifySchematicName(schUuid, 'Schematic1');
await sleep(400);

let schInfo = await eda.dmt_Schematic.getSchematicInfo(schUuid);
const pageNames = [
  'P1_EMI_PFC',
  'P2_LLC_Power',
  'P3_SR_Output_OVP',
  'P4_Aux_Fan_Ctrl'
];

const pageUuids = [schInfo.page[0].uuid];
for (let i = 1; i < pageNames.length; i++) {
  const pu = await eda.dmt_Schematic.createSchematicPage(schUuid);
  if (!pu) throw new Error('createSchematicPage failed at index ' + i);
  pageUuids.push(pu);
  await sleep(350);
}

await sleep(600);
const pageDetails = [];
for (let i = 0; i < pageNames.length; i++) {
  await eda.dmt_Schematic.modifySchematicPageName(pageUuids[i], pageNames[i]);
  await sleep(250);
  await eda.dmt_EditorControl.openDocument(pageUuids[i]);
  if (eda.dmt_EditorControl.waitForDocumentReady) {
    await eda.dmt_EditorControl.waitForDocumentReady(pageUuids[i]).catch(() => {});
  }
  await sleep(450);
  await eda.dmt_Schematic.modifySchematicPageTitleBlock(true, {
    Size: { showTitle: false, showValue: false, value: 'A3' },
    Version: { showTitle: false, showValue: false, value: 'V1.0' },
  });
  await sleep(250);
  await eda.sch_Document.save();
  await sleep(350);
  const pInfo = await eda.dmt_Schematic.getSchematicPageInfo(pageUuids[i]);
  pageDetails.push({
    uuid: pageUuids[i],
    name: pInfo?.name || pageNames[i],
    size: pInfo?.titleBlockData?.Size?.value || 'A3',
    width: Number(pInfo?.titleBlockData?.Width?.value || 1655),
    height: Number(pInfo?.titleBlockData?.Height?.value || 1170),
  });
}

const pcbUuid = await eda.dmt_Pcb.createPcb();
if (!pcbUuid) throw new Error('createPcb returned undefined');
await sleep(800);
await eda.dmt_Pcb.modifyPcbName(pcbUuid, 'PCB1');
await sleep(400);

const boardName = await Promise.race([
  eda.dmt_Board.createBoard(schUuid, pcbUuid),
  sleep(4000).then(() => 'Board1'),
]);
await sleep(800);
await eda.dmt_Project.waitForReady(projectUuid).catch(() => {});

await eda.dmt_EditorControl.openDocument(pcbUuid);
if (eda.dmt_EditorControl.waitForDocumentReady) {
  await eda.dmt_EditorControl.waitForDocumentReady(pcbUuid).catch(() => {});
}
await sleep(1000);
await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
await sleep(500);

const oldPolys = await eda.pcb_PrimitivePolyline.getAll();
const oldOutlines = oldPolys.filter((pl) => pl.getState_Layer && pl.getState_Layer() === 11).map((pl) => pl.getState_PrimitiveId());
if (oldOutlines.length) await eda.pcb_PrimitivePolyline.delete(oldOutlines);

const B = Number((100.0 * MM_TO_MIL).toFixed(2));
const outlinePoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', B, 0, B, B, 0, B, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, outlinePoly, 6, true);

const m3Pts = [
  ['M3_BL', 4.5, 4.5],
  ['M3_BR', 95.5, 4.5],
  ['M3_TL', 4.5, 95.5],
  ['M3_TR', 95.5, 95.5],
];
for (const [label, xMm, yMm] of m3Pts) {
  await eda.pcb_PrimitivePad.create(
    12,
    label,
    Number((xMm * MM_TO_MIL).toFixed(2)),
    Number((yMm * MM_TO_MIL).toFixed(2)),
    0,
    ['ELLIPSE', 125.984, 125.984],
    '',
    ['ROUND', 125.984],
    0, 0, 0, false, 0, undefined, null, null, true
  );
}

await eda.pcb_Document.save();
await sleep(1000);

// Also search MERSUN PQ bobbins while we're here!
const bobbins = await eda.lib_Device.search('变压器骨架 PQ', undefined, undefined, undefined, 15).catch(() => []);
const pq35b = await eda.lib_Device.search('PQ3535', undefined, undefined, undefined, 10).catch(() => []);
const ee19b = await eda.lib_Device.search('变压器骨架 EE19', undefined, undefined, undefined, 10).catch(() => []);

const projInfo = await eda.dmt_Project.getCurrentProjectInfo();
return {
  projectUuid,
  projInfo,
  boardName: boardName || 'Board1',
  schematic: { uuid: schUuid, name: 'Schematic1', pages: pageDetails },
  pcb: { uuid: pcbUuid, name: 'PCB1' },
  bobbinSearch: {
    pq: (bobbins || []).map((d) => ({ name: d.name, lcsc: d.otherProperty?.['Supplier Part'] || '', fp: d.footprint?.displayTitle || d.footprintName || '' })),
    pq3535: (pq35b || []).map((d) => ({ name: d.name, lcsc: d.otherProperty?.['Supplier Part'] || '', fp: d.footprint?.displayTitle || d.footprintName || '' })),
    ee19: (ee19b || []).map((d) => ({ name: d.name, lcsc: d.otherProperty?.['Supplier Part'] || '', fp: d.footprint?.displayTitle || d.footprintName || '' })),
  },
};
`;

async function main() {
  const client = new LcedaMcpClient();
  await client.init();

  if (fs.existsSync(PROJ_DIR)) {
    fs.rmSync(PROJ_DIR, { recursive: true, force: true });
  }

  const sessList = await client.call('session.list');
  const mainSess = (sessList.data || []).find((s) => s.status === 'alive' && s.origin === 'user') || sessList.data?.[0];
  if (!mainSess) throw new Error('No alive user session found');
  console.log('[1/3] Using active main session:', mainSess.sessionId);

  const tmpCodePath = `${ROOT_DIR}/scripts/_tmp_init_main.js`;
  fs.writeFileSync(tmpCodePath, INIT_IN_MAIN_SESSION, 'utf8');
  let setupMeta;
  try {
    const invRes = await client.call('invoke', {
      session: mainSess.sessionId,
      codeFile: tmpCodePath,
      timeout: 60000,
    });
    setupMeta = invRes.data?.result ?? invRes.data;
    console.log('[2/3] Created project in main session:', JSON.stringify(setupMeta, null, 2));
  } finally {
    try { fs.unlinkSync(tmpCodePath); } catch {}
  }

  const filesToValidate = [];
  const walk = (dir) => {
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = `${dir}/${ent.name}`;
      if (ent.isDirectory()) walk(full);
      else if (/\.(esch2|epcb2|epan2)$/i.test(ent.name)) filesToValidate.push(full);
    }
  };
  walk(PROJ_DIR);

  const validations = [];
  for (const f of filesToValidate) {
    const vRes = await client.call('format.validate', { file: f });
    validations.push({
      file: path.relative(PROJ_DIR, f).replace(/\\/g, '/'),
      ok: vRes.ok,
      summary: vRes.data?.summary || vRes.data,
    });
  }
  console.log('[3/3] format.validate results:', JSON.stringify(validations, null, 2));

  const metaOut = {
    projectUuid: setupMeta?.projectUuid || '',
    projectName: PROJ_NAME,
    projectPath: EPRJ3_PATH.replace(/\//g, '\\'),
    sessionId: mainSess.sessionId,
    boardName: setupMeta?.boardName || 'Board1',
    schematic: setupMeta?.schematic || null,
    pcb: setupMeta?.pcb || null,
    bobbinSearch: setupMeta?.bobbinSearch || null,
    formatValidation: validations,
  };
  fs.writeFileSync(META_PATH, JSON.stringify(metaOut, null, 2), 'utf8');
  console.log('Saved project_meta.json ->', META_PATH);

  client.close();
}

main().catch((err) => {
  console.error('FATAL:', err);
  process.exit(1);
});
