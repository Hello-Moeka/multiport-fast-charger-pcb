// Batch 3F: Relocate PGND via 56ac40e26e3e79b3 (93.00, 65.80) [was inside KO_L15_R601_1 & only 0.59mm from R601.1]
// to (95.00, 61.50) [inside L15 PGND, 4.60mm from HV, 1.32mm from all copper], rebuild 4L, check DRC=0 & ratlines=0, save & close.
const MM_TO_MIL = 39.37007874015748;
const m = (v) => Math.round(v * MM_TO_MIL * 1000) / 1000;

const tabId = await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await new Promise((r) => setTimeout(r, 1600));

const log = {
  viaDeleted: false,
  lineDeleted: false,
  viaCreated: false,
  linesCreated: 0,
  rebuiltGroups: 0,
  drcGroups: null,
  ratTotal: null,
  saved: false,
  closed: false,
};

await eda.pcb_PrimitiveVia.delete(['56ac40e26e3e79b3']);
log.viaDeleted = true;

await eda.pcb_PrimitiveLine.delete(['e93077231a7dbe56']);
log.lineDeleted = true;

await eda.pcb_PrimitiveVia.create('PGND', m(95.00), m(61.50), m(0.30), m(0.60));
log.viaCreated = true;

for (const [x1, y1, x2, y2] of [
  [91.60, 67.20, 91.60, 64.00],
  [91.60, 64.00, 94.10, 61.50],
  [94.10, 61.50, 95.00, 61.50],
]) {
  await eda.pcb_PrimitiveLine.create('PGND', 1, m(x1), m(y1), m(x2), m(y2), m(0.25));
  log.linesCreated += 1;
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
