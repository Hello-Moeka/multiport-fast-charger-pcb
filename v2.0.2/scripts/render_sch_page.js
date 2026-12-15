const projectId = '099b35b41b11c63c3bf0769109bce07031c7da3442f615eecf2baf4883ecb4a0';
const pageName = (typeof __CLI__ !== 'undefined' && __CLI__?.args?.pageName) ? String(__CLI__.args.pageName) : 'P1';

await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 25000 });
const res = await eda.sch_Document.renderRegion({
  projectId,
  schematicName: 'Schematic2',
  pageName,
  region: { minX: 0, minY: 0, maxX: 1655, maxY: 1170 },
  width: 2000,
  format: 'png',
});

if (!res || !res.ok || !res.value) {
  throw new Error(`renderRegion failed for ${pageName}: ${JSON.stringify(res)}`);
}

const ab = await res.value.arrayBuffer();
const bytes = new Uint8Array(ab);
let bin = '';
const CHUNK = 16384;
for (let i = 0; i < bytes.length; i += CHUNK) {
  bin += String.fromCharCode(...bytes.subarray(i, i + CHUNK));
}
const base64 = btoa(bin);

return {
  pageName,
  size: bytes.length,
  base64,
};
