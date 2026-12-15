import { spawn } from 'node:child_process';
import fs from 'node:fs';

const LCEDA_EXE = 'C:\\Program Files\\lceda-pro\\lceda-pro.exe';
const META_PATH = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/project_meta.json';
const OUT_PATH = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/lcsc_exact_dims_and_alts.json';

const CHECK_CODES = [
  // Newly proposed in #9
  'C47325514', 'C1582964', 'C72690', 'C6793822', 'C2839620',
  'C36138', 'C5204901', 'C341726', 'C2687415',
  'C79882', 'C2964893', 'C48084', 'C83686',
  'C4944118', 'C19270875', 'C77102', 'C5378684', 'C15127',
  // Previously verified core parts whose exact footprint dims we want
  'C3131', 'C8852', 'C2976783', 'C2981467', 'C2974840', 'C5142780', 'C2984755',
  'C88567', 'C502878', 'C502881', 'C2969779', 'C5191718', 'C46550451',
  'C3008368', 'C23892', 'C5423', 'C7466756',
  // Terminal & EE19 / PQ candidates found earlier
  'C601208', 'C601211', 'C8426', 'C55199154', 'C9900292356', 'C9900304480',
];

const SEARCH_QUERIES = [
  // 1. 650V SiC Diode TO-220-2 (since C605122 was missing)
  'FFSP0865',
  'FFSP1065',
  'C3D08065',
  'C3D10065',
  'G3S06508',
  'G3S06510',
  'SCS208',
  'CI10S65',
  // 2. Aux Flyback DIP-8 IC (since C47920 was missing)
  'VIPER22A',
  'TNY280PN',
  'TNY279PN',
  'DK124',
  // 3. 1000uF 50V Electrolytic THT (since C185197 was missing)
  '1000uF 50V 12.5',
  '1000uF 50V',
  // 4. 33nF 1000V MMKP82 / CBB81 Resonant Cap (#9 requested)
  'MMKP82 333',
  '33nF 1000V',
  'CBB81 333 1000V',
  // 5. 10k NTC 3950 (since C5439719 was missing)
  'MF52 10K 3950',
  '103AT',
  'NTC 10K 0805',
  // 6. PQ3535 / PQ35 / PFC Magnetics / High-current 30A terminals
  'PQ35',
  'PQ-35',
  'T106-26',
  'WJ45',
  'DG126',
  'KF850',
];

const PROBE_SCRIPT = `
const codes = __CLI__.args.codes || [];
const queries = __CLI__.args.queries || [];

const codeResults = {};
for (const c of codes) {
  try {
    const r = await eda.lib_Device.getByLcscIds(c);
    const dev = Array.isArray(r) ? r[0] : r;
    if (!dev) {
      codeResults[c] = { found: false };
    } else {
      codeResults[c] = {
        found: true,
        name: dev.name,
        footprintTitle: dev.footprint?.displayTitle || dev.footprint?.title || dev.footprintName || '',
        symbolTitle: dev.symbol?.displayTitle || dev.symbol?.title || dev.symbolName || '',
        footprintUuid: dev.footprintUuid || dev.footprint?.uuid || '',
        symbolUuid: dev.symbolUuid || dev.symbol?.uuid || '',
        libraryUuid: dev.libraryUuid,
        otherProperty: dev.otherProperty || {},
      };
    }
  } catch (e) {
    codeResults[c] = { found: false, error: String(e) };
  }
}

const searchResults = {};
for (const q of queries) {
  try {
    const sr = await eda.lib_Device.search(q, undefined, undefined, undefined, 8);
    searchResults[q] = Array.isArray(sr)
      ? sr.slice(0, 8).map((d) => ({
          name: d.name,
          lcsc: d.otherProperty?.['Supplier Part'] || d.lcscId || d.supplierId || '',
          footprint: d.footprint?.displayTitle || d.footprint?.title || d.footprintName || '',
          symbol: d.symbol?.displayTitle || d.symbol?.title || d.symbolName || '',
          package: d.otherProperty?.Package || '',
          manufacturer: d.otherProperty?.Manufacturer || '',
          mpn: d.otherProperty?.['Manufacturer Part'] || '',
        }))
      : sr;
  } catch (e) {
    searchResults[q] = { error: String(e) };
  }
}

return { codeResults, searchResults };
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
    clientInfo: { name: 'psu_v1_exact_dims', version: '1.0.0' },
  });
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');

  // Prefer user alive session (instant response) or psu_v1 session
  const sl = await call('session.list');
  const alive = (sl.data || []).find((s) => s.status === 'alive');
  if (!alive) throw new Error('No alive session found');

  const tmpFile = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/scripts/_tmp_exact_probe.js';
  fs.writeFileSync(tmpFile, PROBE_SCRIPT, 'utf8');
  try {
    const res = await call('invoke', {
      session: alive.sessionId,
      codeFile: tmpFile,
      args: { codes: CHECK_CODES, queries: SEARCH_QUERIES },
      timeout: 90000,
    });
    const out = res.data?.result ?? res.data;
    fs.writeFileSync(OUT_PATH, JSON.stringify(out, null, 2), 'utf8');
    const missing = Object.entries(out.codeResults || {}).filter(([, v]) => !v.found).map(([k]) => k);
    console.log('Saved to', OUT_PATH);
    console.log('Checked codes:', CHECK_CODES.length, '| Missing:', missing);
  } finally {
    try { fs.unlinkSync(tmpFile); } catch {}
    child.stdin.end();
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
