const PROJECT_ID = 'e796f06f39089b044d0ca4dcd0f0339acfad304db3582f6f2ef18613a9b5282c';
const PAGE = { projectId: PROJECT_ID, schematicName: 'Schematic2', pageName: 'P3_SR_Output_OVP' };
const out = {};

const r5423 = await eda.lib_Device.getByLcscIds('C5423');
const dev5423 = Array.isArray(r5423) ? r5423[0] : r5423;

const cleanup = [];
// Test placing U505.1 + U505.2 with subPartName LM358DR.1 & LM358DR.2
const u1 = await eda.sch_SourcePrimitiveComponent.add({
  ...PAGE, libraryUuid: dev5423.libraryUuid, name: dev5423.name,
  x: 300, y: 500, designator: 'U505.1', subPartName: 'LM358DR.1'
});
const u2 = await eda.sch_SourcePrimitiveComponent.add({
  ...PAGE, libraryUuid: dev5423.libraryUuid, name: dev5423.name,
  x: 500, y: 500, designator: 'U505.2', subPartName: 'LM358DR.2'
});
out.u1 = u1;
out.u2 = u2;
if (u1 && u1.ok) {
  cleanup.push(u1.value.primitiveId);
  out.u1Get = await eda.sch_SourcePrimitiveComponent.get({ ...PAGE, primitiveId: u1.value.primitiveId });
}
if (u2 && u2.ok) {
  cleanup.push(u2.value.primitiveId);
  out.u2Get = await eda.sch_SourcePrimitiveComponent.get({ ...PAGE, primitiveId: u2.value.primitiveId });
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID, timeoutMs: 10000 });
await new Promise(r => setTimeout(r, 1200));
try {
  const nlRaw = await eda.sch_Netlist.getNetlist('JLCEDA');
  out.netlistSample = typeof nlRaw === 'string' ? JSON.parse(nlRaw) : nlRaw;
} catch (e) { out.nlErr = String(e); }

for (const pid of cleanup) {
  await eda.sch_SourcePrimitiveComponent.remove({ ...PAGE, primitiveId: pid, withWires: false });
}

// Check C179586 (MMSZ5270BT1G), C330229 (US1M), C7463278 (470uH THT), C5157129 (22uH THT)
out.pinChecks = {};
for (const c of ['C179586', 'C330229', 'C7463278', 'C5157129']) {
  const r = await eda.lib_Device.getByLcscIds(c);
  const d = Array.isArray(r) ? r[0] : r;
  if (!d) { out.pinChecks[c] = { found: false }; continue; }
  const ap = await eda.sch_SourcePrimitiveComponent.add({
    ...PAGE, libraryUuid: d.libraryUuid, name: d.name, x: 200, y: 200, designator: 'TMP_' + c
  });
  let pins = null;
  if (ap && ap.ok) {
    const g = await eda.sch_SourcePrimitiveComponent.get({ ...PAGE, primitiveId: ap.value.primitiveId });
    pins = g && g.ok ? g.value.pins : g;
    await eda.sch_SourcePrimitiveComponent.remove({ ...PAGE, primitiveId: ap.value.primitiveId, withWires: false });
  }
  let fpPads = null;
  if (d.footprint && d.footprint.uuid) {
    try {
      const fg = await eda.lib_Footprint.get({ libraryUuid: d.footprint.libraryUuid || d.libraryUuid, uuid: d.footprint.uuid });
      fpPads = fg?.pads || fg;
    } catch (_) {}
  }
  out.pinChecks[c] = { name: d.name, other: d.otherProperty, pins, hasFpPads: Boolean(fpPads) };
}

// Search 1206 HV caps & 0805 1.8k
out.capResSearch = {};
for (const q of ['CC1206KKX7RABB222', 'CC1206KKX7RCBB102', 'CL31B222K', 'CL31B102K', 'RC0805FR-071K8L', '0805W8F1801T5E', 'RC1206FR-07680KL', 'RC1206FR-07510KL']) {
  const sr = await eda.lib_Device.search(q, undefined, undefined, undefined, 4, 1);
  out.capResSearch[q] = (sr || []).map(it => ({
    name: it.name,
    lcsc: it.supplierId || it.lcscId || it.productCode || (it.customAttributes && it.customAttributes['Supplier Part']) || '',
    pkg: it.footprintName || it.package || '',
  }));
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID, timeoutMs: 10000 });
return out;
