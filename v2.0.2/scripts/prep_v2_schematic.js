const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pages = [
  ['1bf57b82c95745ad', 'P1'],
  ['85db77160de580c5', 'P2'],
  ['2a7d9b1c7c84efd6', 'P3'],
  ['19a517f34505176e', 'P4'],
  ['8f2da9ab92bab852', 'P5'],
];

const results = [];
for (const [uuid, name] of pages) {
  await eda.dmt_EditorControl.openDocument(uuid);
  if (eda.dmt_EditorControl.waitForDocumentReady) {
    await eda.dmt_EditorControl.waitForDocumentReady(uuid);
  }
  await sleep(600);
  const ok = await eda.dmt_Schematic.modifySchematicPageTitleBlock(true, {
    Size: { showTitle: false, showValue: false, value: 'A3' },
    Version: { showTitle: false, showValue: false, value: 'V2.0' },
  });
  await sleep(300);
  await eda.sch_Document.save();
  await sleep(400);
  const info = await eda.dmt_Schematic.getSchematicPageInfo(uuid);
  results.push({
    uuid,
    name: info?.name,
    ok,
    w: info?.titleBlockData?.Width?.value,
    h: info?.titleBlockData?.Height?.value,
    ver: info?.titleBlockData?.Version?.value,
  });
}

// Re-open P1 as active doc
await eda.dmt_EditorControl.openDocument('1bf57b82c95745ad');
if (eda.dmt_EditorControl.waitForDocumentReady) {
  await eda.dmt_EditorControl.waitForDocumentReady('1bf57b82c95745ad');
}
return results;
