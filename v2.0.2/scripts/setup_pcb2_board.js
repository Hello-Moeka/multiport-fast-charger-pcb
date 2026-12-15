const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const r3 = (v) => Math.round(v * 1000) / 1000;

const pcbUuid = '79e1dd1d493ba9a1';
const schUuid = '81e28df3b9723211';

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(2500);

const layerRes = await eda.pcb_Layer.setTheNumberOfCopperLayers(6);
await sleep(800);

const imported = await eda.pcb_Document.importChanges(schUuid, true);
await sleep(3000);

let comps = await eda.pcb_PrimitiveComponent.getAll();
const byDes = {};
for (const c of comps) {
  const des = c.getState_Designator ? c.getState_Designator() : '';
  if (des) byDes[des] = c;
}

// Patch J1401 live pads so RAM canvas matches approved D2.9 + 1.9x0.8mm spec
const j1401 = byDes['J1401'];
if (j1401) {
  const jPins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(j1401.getState_PrimitiveId());
  for (const p of jPins) {
    const pid = p.getState_PrimitiveId();
    const num = String(p.getState_PadNumber());
    if (num === '1' || num === '2') {
      await eda.pcb_PrimitivePad.modify(pid, {
        pad: ['OVAL', 102.362, 59.055],
        hole: ['SLOT', 31.496, 74.803],
      });
    } else if (num === '3' || num === '4') {
      await eda.pcb_PrimitivePad.modify(pid, {
        pad: ['ELLIPSE', 149.606, 149.606],
        hole: ['ROUND', 114.173],
      });
    }
  }
}

// Clear previous Board Outline polylines (layer 11) and M3 pads
const allPolys = await eda.pcb_PrimitivePolyline.getAll();
const oldOutlines = allPolys.filter((pl) => pl.getState_Layer && pl.getState_Layer() === 11).map((pl) => pl.getState_PrimitiveId());
if (oldOutlines.length) await eda.pcb_PrimitivePolyline.delete(oldOutlines);

const allPads = await eda.pcb_PrimitivePad.getAll();
const oldM3 = allPads.filter((p) => String(p.getState_PadNumber && p.getState_PadNumber()).startsWith('M3_')).map((p) => p.getState_PrimitiveId());
if (oldM3.length) await eda.pcb_PrimitivePad.delete(oldM3);

// Create 100.0 x 100.0 mm Board Outline on Layer 11 (3937.01 mil)
const B = Number((100.0 * MM_TO_MIL).toFixed(2));
const poly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', B, 0, B, B, 0, B, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, poly, 6, true);

// Create 4 Symmetric Corner M3 NPTH Mounting Holes (3.20mm = 125.984 mil)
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
    Number((xMm * MM_TO_MIL).toFixed(2)),
    Number((yMm * MM_TO_MIL).toFixed(2)),
    0,
    ['ELLIPSE', 130, 130],
    '',
    ['ROUND', 125.984],
    0, 0, 0, false, 0, undefined, null, null, true
  );
}

const saved = await eda.pcb_Document.save();
await sleep(2500);

// Re-query components & verify J1401 holes + dump pin offsets at rotation=0
comps = await eda.pcb_PrimitiveComponent.getAll();
const byDes2 = {};
for (const c of comps) {
  const des = c.getState_Designator ? c.getState_Designator() : '';
  if (des) byDes2[des] = c;
}

const samples = ['J1401', 'J101', 'J501', 'J701', 'Q101', 'Q103', 'L101', 'L501', 'L701', 'U101', 'U501', 'U701', 'D1401', 'D101', 'D102', 'C101', 'C1404', 'R101', 'F1401', 'F801', 'C103', 'C105', 'R103'];
const pinDump = {};
for (const des of samples) {
  const c = byDes2[des];
  if (!c) continue;
  const cx = c.getState_X();
  const cy = c.getState_Y();
  const rot = c.getState_Rotation();
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  pinDump[des] = {
    rot,
    layer: c.getState_Layer(),
    x_mm: r3(cx * MIL_TO_MM),
    y_mm: r3(cy * MIL_TO_MM),
    pins: pins.map((p) => ({
      num: String(p.getState_PadNumber()),
      net: p.getState_Net ? p.getState_Net() : '',
      dx_mm: r3((p.getState_X() - cx) * MIL_TO_MM),
      dy_mm: r3((p.getState_Y() - cy) * MIL_TO_MM),
      rot: p.getState_Rotation(),
      hole: p.getState_Hole(),
      pad: p.getState_Pad(),
    })),
  };
}

return {
  layerRes,
  imported,
  saved,
  compCount: comps.length,
  j701Pins: pinDump['J701'] ? pinDump['J701'].pins : null,
  j1401Pins: pinDump['J1401'] ? pinDump['J1401'].pins : null,
  pinDump,
};
