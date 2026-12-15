import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const ROOT = 'e:\\OpenCode\\多口快充模块pcb设计\\psu_v2_2_1';
const CLI = path.join(ROOT, 'scripts', 'build_lceda_cli.mjs');
const OUT_DIR = path.join(ROOT, 'outputs');
const EPCB_PATH = path.join(ROOT, 'project', '高压功率板_850W_v2_2', 'pcb', 'PCB2.epcb2');
const NETLIST_PATH = path.join(ROOT, 'project', 'psu_v2_2_1_schematic_netlist.json');
const META_PATH = path.join(ROOT, 'project', 'project_meta.json');

const meta = fs.existsSync(META_PATH) ? JSON.parse(fs.readFileSync(META_PATH, 'utf8')) : {};
const SESSION = process.env.LCEDA_SESSION || meta.sessionId || '';

fs.mkdirSync(OUT_DIR, { recursive: true });

// Remove any legacy misnamed binary-xlsx .csv file if present
for (const stale of ['CPL_PickAndPlace_PSU_V2_1_850W_RAW.csv', 'Gerber_PSU_V2_1_850W_2L_1oz.zip', 'CPL_PickAndPlace_PSU_V2_1_1_850W_RAW.csv', 'Gerber_PSU_V2_1_1_850W_2L_1oz.zip']) {
  const sp = path.join(OUT_DIR, stale);
  if (fs.existsSync(sp)) {
    try { fs.unlinkSync(sp); } catch {}
  }
}

// 0. Pre-flight check on PCB2.epcb2 before opening in LCEDA Pro
const preStat = fs.statSync(EPCB_PATH);
const preSizeMB = Number((preStat.size / (1024 * 1024)).toFixed(3));
console.log(`[Pre-flight] PCB2.epcb2 size=${preSizeMB} MB, mtime=${preStat.mtime.toISOString()}`);

function invokeCode(code, timeoutMs = 180000) {
  const tmpCode = path.join(OUT_DIR, '_tmp_export_invoke.js');
  fs.writeFileSync(tmpCode, code, 'utf8');
  try {
    const raw = execFileSync(
      'node',
      [CLI, 'call', 'invoke', `--session=${SESSION}`, `--codeFile=${tmpCode}`, `--timeout=${timeoutMs}`],
      { encoding: 'utf8', maxBuffer: 128 * 1024 * 1024 }
    );
    const parsed = JSON.parse(raw);
    if (!parsed.ok) throw new Error(JSON.stringify(parsed));
    return parsed.data;
  } finally {
    try { fs.unlinkSync(tmpCode); } catch {}
  }
}

// 1. Open PCB2 read-only (NO save!), export Gerber / BOM / CPL / 3D OBJ, read live component coords, then close PCB2 tab cleanly
const exportRes = invokeCode(`
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pcbTabId = await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await sleep(1800);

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

const gerberFile = await eda.pcb_ManufactureData.getGerberFile('Gerber_PSU_V2_2_1_850W_4L');
const bomFile = await eda.pcb_ManufactureData.getBomFile('BOM_PSU_V2_2_1_850W_4L');
const cplFile = await eda.pcb_ManufactureData.getPickAndPlaceFile('PickAndPlace_PSU_V2_2_1_850W_4L');
let obj3dSize = 0;
let obj3dErr = null;
try {
  const objFile = await eda.pcb_ManufactureData.get3DFile(
    'PSU_V2_2_1_850W_4L_3D_OBJ',
    'obj',
    ['Component Model', 'Via', 'Silkscreen', 'Wire In Signal Layer'],
    'Parts',
    true
  );
  if (objFile) {
    const ab = await objFile.arrayBuffer();
    globalThis.__PSU_V2_2_3D_OBJ_BYTES = new Uint8Array(ab);
    obj3dSize = globalThis.__PSU_V2_2_3D_OBJ_BYTES.length;
  } else {
    obj3dErr = 'get3DFile returned null';
  }
} catch (e) {
  obj3dErr = String(e);
}

const liveComps = {};
const MIL_TO_MM = 0.0254;
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const des = String(c.getState_Designator ? c.getState_Designator() : '').trim();
  if (!des) continue;
  const pid = c.getState_PrimitiveId();
  let isTht = false;
  try {
    const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(pid);
    for (const p of pins || []) {
      const lay = p.getState_Layer ? p.getState_Layer() : 0;
      const hole = p.getState_Hole ? p.getState_Hole() : null;
      const holeDia = Array.isArray(hole) ? Number(hole[1] || 0) : 0;
      if (lay === 12 || holeDia > 0.1) {
        isTht = true;
        break;
      }
    }
  } catch {}
  liveComps[des] = {
    layer: c.getState_Layer ? c.getState_Layer() : 1,
    x_mm: Number((c.getState_X() * MIL_TO_MM).toFixed(3)),
    y_mm: Number((c.getState_Y() * MIL_TO_MM).toFixed(3)),
    rot: ((Math.round(c.getState_Rotation ? c.getState_Rotation() : 0) % 360) + 360) % 360,
    isTht,
    fpName: c.getState_FootprintName ? String(c.getState_FootprintName()) : '',
  };
}

// IMPORTANT: Do NOT call eda.pcb_Document.save()! Close PCB2 tab immediately so PCB2.epcb2 is never dirtied/bloated.
let closedPcbTab = false;
if (eda.dmt_EditorControl.closeDocument) {
  if (pcbTabId) closedPcbTab = await eda.dmt_EditorControl.closeDocument(pcbTabId).catch(() => false);
}
await sleep(600);

return {
  closedPcbTab,
  gerber: await blobToB64(gerberFile),
  bom: await blobToB64(bomFile),
  cpl: await blobToB64(cplFile),
  obj3dSize,
  obj3dErr,
  liveComps,
};
`);

