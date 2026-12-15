const codes = ['C1582964', 'C46550451', 'C53330120', 'C44589', 'C51904464', 'C2976783', 'C5142780', 'C330229'];
const out = {};
for (const c of codes) {
  const r = await eda.lib_Device.getByLcscIds(c);
  const d = Array.isArray(r) ? r[0] : r;
  if (!d) continue;
  let symSrc = null;
  try {
    symSrc = await eda.lib_Symbol.getDocumentSource(d.symbolUuid, d.symbol?.libraryUuid || d.libraryUuid);
  } catch (e) { symSrc = String(e); }
  out[c] = {
    name: d.name,
    symSrc: String(symSrc || '').slice(0, 2200),
  };
}
return out;
