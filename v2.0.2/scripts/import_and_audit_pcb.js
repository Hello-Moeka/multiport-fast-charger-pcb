const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pcbUuid = '79e1dd1d493ba9a1';
const schUuid = '81e28df3b9723211';

const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(2500);

const layerRes = await eda.pcb_Layer.setTheNumberOfCopperLayers(6);
await sleep(1000);

const imported = await eda.pcb_Document.importChanges(schUuid, true);
await sleep(3500);

const saved = await eda.pcb_Document.save();
await sleep(2000);

const stackup = await eda.pcb_Layer.getStackup();
const layers = await eda.pcb_Layer.getAllLayers();
const comps = await eda.pcb_PrimitiveComponent.getAll();

return {
  tabId,
  layerRes,
  imported,
  saved,
  compCount: comps.length,
  stackup,
  copperLayers: layers.filter((l) => l.type === 'SIGNAL' || l.id <= 18),
};
