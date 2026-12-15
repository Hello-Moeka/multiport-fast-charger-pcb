const PROJECT_ID = 'e796f06f39089b044d0ca4dcd0f0339acfad304db3582f6f2ef18613a9b5282c';
const PAGE = { projectId: PROJECT_ID, schematicName: 'Schematic2', pageName: 'P3_SR_Output_OVP' };
const out = {};

// 1. Inspect C5423 multi-part details & test placement
const r5423 = await eda.lib_Device.getByLcscIds('C5423');
const dev5423 = Array.isArray(r5423) ? r5423[0] : r5423;
out.dev5423 = dev5423;

const addedTest = [];
try {
  const a1 = await eda.sch_SourcePrimitiveComponent.add({
    ...PAGE,
    libraryUuid: dev5423.libraryUuid,
    name: dev5423.name,
    x: 400,
    y: 400,
    designator: 'UTEST1',
  });
  out.addDefault = a1;
  if (a1 && a1.ok) {
    addedTest.push(a1.value.primitiveId);
    out.addDefaultGet = await eda.sch_SourcePrimitiveComponent.get({ ...PAGE, primitiveId: a1.value.primitiveId });
    out.addDefaultPins = await eda.sch_SourcePin.getGeometry({ ...PAGE, primitiveId: a1.value.primitiveId });
  }
} catch (e) { out.addDefaultErr = String(e); }

for (const sp of ['LM358DR.1', 'LM358DR.2', 'U?.1', 'U?.2', '1', '2']) {
  try {
    const asub = await eda.sch_SourcePrimitiveComponent.add({
      ...PAGE,
      libraryUuid: dev5423.libraryUuid,
      name: dev5423.name,
      x: 600,
      y: 400,
      designator: 'UTEST2',
      subPartName: sp,
    });
    if (asub && asub.ok) {
      addedTest.push(asub.value.primitiveId);
      const pg = await eda.sch_SourcePin.getGeometry({ ...PAGE, primitiveId: asub.value.primitiveId });
      out['sub_' + sp] = { add: asub, pins: pg };
    } else {
      out['sub_' + sp] = { fail: asub };
    }
  } catch (e) {
    out['sub_' + sp] = { err: String(e) };
  }
}

for (const pid of addedTest) {
  await eda.sch_SourcePrimitiveComponent.remove({ ...PAGE, primitiveId: pid, withWires: false });
}

// 2. Check existing candidate codes pins & footprints
const checkCodes = [
  'C55199154', 'C185997', 'C269588', 'C5375437', 'C44589', 'C51904464',
  'C2297', 'C2889166', 'C84256', 'C54444766', 'C41422491', 'C2904559', 'C429130'
];
out.verifiedExtra = {};
for (const c of checkCodes) {
  const r = await eda.lib_Device.getByLcscIds(c);
  const d = Array.isArray(r) ? r[0] : r;
  if (!d) { out.verifiedExtra[c] = { found: false }; continue; }
  const ap = await eda.sch_SourcePrimitiveComponent.add({
    ...PAGE, libraryUuid: d.libraryUuid, name: d.name, x: 200, y: 200, designator: 'TMP_' + c
  });
  let pins = null;
  if (ap && ap.ok) {
    const pg = await eda.sch_SourcePin.getGeometry({ ...PAGE, primitiveId: ap.value.primitiveId });
    pins = pg && pg.ok ? pg.value.map(p => ({ num: p.pinNumber, name: p.pinName, side: p.side, dx: Math.round(p.x - 200), dy: Math.round(p.y - 200) })) : pg;
    await eda.sch_SourcePrimitiveComponent.remove({ ...PAGE, primitiveId: ap.value.primitiveId, withWires: false });
  }
  out.verifiedExtra[c] = { found: true, name: d.name, pkg: d.footprint?.name || d.package || '', pins };
}

// 3. Search for 2-pin THT power inductors (for L201, L301), SOD-123 91V Zener, and key resistors/caps
const queries = [
  'MMSZ5270', 'BZT52C75', 'BZT52B75', 'BZT52C68', 'MM1Z91',
  'KS130', '77083', 'T106', '立式磁环电感', '插件电感 470uH', '插件电感 22uH',
  '27.4k 0805', '2.55k 0805', '18.2k 0805', '127k 0805', '33k 0805',
  '1.8k 0805', '470k 0805', '1.24k 0805', '1M 1206', '2.2nF 250V 1206', '1nF 1000V 1206'
];
out.searches = {};
for (const q of queries) {
  try {
    const sr = await eda.lib_Device.search(q, undefined, undefined, undefined, 6, 1);
    out.searches[q] = (sr || []).map(it => ({
      name: it.name,
      lcsc: it.supplierId || it.lcscId || it.productCode || (it.customAttributes && it.customAttributes['Supplier Part']) || '',
      pkg: it.footprintName || it.package || '',
      val: it.value || ''
    }));
  } catch (e) { out.searches[q] = { err: String(e) }; }
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId: PROJECT_ID, timeoutMs: 10000 });
return out;
