const codes = ['C1582964', 'C2976783', 'C5142780', 'C330229'];
const out = {};
for (const c of codes) {
  const r = await eda.lib_Device.getByLcscIds(c);
  const d = Array.isArray(r) ? r[0] : r;
  if (!d) continue;
  const symSrc = String(await eda.lib_Symbol.getDocumentSource(d.symbolUuid, d.symbol?.libraryUuid || d.libraryUuid) || '');
  const lines = symSrc.split('\n').filter(l => /"type":"(PIN|POLY|ARC|TEXT|RECT)"|"Pin Number"|"Pin Name"/.test(l));
  out[c] = { name: d.name, lines };
}
return out;
