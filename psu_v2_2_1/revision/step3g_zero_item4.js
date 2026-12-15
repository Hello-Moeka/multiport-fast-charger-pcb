// Batch 3G: Zero out final 2 micro-items in item_4:
// A) Add circular keepout REGION KO_L16_PGND_95 (r=2.45mm @ 95.00, 61.50 on L16) so VIA(PGND) -> L16 V_PFC_400V >= 2.15mm
// B) Delete residual L1 AUX_SEC_12V lines (06c6364fc11bf70a, 9cd186bde186848d) & verify 0 left on L1 in [23.9..49.1]
const MM_TO_MIL = 39.37007874015748;
const m = (v) => Math.round(v * MM_TO_MIL * 1000) / 1000;

function makeCircleMilFlat(cxMm, cyMm, rMm, segs = 32) {
  const pts = [];
  for (let i = 0; i < segs; i++) {
    const a = (2 * Math.PI * i) / segs;
    const x = m(cxMm + rMm * Math.cos(a));
    const y = m(cyMm + rMm * Math.sin(a));
    if (i === 0) pts.push(x, y, 'L');
    else pts.push(x, y);
  }
  pts.push(pts[0], pts[1]);
  return pts;
}

const tabId = await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await new Promise((r) => setTimeout(r, 1600));

const log = {
  matchedL1AuxIds: [],
  linesDeletedRes: null,
  remainingL1AuxInBand: [],
  keepoutCreated: false,
  rebuiltGroups: 0,
  drcGroups: null,
  ratTotal: null,
  saved: false,
  closed: false,
};

// Micro-item B: find & delete residual L1 AUX_SEC_12V lines in y=[23.9..49.2], x=[114..121]
const l1Lines = await eda.pcb_PrimitiveLine.getAll(1);
const idsToDel = new Set(['06c6364fc11bf70a', '9cd186bde186848d']);
for (const ln of l1Lines || []) {
  const id = ln.getState_PrimitiveId ? ln.getState_PrimitiveId() : ln.primitiveId;
  const net = ln.getState_Net ? String(ln.getState_Net() || '') : '';
  const sy = (ln.getState_StartY ? ln.getState_StartY() : 0) / MM_TO_MIL;
  const ey = (ln.getState_EndY ? ln.getState_EndY() : 0) / MM_TO_MIL;
  const sx = (ln.getState_StartX ? ln.getState_StartX() : 0) / MM_TO_MIL;
  const ex = (ln.getState_EndX ? ln.getState_EndX() : 0) / MM_TO_MIL;
  if (net === 'AUX_SEC_12V' && Math.min(sy, ey) >= 23.5 && Math.max(sy, ey) <= 49.5 && Math.min(sx, ex) >= 114.0 && Math.max(sx, ex) <= 120.5) {
    idsToDel.add(id);
  }
}
log.matchedL1AuxIds = [...idsToDel];
for (const id of idsToDel) {
  try {
    await eda.pcb_PrimitiveLine.delete([id]);
  } catch {}
}
log.linesDeletedRes = true;

const l1After = await eda.pcb_PrimitiveLine.getAll(1);
for (const ln of l1After || []) {
  const id = ln.getState_PrimitiveId ? ln.getState_PrimitiveId() : ln.primitiveId;
  const net = ln.getState_Net ? String(ln.getState_Net() || '') : '';
  if (net === 'AUX_SEC_12V') {
    log.remainingL1AuxInBand.push({
      id,
      sx: Math.round(((ln.getState_StartX ? ln.getState_StartX() : 0) / MM_TO_MIL) * 100) / 100,
      sy: Math.round(((ln.getState_StartY ? ln.getState_StartY() : 0) / MM_TO_MIL) * 100) / 100,
      ex: Math.round(((ln.getState_EndX ? ln.getState_EndX() : 0) / MM_TO_MIL) * 100) / 100,
      ey: Math.round(((ln.getState_EndY ? ln.getState_EndY() : 0) / MM_TO_MIL) * 100) / 100,
    });
  }
}

// Micro-item A: add L16_INNER2 antipad keepout around PGND via (95.00, 61.50)
const kmp = eda.pcb_MathPolygon.createPolygon(makeCircleMilFlat(95.00, 61.50, 2.45, 32));
await eda.pcb_PrimitiveRegion.create(16, kmp, [6, 7], 'KO_L16_PGND_95', 0, false);
log.keepoutCreated = true;

// Rebuild & verify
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
