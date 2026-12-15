const extraIds = [
  'C44479',    // Littelfuse 0451010.MRL 10A 2410 fuse
  'C3163651',  // Littelfuse 0451010.NRL 10A 2410 fuse
  'C51908845', // BSC0702LS-MS
  'C882766',   // CSD18532Q5B
  'C501503',   // BSC0702LS
  'C285820',   // LVS606045L-330M-N
  'C5180279',  // USBLC6-4SC6-ES
  'C2687116',  // USBLC6-2SC6
  'C399298',   // SMF33A
  'C54561914', // TPESD30VF1BLYL
  'C2986930',  // 10132328-10011LF
  'C309361'    // USB-307HB-B-SU
];
const byCode = {};
for (const c of extraIds) {
  try { byCode[c] = await eda.lib_Device.getByLcscIds(c); } catch (e) { byCode[c] = { error: String(e) }; }
}
const esd30 = await eda.lib_Device.search('ESD 36V DFN1006', undefined, undefined, undefined, 6, 1);
const usba5a = await eda.lib_Device.search('USB Type-A 立式 5A', undefined, undefined, undefined, 6, 1);
const usbc48v = await eda.lib_Device.search('Type-C 立式 48V', undefined, undefined, undefined, 6, 1);
return {
  byCode: Object.fromEntries(Object.entries(byCode).map(([k, v]) => [k, v ? { name: v.name, uuid: v.uuid, mpn: v.otherProperty?.['Manufacturer Part'], fp: v.otherProperty?.['Supplier Footprint'], cls: v.otherProperty?.['JLCPCB Part Class'] } : null])),
  esd30: (esd30 || []).map(d => ({ name: d.name, sup: d.supplierId || d.otherProperty?.['Supplier Part'], fp: d.otherProperty?.['Supplier Footprint'], cls: d.otherProperty?.['JLCPCB Part Class'] })),
  usba5a: (usba5a || []).map(d => ({ name: d.name, sup: d.supplierId || d.otherProperty?.['Supplier Part'], fp: d.otherProperty?.['Supplier Footprint'], cls: d.otherProperty?.['JLCPCB Part Class'] })),
  usbc48v: (usbc48v || []).map(d => ({ name: d.name, sup: d.supplierId || d.otherProperty?.['Supplier Part'], fp: d.otherProperty?.['Supplier Footprint'], cls: d.otherProperty?.['JLCPCB Part Class'] })),
};
