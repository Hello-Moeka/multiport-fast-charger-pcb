const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const pcbTabId = await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await sleep(1200);

// 1. Configure 4 copper layers: L1 (Top), L15 (Inner1), L16 (Inner2), L2 (Bottom)
await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await sleep(500);

// 2. Configure Direct-Connect (connectMode = 1) for all Copper Zones & Inner Plane Zones to eliminate thermal-relief spoke bloat
const config = await eda.pcb_Drc.getCurrentRuleConfiguration();
if (config?.Plane?.['Copper Zone']?.copperRegion?.form?.multiLayerPadModel?.data?.['1']) {
  config.Plane['Copper Zone'].copperRegion.form.multiLayerPadModel.data['1'].connectMode = 1;
}
if (config?.Plane?.['Copper Zone']?.copperRegion?.form?.singleLayerPadModel?.data?.['1']) {
  config.Plane['Copper Zone'].copperRegion.form.singleLayerPadModel.data['1'].connectMode = 1;
}
if (config?.Plane?.['Plane Zone']?.innerPlane?.form?.data?.['1']) {
  config.Plane['Plane Zone'].innerPlane.form.data['1'].connectMode = 1;
}
await eda.pcb_Drc.overwriteCurrentRuleConfiguration(config);
await sleep(400);

// 3. Delete ALL old lines (including 7400+ pad bridge segments), vias, pours, regions (except L11), and loose silk strings
for (const apiName of ['pcb_PrimitivePour', 'pcb_PrimitiveLine', 'pcb_PrimitiveVia']) {
  const api = eda[apiName];
  if (!api || !api.getAll) continue;
  const all = await api.getAll();
  const ids = [];
  for (const p of all) {
    const lay = p.getState_Layer ? p.getState_Layer() : 0;
    if (lay === 11 || lay === 47) continue;
    ids.push(p.getState_PrimitiveId());
  }
  if (ids.length > 0) {
    await api.delete(ids);
  }
}

for (const apiName of ['pcb_PrimitiveString', 'pcb_PrimitiveRegion', 'pcb_PrimitiveFill', 'pcb_PrimitivePoly']) {
  const api = eda[apiName];
  if (!api || !api.getAll) continue;
  try {
    const all = await api.getAll();
    const ids = [];
    for (const p of all) {
      const belong = p.getState_BelongToPrimitiveId ? p.getState_BelongToPrimitiveId() : '';
      const lay = p.getState_Layer ? p.getState_Layer() : 0;
      if (!belong && [3, 4, 5, 6, 15, 16].includes(lay)) {
        ids.push(p.getState_PrimitiveId());
      }
    }
    if (ids.length > 0) await api.delete(ids);
  } catch (_) {}
}

// 4. Import updated netlist/component changes from Schematic2 into PCB2
let impRes = null;
try {
  impRes = await eda.pcb_Document.importChanges('6acdde8cccb61c23', true);
} catch (e) {
  impRes = { err: String(e) };
}
await sleep(3000);
await eda.pcb_Document.save();
await sleep(1500);

const verifyCfg = await eda.pcb_Drc.getCurrentRuleConfiguration();
const comps = await eda.pcb_PrimitiveComponent.getAll();
const linesLeft = await eda.pcb_PrimitiveLine.getAll();
const poursLeft = await eda.pcb_PrimitivePour.getAll();

// Close PCB2 tab cleanly using its actual tabId so offline CRDT patcher has exclusive access with zero editor dirty-write lock
let closedPcbTab = false;
if (eda.dmt_EditorControl.closeDocument) {
  if (pcbTabId) {
    closedPcbTab = await eda.dmt_EditorControl.closeDocument(pcbTabId).catch(() => false);
  }
  if (!closedPcbTab) {
    closedPcbTab = await eda.dmt_EditorControl.closeDocument('075f3ef0b3d65f91').catch(() => false);
  }
}
await sleep(800);

return {
  impRes,
  pcbTabId,
  closedPcbTab,
  compCount: comps.length,
  linesLeft: linesLeft.length,
  poursLeft: poursLeft.length,
  multiConnectMode: verifyCfg?.Plane?.['Copper Zone']?.copperRegion?.form?.multiLayerPadModel?.data?.['1']?.connectMode,
  singleConnectMode: verifyCfg?.Plane?.['Copper Zone']?.copperRegion?.form?.singleLayerPadModel?.data?.['1']?.connectMode,
  planeConnectMode: verifyCfg?.Plane?.['Plane Zone']?.innerPlane?.form?.data?.['1']?.connectMode,
};
