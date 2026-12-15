// Batch 3H: Add 3 overlapping L1_TOP circular REGION keepouts around PGND trace+via (91.60,65.00)->(95.00,61.50)
// so L1_TOP V_PFC_400V stays >= 2.25mm (>=2.0mm) away from PGND.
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
  keepoutsCreated: 0,
  rebuiltGroups: 0,
  drcGroups: null,
  ratTotal: null,
  saved: false,
  closed: false,
};

for (const [name, cx, cy, r] of [
  ['KO_L1_PGND_A', 91.60, 65.00, 2.55],
  ['KO_L1_PGND_B', 93.00, 62.70, 2.55],
  ['KO_L1_PGND_C', 95.00, 61.50, 2.55],
]) {
  const kmp = eda.pcb_MathPolygon.createPolygon(makeCircleMilFlat(cx, cy, r, 32));
  await eda.pcb_PrimitiveRegion.create(1, kmp, [6, 7], name, 0, false);
  log.keepoutsCreated += 1;
}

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