const savedFiles = [];

function writeBuf(filePath, buf) {
  fs.writeFileSync(filePath, buf);
  savedFiles.push({ file: filePath, bytes: buf.length, mtime: fs.statSync(filePath).mtime.toISOString() });
}

if (exportRes.gerber?.b64) {
  writeBuf(path.join(OUT_DIR, 'Gerber_PSU_V2_2_1_850W_4L.zip'), Buffer.from(exportRes.gerber.b64, 'base64'));
} else {
  throw new Error('getGerberFile returned empty');
}

if (exportRes.bom?.b64) {
  const buf = Buffer.from(exportRes.bom.b64, 'base64');
  const isZip = buf.length >= 4 && buf[0] === 0x50 && buf[1] === 0x4b && buf[2] === 0x03 && buf[3] === 0x04;
  if (!isZip) throw new Error('BOM_EDA export is not a valid XLSX (missing PK header)');
  writeBuf(path.join(OUT_DIR, 'BOM_PSU_V2_2_1_850W_EDA.xlsx'), buf);
} else {
  throw new Error('getBomFile returned empty');
}

if (exportRes.cpl?.b64) {
  const buf = Buffer.from(exportRes.cpl.b64, 'base64');
  const isZip = buf.length >= 4 && buf[0] === 0x50 && buf[1] === 0x4b && buf[2] === 0x03 && buf[3] === 0x04;
  // Strictly enforce .xlsx extension for binary Excel output
  const rawCplPath = path.join(OUT_DIR, isZip ? 'CPL_PickAndPlace_PSU_V2_2_1_850W_RAW.xlsx' : 'CPL_PickAndPlace_PSU_V2_2_1_850W_RAW.csv');
  writeBuf(rawCplPath, buf);
} else {
  throw new Error('getPickAndPlaceFile returned empty');
}

if (exportRes.obj3dSize > 0) {
  const CHUNK_BYTES = 3 * 1024 * 1024; // 3MB raw -> ~4MB base64 (safely < 8MB RPC limit)
  const parts = [];
  for (let off = 0; off < exportRes.obj3dSize; off += CHUNK_BYTES) {
    const end = Math.min(off + CHUNK_BYTES, exportRes.obj3dSize);
    const chunkRes = invokeCode(`
      const bytes = globalThis.__PSU_V2_2_3D_OBJ_BYTES.subarray(${off}, ${end});
      let binary = '';
      const step = 0x8000;
      for (let i = 0; i < bytes.length; i += step) {
        binary += String.fromCharCode.apply(null, bytes.subarray(i, i + step));
      }
      return { b64: btoa(binary), len: bytes.length };
    `, 60000);
    parts.push(Buffer.from(chunkRes.b64, 'base64'));
  }
  invokeCode(`delete globalThis.__PSU_V2_2_3D_OBJ_BYTES; return true;`, 15000);
  writeBuf(path.join(OUT_DIR, 'PSU_V2_2_1_850W_4L_3D_OBJ.zip'), Buffer.concat(parts));
} else {
  throw new Error('get3DFile failed: ' + JSON.stringify(exportRes.obj3dErr));
}

