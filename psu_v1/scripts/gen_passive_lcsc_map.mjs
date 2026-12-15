import { spawn } from 'node:child_process';
import fs from 'node:fs';

const LCEDA_EXE = 'C:\\Program Files\\lceda-pro\\lceda-pro.exe';
const OUT_PATH = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/project/passive_lcsc_map.json';

// Probe well-known UniOhm / Yageo / Samsung / FH basic LCSC part numbers + search 91V Zener & 25V radial caps & 0805 LEDs
const PROBE_CODES = [
  // Common 0805 resistors from v2 & JLCPCB basic library
  'C84376', 'C114566', 'C114563', 'C114572', 'C273994', 'C17414', 'C17513', 'C17407', 'C17377',
  'C17630', 'C17526', 'C17477', 'C17520', 'C17395', 'C17437', 'C17421', 'C17561', 'C17673',
  // Common 0805 / 1206 caps from v2 & JLCPCB basic library
  'C49678', 'C28323', 'C17024', 'C107116', 'C62768', 'C107146', 'C107149', 'C113831', 'C6112656', 'C2168048',
  // 2.54mm connectors & LEDs
  'C131337', 'C2297', 'C2286', 'C84256', 'C84257',
];

const QUERIES = [
  'BZT52C91',
  '91V SOD-123',
  '82V SOD-123',
  '75V SOD-123',
  '0805 绿 LED',
  '0805 红 LED',
  'B2B-XH-A',
  'B4B-XH-A',
  '100uF 25V 6.3',
  '470uF 25V 8x12',
  '1uF 630V',
  '2.2nF 1000V 1206',
  '2.2nF 200V 1206',
  '10R 1206 1%',
];

const SCRIPT = `
const codes = __CLI__.args.codes || [];
const queries = __CLI__.args.queries || [];
const foundCodes = {};
for (const c of codes) {
  const r = await eda.lib_Device.getByLcscIds(c).catch(() => null);
  const dev = Array.isArray(r) ? r[0] : r;
  if (dev) {
    foundCodes[c] = {
      name: dev.name,
      val: dev.otherProperty?.Value || '',
      pkg: dev.otherProperty?.['Supplier Footprint'] || '',
      model3d: dev.otherProperty?.['3D Model Title'] || '',
    };
  }
}
const qHits = {};
for (const q of queries) {
  const sr = await eda.lib_Device.search(q, undefined, undefined, undefined, 6).catch(() => []);
  qHits[q] = (sr || []).slice(0, 6).map((d) => ({
    name: d.name,
    lcsc: d.otherProperty?.['Supplier Part'] || '',
    val: d.otherProperty?.Value || '',
    pkg: d.otherProperty?.['Supplier Footprint'] || '',
    model3d: d.otherProperty?.['3D Model Title'] || '',
  }));
}
return { foundCodes, qHits };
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
        const m = JSON.parse(line);
        const cb = pending.get(m.id);
        if (cb) { pending.delete(m.id); cb(m); }
      } catch {}
    }
  });
  const rpc = (method, params) => new Promise((resolve, reject) => {
    const id = nextId++;
    pending.set(id, (m) => (m.error ? reject(new Error(JSON.stringify(m.error))) : resolve(m.result)));
    child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
  });
  const call = async (p, input = {}) => {
    const r = await rpc('tools/call', { name: 'lceda-pro.call', arguments: { path: p, input } });
    return JSON.parse(r.content[0].text);
  };
  await rpc('initialize', { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'passive_probe', version: '1.0' } });
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');
  const sl = await call('session.list');
  const mainSess = (sl.data || []).find((s) => s.status === 'alive' && s.origin === 'user') || sl.data?.[0];
  const tmp = 'e:/OpenCode/多口快充模块pcb设计/psu_v1/scripts/_tmp_passives.js';
  fs.writeFileSync(tmp, SCRIPT, 'utf8');
  try {
    const res = await call('invoke', { session: mainSess.sessionId, codeFile: tmp, args: { codes: PROBE_CODES, queries: QUERIES }, timeout: 60000 });
    fs.writeFileSync(OUT_PATH, JSON.stringify(res.data?.result ?? res.data, null, 2), 'utf8');
    console.log('Saved passive map:', Object.keys((res.data?.result ?? res.data).foundCodes || {}).length, 'verified codes');
  } finally {
    try { fs.unlinkSync(tmp); } catch {}
    child.stdin.end();
  }
}
run().catch((e) => { console.error(e); process.exit(1); });
