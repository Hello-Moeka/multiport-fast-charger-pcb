const PROJECT_ID = 'e796f06f39089b044d0ca4dcd0f0339acfad304db3582f6f2ef18613a9b5282c';
const PAGE = { projectId: PROJECT_ID, schematicName: 'Schematic2', pageName: 'P3_SR_Output_OVP' };
const out = { hits8Pin: [] };

for (const q of ['LM358', 'LM2904', 'SGM358', 'RS358', 'GS358', 'LM358S']) {
  const sr = await eda.lib_Device.search(q, undefined, undefined, undefined, 15, 1);
  for (const it of (sr || [])) {
    const code = it.supplierId || it.lcscId || it.productCode || (it.customAttributes && it.customAttributes['Supplier Part']) || '';
    if (!code) continue;
    const rd = await eda.lib_Device.getByLcscIds(code);
    const dd = Array.isArray(rd) ? rd[0] : rd;
    if (!dd) continue;
    const m3d = String(dd.model3DName || dd.otherProperty?.['Supplier Footprint'] || '');
    if (!/SOIC-8|SOP-8|SO-8/i.test(m3d + ' ' + (dd.otherProperty?.['Supplier Footprint'] || ''))) continue;
    const tc = await eda.sch_SourcePrimitiveComponent.add({
      ...PAGE, libraryUuid: dd.libraryUuid, name: dd.name, x: 500, y: 500, designator: 'UT_' + code
    });
    if (tc && tc.ok) {
      const g = await eda.sch_SourcePrimitiveComponent.get({ ...PAGE, primitiveId: tc.value.primitiveId });
      const pins = g.value?.pins || [];
      await eda.sch_SourcePrimitiveComponent.remove({ ...PAGE, primitiveId: tc.value.primitiveId, withWires: false });
      if (pins.length === 8) {
        out.hits8Pin.push({
          q, code, name: dd.name, fp: dd.otherProperty?.['Supplier Footprint'], m3d,
          pins: pins.map(p => ({ num: p.pinNumber, name: p.pinName, dx: p.x - 500, dy: p.y - 500 }))
        });
        if (out.hits8Pin.length >= 4) break;
      }
    }
  }
  if (out.hits8Pin.length >= 4) break;
}

// Check US1M (C330229) symbol geometry & footprint pad 1 shape
const rUs = await eda.lib_Device.getByLcscIds('C330229');
const dUs = Array.isArray(rUs) ? rUs[0] : rUs;
if (dUs) {
  try {
    out.us1mSymGeom = await eda.lib_Symbol.getGeometry({ symbolUuid: dUs.symbolUuid, libraryUuid: dUs.libraryUuid });
  } catch (e) { out.us1mSymErr = String(e); }
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID, timeoutMs: 10000 });
return out;
