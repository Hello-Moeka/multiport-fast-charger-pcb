const PROJECT_ID = 'e796f06f39089b044d0ca4dcd0f0339acfad304db3582f6f2ef18613a9b5282c';
const PAGE = { projectId: PROJECT_ID, schematicName: 'Schematic2', pageName: 'P3_SR_Output_OVP' };
const out = {};
const cleanup = [];

const r5423 = await eda.lib_Device.getByLcscIds('C5423');
const dev5423 = Array.isArray(r5423) ? r5423[0] : r5423;

// Case A: Single U_CA without .1/.2
const ca = await eda.sch_SourcePrimitiveComponent.add({
  ...PAGE, libraryUuid: dev5423.libraryUuid, name: dev5423.name,
  x: 200, y: 600, designator: 'U_CA'
});
if (ca && ca.ok) cleanup.push(ca.value.primitiveId);

// Case B: U_CB.1 + U_CB.2 with Multi-Part Group
const cb1 = await eda.sch_SourcePrimitiveComponent.add({
  ...PAGE, libraryUuid: dev5423.libraryUuid, name: dev5423.name,
  x: 400, y: 600, designator: 'U_CB.1', subPartName: 'LM358DR.1',
  properties: { 'Multi-Part Group': 'MPG_CB' }
});
const cb2 = await eda.sch_SourcePrimitiveComponent.add({
  ...PAGE, libraryUuid: dev5423.libraryUuid, name: dev5423.name,
  x: 600, y: 600, designator: 'U_CB.2', subPartName: 'LM358DR.2',
  properties: { 'Multi-Part Group': 'MPG_CB' }
});
out.cb1 = cb1; out.cb2 = cb2;
if (cb1 && cb1.ok) cleanup.push(cb1.value.primitiveId);
if (cb2 && cb2.ok) cleanup.push(cb2.value.primitiveId);

// Case C: Search LM358 SOIC-8 devices to find a single-unit 8-pin symbol
const sr358 = await eda.lib_Device.search('LM358 SOIC-8', undefined, undefined, undefined, 12, 1);
out.lm358Candidates = [];
for (const it of (sr358 || [])) {
  const code = it.supplierId || it.lcscId || it.productCode || (it.customAttributes && it.customAttributes['Supplier Part']) || '';
  if (!code) continue;
  const rd = await eda.lib_Device.getByLcscIds(code);
  const dd = Array.isArray(rd) ? rd[0] : rd;
  if (!dd) continue;
  const tc = await eda.sch_SourcePrimitiveComponent.add({
    ...PAGE, libraryUuid: dd.libraryUuid, name: dd.name, x: 800, y: 600, designator: 'UT_' + code,
    properties: { 'Supplier Part': 'C5423' }
  });
  if (tc && tc.ok) {
    const g = await eda.sch_SourcePrimitiveComponent.get({ ...PAGE, primitiveId: tc.value.primitiveId });
    const pnums = (g.value?.pins || []).map(p => p.pinNumber + ':' + p.pinName);
    out.lm358Candidates.push({
      code, name: dd.name, fp: dd.model3DName, subPartName: g.value?.subPartName, pinCount: pnums.length, pins: pnums,
      supplierAfterOverride: g.value?.properties?.['Supplier Part']
    });
    if (pnums.length === 8 && !out.found8PinCode) {
      out.found8PinCode = code;
      // Keep one placed as U_CC to see netlist output!
      const cc = await eda.sch_SourcePrimitiveComponent.add({
        ...PAGE, libraryUuid: dd.libraryUuid, name: dd.name, x: 1000, y: 600, designator: 'U_CC',
        properties: { 'Supplier Part': 'C5423', 'Manufacturer Part': 'LM358DR' }
      });
      if (cc && cc.ok) cleanup.push(cc.value.primitiveId);
    }
    await eda.sch_SourcePrimitiveComponent.remove({ ...PAGE, primitiveId: tc.value.primitiveId, withWires: false });
  }
}

// Also check US1M (C330229) symbol & footprint pad numbers to verify cathode (1 vs 2)
const rUs1m = await eda.lib_Device.getByLcscIds('C330229');
const dUs1m = Array.isArray(rUs1m) ? rUs1m[0] : rUs1m;
if (dUs1m) {
  try {
    out.us1mSym = await eda.lib_Symbol.getGeometry({ libraryUuid: dUs1m.symbol.libraryUuid, uuid: dUs1m.symbol.uuid });
  } catch (e) { out.us1mSymErr = String(e); }
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID, timeoutMs: 10000 });
await new Promise(r => setTimeout(r, 1200));
const nlRaw = await eda.sch_Netlist.getNetlist('JLCEDA');
out.nl = typeof nlRaw === 'string' ? JSON.parse(nlRaw) : nlRaw;

for (const pid of cleanup) {
  await eda.sch_SourcePrimitiveComponent.remove({ ...PAGE, primitiveId: pid, withWires: false });
}
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID, timeoutMs: 10000 });
return out;
