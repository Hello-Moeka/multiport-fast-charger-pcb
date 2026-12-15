const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pcbUuid = '79e1dd1d493ba9a1';

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(1000);

// 1. Configure DRC rules: Copper Zone & Plane Zone thermal/direct connect + JLCPCB 6L rules
const cur = await eda.pcb_Drc.getCurrentRuleConfiguration();
if (!cur || !cur.config) {
  throw new Error('Could not load current rule configuration');
}
const cfg = JSON.parse(JSON.stringify(cur.config));

// Copper Zone: SMD pads direct connect (connectMode: 1), THT pads thermal relief with 0.85mm spokes
const copperForm = cfg.Plane?.['Copper Zone']?.copperRegion?.form;
if (!copperForm) {
  throw new Error('Missing Plane["Copper Zone"].copperRegion.form in DRC configuration');
}
if (copperForm.singleLayerPadModel?.data?.['1']) {
  copperForm.singleLayerPadModel.data['1'].connectMode = 1;
  copperForm.singleLayerPadModel.data['1'].lineWidth = 0.85;
}
if (copperForm.multiLayerPadModel?.data?.['1']) {
  copperForm.multiLayerPadModel.data['1'].connectMode = 0;
  copperForm.multiLayerPadModel.data['1'].lineWidth = 0.85;
  copperForm.multiLayerPadModel.data['1'].lineClearance = 0.254;
}
if (copperForm.trackConnectModel?.data?.['1']) {
  copperForm.trackConnectModel.data['1'].trackConnectMode = 1;
}

// Inner Plane Zone: thermal relief spoke width 0.85mm
const planeForm = cfg.Plane?.['Plane Zone']?.innerPlane?.form;
if (planeForm?.data?.['1']) {
  planeForm.data['1'].connectMode = 0;
  planeForm.data['1'].lineWidth = 0.85;
  planeForm.data['1'].lineClearance = 0.254;
}

// Keep JLCPCB 6-layer Via / Track / Copper Zone clearance settings
if (cfg.Physics?.['Via Size']?.viaSize?.form) {
  cfg.Physics['Via Size'].viaSize.form.viaInnerdiameterMin = 0.25;
  cfg.Physics['Via Size'].viaSize.form.viaOuterdiameterMin = 0.50;
  cfg.Physics['Via Size'].viaSize.form.viaInnerdiameterDefault = 0.30;
  cfg.Physics['Via Size'].viaSize.form.viaOuterdiameterDefault = 0.60;
}
if (cfg.Physics?.Track?.copperThickness1oz?.form?.data?.['1']) {
  cfg.Physics.Track.copperThickness1oz.form.data['1'].minValue = 0.102;
  cfg.Physics.Track.copperThickness1oz.form.data['1'].defaultValue = 0.203;
}
const ss = cfg.Spacing?.['Safe Spacing']?.copperThickness1oz?.tables?.['1']?.content;
if (ss) {
  // JLCPCB 6-Layer 1oz Standard Clearance: 0.102 mm (4 mil) for Track/Arc/Via/SMD/TH/Fill (rows 0..6)
  for (let r = 0; r <= 6 && r < ss.length; r++) {
    for (let c = 0; c < ss[r].length; c++) ss[r][c] = 0.102;
  }
  // Copper Region / Pour clearance: 0.203 mm (8 mil)
  if (ss[7]) {
    for (let i = 0; i < ss[7].length; i++) ss[7][i] = 0.203;
    for (let r = 8; r < ss.length; r++) {
      if (ss[r] && ss[r].length > 7) ss[r][7] = 0.203;
    }
  }
}

const drcOk = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);
await sleep(500);

// 2. Attempt JLC06161H-3313 6-layer physical stackup write (non-blocking if alpha API unavailable)
let stackupStatus = 'not_attempted';
try {
  const curStackCfg = await eda.pcb_Layer.getCurrentPhysicalStackingConfiguration();
  const allStackCfgs = await eda.pcb_Layer.getAllPhysicalStackingConfigurations();
  if (typeof eda.pcb_Layer.overwriteCurrentPhysicalStackingConfiguration === 'function') {
    const jlc06161h3313 = {
      name: 'JLC06161H-3313',
      unit: 'mm',
      totalThickness: 1.60,
      layers: [
        { layerId: 1,   layerName: 'Top Layer',    kind: 'copper',     thickness: 0.035 },
        { layerId: 361, layerName: 'Dielectric1',  kind: 'dielectric', material: 'PP-3313', thickness: 0.10 },
        { layerId: 15,  layerName: 'Inner1',       kind: 'copper',     thickness: 0.0175 },
        { layerId: 362, layerName: 'Dielectric2',  kind: 'dielectric', material: 'FR4',     thickness: 0.50 },
        { layerId: 16,  layerName: 'Inner2',       kind: 'copper',     thickness: 0.0175 },
        { layerId: 363, layerName: 'Dielectric3',  kind: 'dielectric', material: 'PP-3313', thickness: 0.26 },
        { layerId: 17,  layerName: 'Inner3',       kind: 'copper',     thickness: 0.0175 },
        { layerId: 364, layerName: 'Dielectric4',  kind: 'dielectric', material: 'FR4',     thickness: 0.50 },
        { layerId: 18,  layerName: 'Inner4',       kind: 'copper',     thickness: 0.0175 },
        { layerId: 365, layerName: 'Dielectric5',  kind: 'dielectric', material: 'PP-3313', thickness: 0.10 },
        { layerId: 2,   layerName: 'Bottom Layer', kind: 'copper',     thickness: 0.035 },
      ],
    };
    const res = await eda.pcb_Layer.overwriteCurrentPhysicalStackingConfiguration(jlc06161h3313);
    stackupStatus = {
      applied: Boolean(res),
      res: res ?? null,
      curStackCfgWasUndefined: curStackCfg === undefined,
      allStackCount: Array.isArray(allStackCfgs) ? allStackCfgs.length : 0,
    };
  } else {
    stackupStatus = 'method_not_a_function';
  }
} catch (err) {
  stackupStatus = { applied: false, note: 'overwriteCurrentPhysicalStackingConfiguration unavailable or rejected payload (non-blocking)', error: String(err) };
}

const after = await eda.pcb_Drc.getCurrentRuleConfiguration();
const saved = await eda.pcb_Document.save();
await sleep(800);

return {
  drcOk: drcOk ?? 'returned_undefined',
  saved,
  copperZoneAfter: after?.config?.Plane?.['Copper Zone']?.copperRegion?.form,
  planeZoneAfter: after?.config?.Plane?.['Plane Zone']?.innerPlane?.form,
  stackupStatus,
};
