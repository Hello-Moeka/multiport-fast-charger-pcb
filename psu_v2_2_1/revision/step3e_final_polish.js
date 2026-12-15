// Batch 3E Final Polish:
// 1) LLC_BOOT pure-L2 route shifted south-west >=2.0mm from LLC_LINE PGND
// 2) Add 3 L15_INNER1 PGND anti-pad keepout REGIONs around R601.1, R601.2, D202.2 (>=2.25mm clearance)
// 3) Remove colliding L6 FILL a6cbe8726ff035dd [121.22, 46.85, 123.83, 49.46] (leaves 43.94mm2 >=35mm2 & >=0.632mm from all nets)
// 4) Reroute AUX_SEC_12V (114.75,24.00)->(114.75,8.50) onto L16_INNER2 (preserves VOUT_31V5 >=12.7mm & SGND >=6.84mm)
// 5) Rebuild all 4 copper layers [1, 15, 16, 2], verify DRC=0 & ratlines=0, save & close tab
const MM_TO_MIL = 39.37007874015748;
const m = (v) => Math.round(v * MM_TO_MIL * 1000) / 1000;

function makeCircleMilFlat(cxMm, cyMm, rMm, segs = 32) {
  const pts = [];
  for (let i = 0; i < segs; i++) {
    const a = (2 * Math.PI * i) / segs;
    const x = m(cxMm + rMm * Math.cos(a));
    const y = m(cyMm + rMm * Math.sin(a));
    if (i === 0) {
      pts.push(x, y, 'L');
    } else {
      pts.push(x, y);
    }
  }
  pts.push(pts[0], pts[1]);
  return pts;
}

const tabId = await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await new Promise((r) => setTimeout(r, 1600));

const log = {
  linesDeleted: null,
  fillsDeleted: [],
  keepoutsCreated: 0,
  viaCreated: false,
  linesCreated: 0,
  rebuiltGroups: 0,
  drcGroups: null,
  ratTotal: null,
  saved: false,
  closed: false,
};

// 1 & 4a. Delete current LLC_BOOT tail lines & L1 north AUX_SEC_12V lines
const DEL_LINE_IDS = [
  'b074cf8347e7d916', 'e1717e54ef38e2c2', '0bf86937d0e05123',
  '06c6364fc11bf70a', '9cd186bde186848d', '1d56ba61e09845ff',
];
log.linesDeleted = await eda.pcb_PrimitiveLine.delete(DEL_LINE_IDS);

// 3. Delete L6 FILL a6cbe8726ff035dd (0.46mm from OVP_SCR_PB on L2)
const allFills = await eda.pcb_PrimitiveFill.getAll(6);
const fillDel = [];
for (const f of allFills || []) {
  const fid = f.getState_PrimitiveId ? f.getState_PrimitiveId() : f.primitiveId;
  if (fid === 'a6cbe8726ff035dd') {
    fillDel.push(fid);
  }
}
if (fillDel.length === 0) {
  for (const f of allFills || []) {
    const fid = f.getState_PrimitiveId ? f.getState_PrimitiveId() : f.primitiveId;
    const s = JSON.stringify(f);
    if (s.includes('4772.357') || s.includes('1844.614')) fillDel.push(fid);
  }
}
if (fillDel.length) {
  await eda.pcb_PrimitiveFill.delete(fillDel);
  log.fillsDeleted = fillDel;
}

// 1b. Create shifted pure-L2 LLC_BOOT route (>=2.08mm from LLC_LINE PGND)
const NEW_LINES = [
  { net: 'LLC_BOOT', lay: 2, x1: 62.01, y1: 25.00, x2: 62.36, y2: 24.65, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 62.36, y1: 24.65, x2: 63.70, y2: 24.65, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 63.70, y1: 24.65, x2: 65.15, y2: 23.20, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 65.15, y1: 23.20, x2: 67.01, y2: 23.20, w: 0.17 },
  // 4b. Route AUX_SEC_12V (114.75,24.00)->(114.75,8.50) on L16_INNER2 + L2 stub to (115.94,8.85)
  { net: 'AUX_SEC_12V', lay: 16, x1: 114.75, y1: 24.00, x2: 114.75, y2: 8.50, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 2, x1: 114.75, y1: 8.50, x2: 115.10, y2: 8.85, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 2, x1: 115.10, y1: 8.85, x2: 115.94, y2: 8.85, w: 0.25 },
];
await eda.pcb_PrimitiveVia.create('AUX_SEC_12V', m(114.75), m(8.50), m(0.25), m(0.55));
log.viaCreated = true;

for (const tr of NEW_LINES) {
  await eda.pcb_PrimitiveLine.create(tr.net, tr.lay, m(tr.x1), m(tr.y1), m(tr.x2), m(tr.y2), m(tr.w));
  log.linesCreated += 1;
}

// 2. Add L15_INNER1 PGND antipad keepouts around R601.1, R601.2, D202.2
const L15_KEEPOUTS = [
  { name: 'KO_L15_R601_1', cx: 94.21, cy: 67.50, r: 3.45 },
  { name: 'KO_L15_R601_2', cx: 99.29, cy: 67.50, r: 3.45 },
  { name: 'KO_L15_D202_2', cx: 63.15, cy: 22.86, r: 3.60 },
];
for (const ko of L15_KEEPOUTS) {
  const kmp = eda.pcb_MathPolygon.createPolygon(makeCircleMilFlat(ko.cx, ko.cy, ko.r, 32));
  await eda.pcb_PrimitiveRegion.create(15, kmp, [6, 7], ko.name, 0, false);
  log.keepoutsCreated += 1;
}

// 5. Rebuild all 4 copper layers, check DRC & ratlines, save & close tab
const rebuilt = await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer([1, 15, 16, 2]);
log.rebuiltGroups = Array.isArray(rebuilt) ? rebuilt.length : 0;
const drc = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
log.drcGroups = drc ? drc.groups : null;
const rats = await eda.pcb_Document.getRatlines({ limit: 50 });
log.ratTotal = rats ? rats.total : null;
log.saved = await eda.pcb_Document.save();
try {
  await eda.dmt_EditorControl.closeDocument(tabId);
  log.closed = true;
} catch (e) {
  log.closed = String(e);
}
return log;
