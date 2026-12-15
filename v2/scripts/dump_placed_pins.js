const MIL_TO_MM = 0.0254;
const r3 = (v) => Math.round(v * 1000) / 1000;

const comps = await eda.pcb_PrimitiveComponent.getAll();
const placedPins = {};
for (const c of comps) {
  const des = c.getState_Designator ? c.getState_Designator() : '';
  if (!des) continue;
  const cid = c.getState_PrimitiveId();
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(cid);
  placedPins[des] = {
    x_mm: r3(c.getState_X() * MIL_TO_MM),
    y_mm: r3(c.getState_Y() * MIL_TO_MM),
    rot: ((Math.round(c.getState_Rotation()) % 360) + 360) % 360,
    layer: c.getState_Layer(),
    fp: c.getState_FootprintName ? c.getState_FootprintName() : '',
    pins: pins.map((p) => ({
      num: String(p.getState_PadNumber()),
      net: p.getState_Net ? (p.getState_Net() || '') : '',
      x_mm: r3(p.getState_X() * MIL_TO_MM),
      y_mm: r3(p.getState_Y() * MIL_TO_MM),
      layer: p.getState_Layer(),
      rot: ((Math.round(p.getState_Rotation()) % 360) + 360) % 360,
      pad: p.getState_Pad ? p.getState_Pad() : null,
      hole: p.getState_Hole ? p.getState_Hole() : null,
    })),
  };
}

const copperCount = await eda.pcb_Layer.getTheNumberOfCopperLayers();
const allLayers = await eda.pcb_Layer.getAllLayers();
const keyLayers = allLayers
  .filter((l) => [1, 2, 11, 12, 15, 16, 17, 18, 19, 20].includes(l.id))
  .map((l) => ({ id: l.id, name: l.name, type: l.type, use: l.use, lock: l.lock }));
const stackCfgName = await eda.pcb_Layer.getCurrentPhysicalStackingConfigurationName();
const allStackCfgs = await eda.pcb_Layer.getAllPhysicalStackingConfigurations();
const curRuleName = await eda.pcb_Drc.getCurrentRuleConfigurationName();
const allRuleCfgs = await eda.pcb_Drc.getAllRuleConfigurations();
const ratlines = await eda.pcb_Document.getRatlines ? await eda.pcb_Document.getRatlines() : null;

return {
  compCount: Object.keys(placedPins).length,
  copperCount,
  keyLayers,
  stackCfgName,
  allStackCfgsNames: Array.isArray(allStackCfgs) ? allStackCfgs.map((x) => x.name || x) : Object.keys(allStackCfgs || {}),
  curRuleName,
  allRuleCfgsNames: Array.isArray(allRuleCfgs) ? allRuleCfgs.map((x) => x.name || x) : Object.keys(allRuleCfgs || {}),
  ratlineCount: Array.isArray(ratlines) ? ratlines.length : ratlines,
  placedPins,
};