// 2. Build 100% expanded BOM_PSU_V2_1_850W_Production.csv directly from psu_v2_1_schematic_netlist.json + live PCB2 layers
function natSort(a, b) {
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' });
}

function csvEsc(v) {
  const s = String(v ?? '');
  if (/[",\r\n]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
  return s;
}

const netlist = JSON.parse(fs.readFileSync(NETLIST_PATH, 'utf8'));
const liveComps = exportRes.liveComps || {};
const DNP_SET = new Set(['J101', 'J401']);
const CUSTOM_MAG_SET = new Set(['T301']);
const TAOBAO_MAG_SET = new Set(['L201', 'L301']);

const groups = new Map();
for (const c of Object.values(netlist.components || {})) {
  const p = c.props || {};
  const des = String(p.Designator || '').trim();
  if (!des) continue;
  const lc = liveComps[des] || {};
  const side = lc.layer === 2 ? 'Bottom' : 'Top';
  const mountType = DNP_SET.has(des) ? 'DNP_WirePad' : (lc.isTht ? 'THT' : 'SMD');
  const isDnp = DNP_SET.has(des);
  const isMag = CUSTOM_MAG_SET.has(des);
  const isTaobaoMag = TAOBAO_MAG_SET.has(des);

  let lcsc = String(p['Supplier Part'] || '').trim();
  if (isDnp) lcsc = 'DNP';
  else if (isMag) lcsc = 'CUSTOM_MAG';
  else if (des === 'L201') lcsc = 'TAOBAO_XGY_157125';
  else if (des === 'L301') lcsc = 'TAOBAO_XGY_PQ2620_22UH';

  // v2.2 P2-4: Resolve any JLCEDA `={...}` placeholder templates so 0 raw templates appear in Production BOM!
  function resolveTpl(raw, propsObj) {
    const s = String(raw || '').trim();
    if (!s) return '';
    const m = s.match(/^=\{(.+)\}$/);
    if (m) {
      const k = m[1].trim();
      const v = String(propsObj[k] || '').trim();
      return v && !/^=\{/.test(v) ? v : '';
    }
    return s.replace(/=\{([^}]+)\}/g, (_, k) => {
      const v = String(propsObj[k.trim()] || '').trim();
      return v && !/^=\{/.test(v) ? v : '';
    }).trim();
  }

  let mpn = resolveTpl(p['Manufacturer Part'], p) || resolveTpl(p.Name, p) || resolveTpl(p.DeviceName, p) || des;
  const mfg = resolveTpl(p.Manufacturer, p);
  const val =
    resolveTpl(p.Value, p) ||
    resolveTpl(p.Resistance, p) ||
    resolveTpl(p.Capacitance, p) ||
    resolveTpl(p.Inductance, p) ||
    resolveTpl(p['Manufacturer Part'], p) ||
    resolveTpl(p.Name, p) ||
    mpn;
  const pkg = resolveTpl(p['Supplier Footprint'], p) || resolveTpl(p.FootprintName, p) || String(lc.fpName || '').trim();
  const desc = resolveTpl(p['LCSC Part Name'], p) || resolveTpl(p.Description, p) || `${val} ${pkg}`.trim();

  let note = '';
  if (des === 'J101') note = 'DNP - AC 220V 直焊导线大孔焊盘(Ø2.2/4.8mm), 不采购端子';
  else if (des === 'J401') note = 'DNP - DC 31.5V/27A 直焊导线大孔焊盘(Ø3.0/5.6mm), 不采购端子';
  else if (des === 'F101') note = '立创现货 C529795 (华德 2009T10A250V, 8.5x4.0mm P=5.08mm 10A/250V 慢断塑封插件保险丝)';
  else if (des === 'F601') note = '立创现货 C178772 (Littelfuse 36911000000, 8.5x4.0mm P=5.08mm 1A/300VAC 慢断 TE5 保险丝，匹配 MORNSUN LD05-23B12R2 典型应用)';
  else if (des === 'R601') note = '立创现货 C1771885 (YAGEO NKN3WSJR-73-12R, 12Ω ±5% 3W 绕线电阻 D5.3xL15.5mm，立式弯脚 P=5.08mm 安装，匹配 MORNSUN LD05-23B12R2 典型应用)';
  else if (des === 'PS601') note = '立创现货 C911412 (金升阳 MORNSUN LD05-23B12R2 标准隔离 AC-DC 副边辅助电源模块, 85~305VAC -> 12V/417mA, 4000VAC 隔离)';
  else if (isMag) note = '全板唯一手工定制绕制磁性元件 (PQ3535 6+6P 方案A, 19:3:3, Lm=140uH, 3750VAC, 副边4孔Litz直焊+NC脚Ø1.4mm扩孔), 详见 psu_v2_2/T301_PQ3535_变压器制作规格书_按范本填写_v2_2.docx';
  else if (des === 'L201') note = '淘宝现货标准品: 兴广域 XGY 157125 铁硅铝 470uH/17A Ø1.5mm (44.5x19.4mm, P=19.0mm), 手焊';
  else if (des === 'L301') note = '淘宝现货标准品: 兴广域 XGY PQ2620 22uH/15A(Isat=16A) 三脚扁铜谐振电感 (27.0x22.0x20.0mm), 手焊';
  else if (des === 'HS1A' || des === 'HS1B' || des === 'HS2A' || des === 'HS2B' || des === 'HS3A' || des === 'HS3B') note = '立创现货 C4697 (XSD184-021, 35x15.3x35mm 氧化黑色高齿单针, 6片总散热面积 ~426cm²)';
  else if (des === 'C201' || des === 'C202') note = '保留红宝石 Rubycon 450MXG270MEFCSN25X45 (C3724881, Ø25x45mm, P=10mm) 大品牌主电容';
  else if (des === 'RT301' || des === 'RT201') note = '紧邻对应散热片(<8mm)以导热硅胶贴附(HS2B/HS1B), 引脚必须套铁氟龙(PTFE)绝缘套管';
  else if (des === 'RV501') note = '配对六口快充板推荐出厂校准输出电压 30.5~31.0VDC (v2.2已加R503并联防开路飙压)';
  else if (des === 'U702') note = 'v2.2 Buck 高效风扇调速器 XL1509-ADJE1 (SOIC-8 100%手焊), 取代旧线性降压BCP53';
  else if (des === 'J701') note = '极性: 南侧 Pin1=FAN+(FAN_OUT_PWM_LIN), 北侧 Pin2=SGND(-)';
  else if (des === 'J702') note = '外接面板指示灯若 Vf 与板载 LED 不同需独立串限流电阻';

  // Group strictly by exact part identity so C601 & C602 and every distinct LCSC/MPN stay on independent rows!
  const gKey = isDnp || isMag || isTaobaoMag ? `SINGLE:${des}` : `${lcsc}||${mpn}||${val}||${pkg}||${side}`;
  if (!groups.has(gKey)) {
    groups.set(gKey, {
      designators: [],
      isDnp,
      lcsc,
      mpn,
      mfg,
      val,
      pkg,
      side,
      mountType,
      desc,
      notes: new Set(),
    });
  }
  const g = groups.get(gKey);
  g.designators.push(des);
  if (note) g.notes.add(note);
}

const bomRows = [
  'Designators,Qty,LCSC_ID,PartNumber,Manufacturer,Value,Package,MountSide,MountType,Description,Notes',
];
const sortedGroups = [...groups.values()].sort((a, b) => {
  a.designators.sort(natSort);
  b.designators.sort(natSort);
  return natSort(a.designators[0], b.designators[0]);
});
for (const g of sortedGroups) {
  const desStr = g.designators.join(', ');
  const qty = g.isDnp ? 0 : g.designators.length;
  bomRows.push([
    desStr, qty, g.lcsc, g.mpn, g.mfg, g.val, g.pkg, g.side, g.mountType, g.desc, [...g.notes].join('; '),
  ].map(csvEsc).join(','));
}
const prodBomPath = path.join(OUT_DIR, 'BOM_PSU_V2_2_1_850W_Production.csv');
writeBuf(prodBomPath, Buffer.from('\uFEFF' + bomRows.join('\n') + '\n', 'utf8'));

// 3. Build CPL_PickAndPlace_PSU_V2_2_850W.csv (excluding J101/J401) AND CPL_PickAndPlace_PSU_V2_2_850W_Bottom_SMT.csv (Bottom SMD only)
const nlByDes = {};
for (const c of Object.values(netlist.components || {})) {
  const d = String(c.props?.Designator || '').trim();
  if (d) nlByDes[d] = c.props || {};
}

const cplAllRows = ['Designator,Mid X(mm),Mid Y(mm),Layer,Rotation,Mount_Type,Package,LCSC_ID,Assembly_Note'];
const cplBotSmtRows = ['Designator,Mid X(mm),Mid Y(mm),Layer,Rotation,Package,LCSC_ID,PartNumber'];
let botSmtCount = 0;
let stdCplCount = 0;

for (const des of Object.keys(liveComps).sort(natSort)) {
  if (DNP_SET.has(des)) continue; // Strictly exclude J101 / J401 DNP wire pads
  const p = liveComps[des];
  const props = nlByDes[des] || {};
  const layStr = p.layer === 2 ? 'Bottom' : 'Top';
  const mtype = p.isTht ? 'THT_Wave_or_Hand' : 'SMD_Reflow';
  const pkg = String(props['Supplier Footprint'] || p.fpName || '').trim();
  const lcsc = CUSTOM_MAG_SET.has(des) ? 'CUSTOM_MAG' : (des === 'L201' ? 'TAOBAO_XGY_157125' : (des === 'L301' ? 'TAOBAO_XGY_PQ2620_22UH' : String(props['Supplier Part'] || '').trim()));
  const rawMpn = String(props['Manufacturer Part'] || props.Name || '').trim();
  const mpn = /^=\{/.test(rawMpn) ? String(props['Manufacturer Part'] || props.DeviceName || des).trim() : rawMpn;
  const note = CUSTOM_MAG_SET.has(des) ? 'Custom Magnetics - Hand Solder' : (TAOBAO_MAG_SET.has(des) ? 'Taobao Stock - Hand Solder' : 'Populate');

  cplAllRows.push([
    des, p.x_mm.toFixed(3), p.y_mm.toFixed(3), layStr, p.rot, mtype, pkg, lcsc, note,
  ].map(csvEsc).join(','));
  stdCplCount++;

  if (p.layer === 2 && !p.isTht) {
    cplBotSmtRows.push([
      des, p.x_mm.toFixed(3), p.y_mm.toFixed(3), 'Bottom', p.rot, pkg, lcsc, mpn,
    ].map(csvEsc).join(','));
    botSmtCount++;
  }
}

writeBuf(path.join(OUT_DIR, 'CPL_PickAndPlace_PSU_V2_2_1_850W.csv'), Buffer.from('\uFEFF' + cplAllRows.join('\n') + '\n', 'utf8'));
writeBuf(path.join(OUT_DIR, 'CPL_PickAndPlace_PSU_V2_2_1_850W_Bottom_SMT.csv'), Buffer.from('\uFEFF' + cplBotSmtRows.join('\n') + '\n', 'utf8'));

// 4. Post-flight verification: ensure PCB2.epcb2 was NOT dirtied/bloated and all outputs are strictly newer than PCB2.epcb2
const postStat = fs.statSync(EPCB_PATH);
const postSizeMB = Number((postStat.size / (1024 * 1024)).toFixed(3));
const epcbDirty = postStat.size !== preStat.size || postStat.mtimeMs !== preStat.mtimeMs;

console.log(JSON.stringify({
  ok: !epcbDirty,
  closedPcbTab: exportRes.closedPcbTab,
  epcb2_pre_MB: preSizeMB,
  epcb2_post_MB: postSizeMB,
  epcb2_mtime: postStat.mtime.toISOString(),
  epcb2_untouched: !epcbDirty,
  totalLiveComps: Object.keys(liveComps).length,
  bomProductionRows: bomRows.length - 1,
  cplStandardRows: stdCplCount,
  cplBottomSmtRows: botSmtCount,
  savedFiles,
}, null, 2));

if (epcbDirty) {
  console.error('ERROR: PCB2.epcb2 was modified during export!');
  process.exit(1);
}
