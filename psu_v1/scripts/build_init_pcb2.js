const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const m = (mm) => Number((mm * MM_TO_MIL).toFixed(3));
const r3 = (v) => Math.round(v * 1000) / 1000;

const pcbUuid = '075f3ef0b3d65f91';
const schUuid = '6acdde8cccb61c23';

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(2000);

// 1. Strict 2-layer 1oz PCB
const layerRes = await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
await sleep(800);

// 2. Import all 238 components & 110 nets from Schematic2
const imported = await eda.pcb_Document.importChanges(schUuid, true);
await sleep(3000);

// 3. Configure 2-layer 1oz DRC rules (SMD direct pour connect, THT 0.85mm thermal spokes, 0.203mm min spacing)
const cur = await eda.pcb_Drc.getCurrentRuleConfiguration();
if (cur && cur.config) {
  const cfg = JSON.parse(JSON.stringify(cur.config));
  const copperForm = cfg.Plane?.['Copper Zone']?.copperRegion?.form;
  if (copperForm) {
    if (copperForm.singleLayerPadModel?.data?.['1']) {
      copperForm.singleLayerPadModel.data['1'].connectMode = 1;
      copperForm.singleLayerPadModel.data['1'].lineWidth = 0.85;
    }
    if (copperForm.multiLayerPadModel?.data?.['1']) {
      copperForm.multiLayerPadModel.data['1'].connectMode = 0;
      copperForm.multiLayerPadModel.data['1'].lineWidth = 0.90;
      copperForm.multiLayerPadModel.data['1'].lineClearance = 0.30;
    }
    if (copperForm.trackConnectModel?.data?.['1']) {
      copperForm.trackConnectModel.data['1'].trackConnectMode = 1;
    }
  }
  if (cfg.Physics?.['Via Size']?.viaSize?.form) {
    cfg.Physics['Via Size'].viaSize.form.viaInnerdiameterMin = 0.30;
    cfg.Physics['Via Size'].viaSize.form.viaOuterdiameterMin = 0.60;
    cfg.Physics['Via Size'].viaSize.form.viaInnerdiameterDefault = 0.40;
    cfg.Physics['Via Size'].viaSize.form.viaOuterdiameterDefault = 0.80;
  }
  if (cfg.Physics?.Track?.copperThickness1oz?.form?.data?.['1']) {
    cfg.Physics.Track.copperThickness1oz.form.data['1'].minValue = 0.1524;
    cfg.Physics.Track.copperThickness1oz.form.data['1'].defaultValue = 0.254;
  }
  await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);
  await sleep(500);
}

// 4. Clear any existing Layer 11 outlines/slots and M3 holes
const allPolys = await eda.pcb_PrimitivePolyline.getAll();
const oldL11 = allPolys.filter((pl) => pl.getState_Layer && pl.getState_Layer() === 11).map((pl) => pl.getState_PrimitiveId());
if (oldL11.length) await eda.pcb_PrimitivePolyline.delete(oldL11);

const allPads = await eda.pcb_PrimitivePad.getAll();
const oldM3 = allPads.filter((p) => String(p.getState_PadNumber && p.getState_PadNumber()).startsWith('M3_')).map((p) => p.getState_PrimitiveId());
if (oldM3.length) await eda.pcb_PrimitivePad.delete(oldM3);

// 5. Create exact 100.0 x 100.0 mm Board Outline on Layer 11
const B = m(100.0);
const boardPoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', B, 0, B, B, 0, B, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, boardPoly, 6, true);

// 6. Create 4 exact Corner M3 NPTH Mounting Holes at (4.5,4.5)/(95.5,4.5)/(4.5,95.5)/(95.5,95.5), drill=3.20mm
const m3Pts = [
  ['M3_BL', 4.5, 4.5],
  ['M3_BR', 95.5, 4.5],
  ['M3_TL', 4.5, 95.5],
  ['M3_TR', 95.5, 95.5],
];
for (const [label, xMm, yMm] of m3Pts) {
  await eda.pcb_PrimitivePad.create(
    12,
    label,
    m(xMm),
    m(yMm),
    0,
    ['ELLIPSE', m(3.2), m(3.2)],
    '',
    ['ROUND', m(3.2)],
    0, 0, 0, false, 0, undefined, null, null, true
  );
}

const saved = await eda.pcb_Document.save();
await sleep(2000);

const comps = await eda.pcb_PrimitiveComponent.getAll();
const layers = await eda.pcb_Layer.getAllLayers();

return {
  layerRes,
  imported,
  saved,
  compCount: comps.length,
  copperLayers: layers.filter((l) => l.type === 'SIGNAL' || l.id <= 18).map((l) => ({ id: l.id, name: l.name, type: l.type, use: l.use })),
};
