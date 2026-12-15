const queries = [
  'SW3566',
  'SW3516H',
  'NCE6050',
  'TPHR8504',
  'JMSL0604',
  'CSD18532Q5B',
  '33uH 6x6',
  'USBLC6-2SC6',
  'SMF33A',
  '0456040',
  'USB4145'
];
const out = {};
for (const q of queries) {
  try {
    const res = await eda.lib_Device.search(q, undefined, undefined, undefined, 6, 1);
    out[q] = (res || []).map(d => ({
      name: d.name,
      uuid: d.uuid,
      supplierId: d.supplierId || d.otherProperty?.['Supplier Part'],
      mpn: d.otherProperty?.['Manufacturer Part'],
      fp: d.otherProperty?.['Supplier Footprint'] || d.footprintName,
      cls: d.otherProperty?.['JLCPCB Part Class']
    }));
  } catch (e) {
    out[q] = { error: String(e) };
  }
}
return out;
