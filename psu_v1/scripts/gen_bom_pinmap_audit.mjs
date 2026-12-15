import { spawn } from 'node:child_process';
import fs from 'node:fs';

const LCEDA_EXE = 'C:\\Program Files\\lceda-pro\\lceda-pro.exe';
const OUT_PATH = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/bom_symbol_pinmap.json';

const SEMI_AND_CORE_CODES = [
  // From bom_psu_v1.csv newly added semiconductors + alternatives
  'C2099', 'C909967', 'C330229', 'C2900677',
  'C2892231', 'C84105', 'C77990',
  'C5143135', 'C84104', 'C77991',
  'C16015', 'C2904059', 'C19077414', 'C545295',
  'C64885', 'C8598', 'C5365715',
  // All core ICs, MOSFETs, Diodes, Relays, Optos, Pots, Terminals
  'C601223', 'C3131', 'C8852', 'C72690', 'C2976783', 'C2981467', 'C5142780', 'C2974840', 'C2984755',
  'C88567', 'C502878', 'C464168', 'C5204901', 'C1582964',
  'C2969779', 'C502881', 'C390163', 'C479760',
  'C5191718', 'C341726', 'C46550451', 'C53330120', 'C77102', 'C4944118', 'C8416',
  'C23892', 'C79882', 'C48084', 'C5423',
  'C5318', 'C9900304480', 'C5378684', 'C7466756',
];

const BASIC_SEARCHES = [
  '330k 1206 1%',
  '1uF 630V CBB',
  '100mR 2512 1%',
  '0.1R 2512 1%',
  '100uF 25V 插件',
  '470uF 25V 插件',
  'LED 0805 绿',
  'LED 0805 红',
  'XH2.54-2P',
  'XH2.54-4P',
  '1nF 1000V 1206',
  '100nF 50V 0805',
  '1uF 50V 0805',
  '2.2uF 25V 0805',
  '10k 0805 1%',
  '160R 1206 1%',
];

const AUDIT_SCRIPT = `
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const r2 = (v) => Math.round(Number(v) * 100) / 100;

const codes = __CLI__.args.codes || [];
const searches = __CLI__.args.searches || [];

const proj = await eda.dmt_Project.getCurrentProjectInfo();
const boards = await eda.dmt_Board.getAllBoardsInfo();
const b = boards?.[0];
const sch = await eda.dmt_Schematic.getSchematicInfo(b.schematic.uuid);
const projectId = proj.uuid;
const schematicName = sch.name;
const pageName = sch.page[0].name;

const byCode = {};
const placed = [];

for (let i = 0; i < codes.length; i++) {
  const c = codes[i];
  const r = await eda.lib_Device.getByLcscIds(c).catch(() => null);
  const dev = Array.isArray(r) ? r[0] : r;
  if (!dev) {
    byCode[c] = { found: false };
    continue;
  }
  const addRes = await eda.sch_SourcePrimitiveComponent.add({
    projectId,
    schematicName,
    pageName,
    libraryUuid: dev.libraryUuid,
    name: dev.name,
    x: 150 + (i % 8) * 170,
    y: 1050 - Math.floor(i / 8) * 150,
    designator: 'PINCHK' + (i + 1),
    rotation: 0,
    mirror: false,
  });
  if (addRes?.ok && addRes.value?.primitiveId) {
    const pid = addRes.value.primitiveId;
    placed.push(pid);
    const pg = await eda.sch_SourcePin.getGeometry({ projectId, schematicName, pageName, primitiveId: pid });
    const cx = 150 + (i % 8) * 170;
    const cy = 1050 - Math.floor(i / 8) * 150;
    byCode[c] = {
      found: true,
      name: dev.name,
      mpn: dev.otherProperty?.['Manufacturer Part'] || dev.name,
      pkg: dev.otherProperty?.['Supplier Footprint'] || '',
      model3d: dev.otherProperty?.['3D Model Title'] || '',
      pins: (pg?.value || []).map((p) => ({
        num: String(p.pinNumber),
        name: String(p.pinName),
        side: p.side,
        dx: r2(p.x - cx),
        dy: r2(p.y - cy),
      })),
    };
  } else {
    byCode[c] = { found: true, name: dev.name, addFailed: addRes };
  }
}

// Clean up all temporary schematic components immediately
for (const pid of placed) {
  await eda.sch_SourcePrimitiveComponent.remove({
    projectId,
    schematicName,
    pageName,
    primitiveId: pid,
    withWires: true,
  });
}
await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 15000 });

const searchHits = {};
for (const q of searches) {
  const sr = await eda.lib_Device.search(q, undefined, undefined, undefined, 5).catch(() => []);
  searchHits[q] = (sr || []).slice(0, 5).map((d) => ({
    name: d.name,
    lcsc: d.otherProperty?.['Supplier Part'] || '',
    pkg: d.otherProperty?.['Supplier Footprint'] || '',
    val: d.otherProperty?.Value || '',
  }));
}

return { byCode, searchHits };
`;

async function main() {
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
    clientInfo: { name: 'psu_v1_pinmap', version: '1.0.0' },
  });
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');

  const sl = await call('session.list');
  const mainSess = (sl.data || []).find((s) => s.status === 'alive' && s.origin === 'user') || sl.data?.[0];

  const tmpFile = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/scripts/_tmp_pinmap.js';
  fs.writeFileSync(tmpFile, AUDIT_SCRIPT, 'utf8');
  try {
    const res = await call('invoke', {
      session: mainSess.sessionId,
      codeFile: tmpFile,
      args: { codes: SEMI_AND_CORE_CODES, searches: BASIC_SEARCHES },
      timeout: 90000,
    });
    const out = res.data?.result ?? res.data;
    fs.writeFileSync(OUT_PATH, JSON.stringify(out, null, 2), 'utf8');
    const missing = Object.entries(out.byCode || {}).filter(([, v]) => !v.found).map(([k]) => k);
    console.log('Saved symbol pinmap to', OUT_PATH);
    console.log('Total checked:', SEMI_AND_CORE_CODES.length, '| Missing:', missing);
  } finally {
    try { fs.unlinkSync(tmpFile); } catch {}
    child.stdin.end();
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
