
const MM_TO_MIL = 39.37007874015748;
const m = (v) => Math.round(v * MM_TO_MIL * 1000) / 1000;
const MIL = 0.0254;

// 1. Move D202 by -0.09mm to (60.50, 22.86) -> C303-D202 = 1.211mm >= 1.20mm
//    and update D202.1 L15 & D202.2 L15/L16 endpoints to y=22.86
const delIds = [];
for (const l of await eda.pcb_PrimitiveLine.getAll()) {
  const lay = l.getState_Layer();
  const net = l.getState_Net();
  const y1 = l.getState_StartY() * MIL;
  const y2 = l.getState_EndY() * MIL;
  const x1 = l.getState_StartX() * MIL;
  const x2 = l.getState_EndX() * MIL;
  if (lay === 2 && net === 'LLC_HVG' && ((Math.abs(y1 - 21.34) < 0.05 || Math.abs(y2 - 21.34) < 0.05) || (Math.abs(x1 - 60.16) < 0.05 || Math.abs(x2 - 60.16) < 0.05))) {
    delIds.push(l.getState_PrimitiveId());
  }
  if ((lay === 15 || lay === 16) && (net === 'V_PFC_400V' || net === 'HV_RECT_POS') && (Math.abs(y1 - 22.95) < 0.05 || Math.abs(y2 - 22.95) < 0.05)) {
    delIds.push(l.getState_PrimitiveId());
  }
}
if (delIds.length > 0) await eda.pcb_PrimitiveLine.delete(delIds);

for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const des = c.getState_Designator ? c.getState_Designator().trim() : '';
  if (des === 'D202') {
    await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(), { x: m(60.50), y: m(22.86) });
  }
  if (des === 'R601') {
    const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
    for (const p of pins || []) {
      await eda.pcb_PrimitivePad.modify(p.getState_PrimitiveId(), {
        pad: ['ELLIPSE', m(2.40), m(2.40)],
        hole: ['ROUND', m(1.20)],
      });
    }
  }
}

// Recreate D202 lines to y=22.86 and LLC_HVG horizontal segment at y=21.25 (clean clearance from BOTH via 20.60 and D202.2 22.86!)
const add = [
  { net: 'V_PFC_400V', lay: 15, x1: 57.85, y1: 22.86, x2: 57.85, y2: 19.80, w: 0.22 },
  { net: 'HV_RECT_POS', lay: 15, x1: 60.15, y1: 23.50, x2: 60.79, y2: 22.86, w: 0.18 },
  { net: 'HV_RECT_POS', lay: 15, x1: 60.79, y1: 22.86, x2: 63.15, y2: 22.86, w: 0.18 },
  { net: 'HV_RECT_POS', lay: 16, x1: 63.15, y1: 15.00, x2: 63.15, y2: 22.86, w: 0.18 },
  { net: 'LLC_HVG', lay: 2, x1: 61.00, y1: 19.70, x2: 60.16, y2: 20.54, w: 0.20 },
  { net: 'LLC_HVG', lay: 2, x1: 60.16, y1: 20.54, x2: 60.87, y2: 21.25, w: 0.20 },
  { net: 'LLC_HVG', lay: 2, x1: 60.87, y1: 21.25, x2: 66.33, y2: 21.25, w: 0.20 },
  { net: 'LLC_HVG', lay: 2, x1: 66.33, y1: 21.25, x2: 67.01, y2: 21.93, w: 0.20 },
];
for (const l of add) {
  await eda.pcb_PrimitiveLine.create(l.net, l.lay, m(l.x1), m(l.y1), m(l.x2), m(l.y2), m(l.w), false);
}

await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer([1, 15, 16, 2]);
const drcDetailed = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
const ratlines = await eda.pcb_Document.getRatlines({ limit: 200 });
const saved = await eda.pcb_Document.save();
// Read back R601 pad state directly in memory
let r601Readback = [];
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  if (c.getState_Designator && c.getState_Designator().trim() === 'R601') {
    const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
    for (const p of pins || []) {
      r601Readback.push({ num: p.getState_PadNumber(), hole: p.getState_Hole(), pad: p.getState_Pad() });
    }
  }
}
return { drcGroups: drcDetailed.groups, violations: drcDetailed.violations, ratCount: ratlines.total, saved, r601Readback };
