import { spawn } from 'node:child_process';
import fs from 'node:fs';

const LCEDA_EXE = 'C:\\Program Files\\lceda-pro\\lceda-pro.exe';
const META_PATH = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/project_meta.json';
const OUT_PATH = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/lcsc_footprint_probe.json';

// Candidate LCSC codes from @bom-sim #6 + key alternatives / magnetics / terminals
const CANDIDATES = [
  // EMI & Surge
  'C3131', 'C3130', 'C8852', 'C122778', 'C2976783', 'C329299',
  'C2981467', 'C2974840', 'C332369', 'C5142780', 'C2984755',
  // CCM Boost PFC
  'C88567', 'C61746', 'C502878', 'C502881', 'C605122', 'C668509',
  // Half-Bridge LLC
  'C2969779',
  // SR & Output
  'C5191718', 'C841369', 'C145163', 'C2837371', 'C46550451', 'C185197',
  // Aux Flyback & Ctrl / Prot / Trim / Fan / Heatsink
  'C47920', 'C14022', 'C3008368', 'C23892', 'C60620', 'C49190465',
  'C5423', 'C5439719', 'C7466756',
];

const SEARCH_KEYWORDS = [
  'PQ3535',
  'PQ3220',
  'PQ3230',
  'EE16',
  'EE19',
  'WJ35C',
  'KF45',
  'XT60PW',
];

const PROBE_CODE = `
const codes = __CLI__.args.codes || [];
const keywords = __CLI__.args.keywords || [];
const byCode = {};

for (const c of codes) {
  try {
    const r = await eda.lib_Device.getByLcscIds(c);
    const dev = Array.isArray(r) ? r[0] : r;
    if (!dev) {
      byCode[c] = { found: false };
    } else {
      byCode[c] = {
        found: true,
        name: dev.name,
        libraryUuid: dev.libraryUuid,
        uuid: dev.uuid,
        symbolName: dev.symbolName || dev.symbol?.name || '',
        footprintName: dev.footprintName || dev.footprint?.name || '',
        manufacturer: dev.manufacturer || '',
        manufacturerId: dev.manufacturerId || '',
        lcscInventory: dev.lcscInventory ?? null,
        lcscPrice: dev.lcscPrice ?? null,
        rawKeys: Object.keys(dev),
      };
    }
  } catch (e) {
    byCode[c] = { found: false, error: String(e) };
  }
}

const byKeyword = {};
for (const kw of keywords) {
  try {
    if (eda.lib_Device.search) {
      const sr = await eda.lib_Device.search(kw, undefined, undefined, undefined, 5);
      byKeyword[kw] = Array.isArray(sr)
        ? sr.slice(0, 5).map((d) => ({
            name: d.name,
            lcsc: d.lcscId || d.supplierId || '',
            footprintName: d.footprintName || d.footprint?.name || '',
            symbolName: d.symbolName || d.symbol?.name || '',
            libraryUuid: d.libraryUuid,
          }))
        : sr;
    }
  } catch (e) {
    byKeyword[kw] = { error: String(e) };
  }
}

return { byCode, byKeyword };
`;

async function run() {
  let sessionId = '';
  if (fs.existsSync(META_PATH)) {
    const meta = JSON.parse(fs.readFileSync(META_PATH, 'utf8'));
    sessionId = meta.sessionId || '';
  }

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
    clientInfo: { name: 'psu_v1_probe', version: '1.0.0' },
  });
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');

  if (!sessionId) {
    const sl = await call('session.list');
    sessionId = sl.data?.[0]?.sessionId;
  }

  const tmpFile = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/scripts/_tmp_probe.js';
  fs.writeFileSync(tmpFile, PROBE_CODE, 'utf8');
  try {
    const res = await call('invoke', {
      session: sessionId,
      codeFile: tmpFile,
      args: { codes: CANDIDATES, keywords: SEARCH_KEYWORDS },
      timeout: 90000,
    });
    const out = res.data?.result ?? res.data;
    fs.writeFileSync(OUT_PATH, JSON.stringify(out, null, 2), 'utf8');
    console.log('Saved footprint probe to', OUT_PATH);
    const missing = Object.entries(out.byCode || {}).filter(([, v]) => !v.found).map(([k]) => k);
    console.log('Total probed:', CANDIDATES.length, '| Found:', CANDIDATES.length - missing.length, '| Missing:', missing);
  } finally {
    try { fs.unlinkSync(tmpFile); } catch {}
    child.stdin.end();
  }
}

run().catch((e) => {
  console.error(e);
  process.exit(1);
});
