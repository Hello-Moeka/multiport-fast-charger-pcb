const PROJECT_ID = 'e796f06f39089b044d0ca4dcd0f0339acfad304db3582f6f2ef18613a9b5282c';
const out = {};

// Search exact resistor values in 0805 & alternative 14D471K MOV
const queries = [
  '38.3k 0805 1%', '39k 0805 1%', '11.5k 0805 1%', '2.2R 0805 1%',
  '158k 0805 1%', '160k 0805 1%', '3.24k 0805 1%', '3.3k 0805 1%',
  '470KD14', '14D471K'
];
out.resHits = {};
for (const q of queries) {
  const sr = await eda.lib_Device.search(q, undefined, undefined, undefined, 6, 1);
  out.resHits[q] = (sr || []).map(it => ({
    name: it.name,
    lcsc: it.supplierId || it.lcscId || it.productCode || (it.customAttributes && it.customAttributes['Supplier Part']) || '',
    pkg: it.footprintName || it.package || '',
  }));
}

// Inspect why RV101 & U505 triggered ATTRMATCHCODE by reading their current properties
const p1Items = await eda.sch_Document.getElementsInRegion({
  projectId: PROJECT_ID, schematicName: 'Schematic2', pageName: 'P1_EMI_PFC',
  region: { minX: 0, minY: 0, maxX: 1655, maxY: 1170 }
});
for (const it of (p1Items.value || [])) {
  if (it.type === 'Component' && ['RV101', 'F101', 'L201', 'R204'].includes(it.designator)) {
    const g = await eda.sch_SourcePrimitiveComponent.get({
      projectId: PROJECT_ID, schematicName: 'Schematic2', pageName: 'P1_EMI_PFC', primitiveId: it.primitiveId
    });
    out['comp_' + it.designator] = g.value?.properties;
  }
}

const r5423 = await eda.lib_Device.getByLcscIds('C5423');
out.c5423Props = (Array.isArray(r5423) ? r5423[0] : r5423)?.otherProperty;

return out;
