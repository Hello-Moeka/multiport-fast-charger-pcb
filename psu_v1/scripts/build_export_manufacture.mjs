import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = 'e:\\OpenCode\\多口快充模块pcb设计\\psu_v1';
const CLI = path.join(ROOT, 'scripts', 'build_lceda_cli.mjs');
const OUT_DIR = path.join(ROOT, 'outputs');
const SESSION = process.env.LCEDA_SESSION || '8a2dea8f-f593-4ff2-9e44-14f6f40e7678';

fs.mkdirSync(OUT_DIR, { recursive: true });

// Remove stale 2-layer Gerber zip if present so outputs/ strictly reflects 4-layer Scheme A
const stale2L = path.join(OUT_DIR, 'Gerber_PSU_V1_850W_2L_1oz.zip');
if (fs.existsSync(stale2L)) {
  try { fs.unlinkSync(stale2L); } catch {}
}

function invokeCode(code) {
  const tmpCode = path.join(OUT_DIR, '_tmp_export_invoke.js');
  fs.writeFileSync(tmpCode, code, 'utf8');
  try {
    const raw = execFileSync('node', [CLI, 'call', 'invoke', `--session=${SESSION}`, `--codeFile=${tmpCode}`], {
      encoding: 'utf8',
      maxBuffer: 64 * 1024 * 1024,
    });
    const parsed = JSON.parse(raw);
    if (!parsed.ok) throw new Error(JSON.stringify(parsed));
    return parsed.data;
  } finally {
    try { fs.unlinkSync(tmpCode); } catch {}
  }
}

const exportRes = invokeCode(`
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await sleep(800);

async function blobToB64(f) {
  if (!f) return null;
  const ab = await f.arrayBuffer();
  const bytes = new Uint8Array(ab);
  let binary = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return { name: f.name || 'out.bin', size: bytes.length, b64: btoa(binary) };
}

const gerberFile = await eda.pcb_ManufactureData.getGerberFile('Gerber_PSU_V1_850W_4L');
const bomFile = await eda.pcb_ManufactureData.getBomFile('BOM_PSU_V1_850W_4L');
const cplFile = await eda.pcb_ManufactureData.getPickAndPlaceFile('PickAndPlace_PSU_V1_850W_4L');

const liveComps = {};
const MIL_TO_MM = 0.0254;
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const des = String(c.getState_Designator ? c.getState_Designator() : '').trim();
  if (!des) continue;
  liveComps[des] = {
    layer: c.getState_Layer ? c.getState_Layer() : 1,
    x_mm: Number((c.getState_X() * MIL_TO_MM).toFixed(3)),
    y_mm: Number((c.getState_Y() * MIL_TO_MM).toFixed(3)),
    rot: Math.round(c.getState_Rotation ? c.getState_Rotation() : 0) % 360,
  };
}

return {
  gerber: await blobToB64(gerberFile),
  bom: await blobToB64(bomFile),
  cpl: await blobToB64(cplFile),
  liveComps,
};
`);

const savedFiles = [];

if (exportRes.gerber?.b64) {
  const gPath = path.join(OUT_DIR, 'Gerber_PSU_V1_850W_4L.zip');
  fs.writeFileSync(gPath, Buffer.from(exportRes.gerber.b64, 'base64'));
  savedFiles.push({ file: gPath, bytes: exportRes.gerber.size });
}

if (exportRes.bom?.b64) {
  const ext = path.extname(exportRes.bom.name || '.csv') || '.csv';
  const rawBomPath = path.join(OUT_DIR, `BOM_PSU_V1_850W_EDA${ext}`);
  fs.writeFileSync(rawBomPath, Buffer.from(exportRes.bom.b64, 'base64'));
  savedFiles.push({ file: rawBomPath, bytes: exportRes.bom.size });
}

if (exportRes.cpl?.b64) {
  const ext = path.extname(exportRes.cpl.name || '.csv') || '.csv';
  const rawCplPath = path.join(OUT_DIR, `CPL_PickAndPlace_PSU_V1_850W_RAW${ext}`);
  fs.writeFileSync(rawCplPath, Buffer.from(exportRes.cpl.b64, 'base64'));
  savedFiles.push({ file: rawCplPath, bytes: exportRes.cpl.size });
}

// Generate clean UTF-8 CSV Production BOM & CPL synchronized with exact 150x100mm 4L PCB2 coordinates and J101/J401 DNP Wire-Solder annotations
const plan = exportRes.liveComps && Object.keys(exportRes.liveComps).length > 0
  ? exportRes.liveComps
  : JSON.parse(fs.readFileSync(path.join(ROOT, 'project', 'psu_v1_placement_plan.json'), 'utf8')).placements;
const masterBomLines = fs.readFileSync(path.join(ROOT, 'bom_psu_v1.csv'), 'utf8').trim().split(/\r?\n/);

const outBomLines = masterBomLines.map((ln, idx) => {
  if (idx === 0) return ln;
  if (ln.includes('J101') || ln.includes('WJ45C-A-9.5-03P')) {
    return ln.replace(/WJ45C-A-9\.5-03P/g, 'WIRE-SOLDER-AC-3P-D2.2-P4.8 (DNP - 直焊导线大孔焊盘，不采购端子)');
  }
  if (ln.includes('J401') || ln.includes('WJ45C-B-9.5-04P')) {
    return ln.replace(/WJ45C-B-9\.5-04P/g, 'WIRE-SOLDER-DC-4P-D3.0-P5.6 (DNP - 直焊导线大孔焊盘，不采购端子)');
  }
  return ln;
});
const cleanBomCsv = path.join(OUT_DIR, 'BOM_PSU_V1_850W_Production.csv');
fs.writeFileSync(cleanBomCsv, '\uFEFF' + outBomLines.join('\n') + '\n', 'utf8');
savedFiles.push({ file: cleanBomCsv, bytes: fs.statSync(cleanBomCsv).size });

const cplRows = ['Designator,Mid X(mm),Mid Y(mm),Layer,Rotation,Mount_Type,Assembly_Note'];
for (const [des, p] of Object.entries(plan).sort((a, b) => a[0].localeCompare(b[0]))) {
  const layStr = p.layer === 1 ? 'Top' : 'Bottom';
  const isDnpWire = des === 'J101' || des === 'J401';
  const mtype = isDnpWire ? 'DNP_WIRE_SOLDER' : (p.layer === 1 ? 'THT_Wave_or_Hand' : 'SMD_Bottom_Reflow_or_Hand');
  const note = des === 'J101'
    ? 'DNP - AC 220V Direct Wire-Solder Ø2.2/4.8mm (No Terminal)'
    : des === 'J401'
      ? 'DNP - DC 31.5V/27A Direct Wire-Solder Ø3.0/5.6mm (No Terminal)'
      : 'Populate';
  cplRows.push(`${des},${p.x_mm.toFixed(3)},${p.y_mm.toFixed(3)},${layStr},${p.rot},${mtype},"${note}"`);
}
const cleanCplCsv = path.join(OUT_DIR, 'CPL_PickAndPlace_PSU_V1_850W.csv');
fs.writeFileSync(cleanCplCsv, '\uFEFF' + cplRows.join('\n') + '\n', 'utf8');
savedFiles.push({ file: cleanCplCsv, bytes: fs.statSync(cleanCplCsv).size });

console.log(JSON.stringify({ ok: true, savedFiles }, null, 2));
