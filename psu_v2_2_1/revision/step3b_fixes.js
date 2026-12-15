// Batch 3B + 3C: R=2.20mm Rounded Corners + 4-Corner Keepouts + L6 Windows + AC_L_IN/AC_N_FILT Outer Reinforcements + Rebuild & Save
const MM_TO_MIL = 39.37007874015748;
const m = (v) => Math.round(v * MM_TO_MIL * 1000) / 1000;

await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await new Promise((r) => setTimeout(r, 800));

const log = {
  outlineUpdated: false,
  keepoutsCreated: 0,
  l6FillsCreated: 0,
  acPoursCreated: 0,
  acViasCreated: 0,
  rebuiltGroups: 0,
  drcDetailed: null,
  ratlines: null,
  saved: false,
};

// 1. P1-4 Board Outline Fillet R=2.20mm (86.614 mil) matching v2.0.2
const OUTLINE_PATH = [
  86.614, 0, 'L', 5818.898, 0, 'ARC', 90, 5905.512, 86.614,
  'L', 5905.512, 3850.394, 'ARC', 90, 5818.898, 3937.008,
  'L', 86.614, 3937.008, 'ARC', 90, 0, 3850.394,
  'L', 0, 86.614, 'ARC', 90, 86.614, 0,
];
const outlineMp = eda.pcb_MathPolygon.createPolygon(OUTLINE_PATH);
await eda.pcb_PrimitivePolyline.modify('cd15d94a4128fa75', { polygon: outlineMp });
log.outlineUpdated = true;

// 2. P1-4 Corner NPTH mounting hole keepouts (all 4 copper layers: L1, L15, L16, L2; rule [6, 7] = NO_FILLS + NO_POURS)
const KEEPOUTS = [["KO_CORNER_BL", [370.079, 177.165, "L", 366.372, 214.801, 355.394, 250.99, 337.567, 284.342, 313.576, 313.576, 284.342, 337.567, 250.99, 355.394, 214.801, 366.372, 177.165, 370.079, 139.53, 366.372, 103.341, 355.394, 69.988, 337.567, 40.755, 313.576, 16.764, 284.342, -1.063, 250.99, -12.041, 214.801, -15.748, 177.165, -12.041, 139.53, -1.063, 103.341, 16.764, 69.988, 40.755, 40.755, 69.988, 16.764, 103.341, -1.063, 139.53, -12.041, 177.165, -15.748, 214.801, -12.041, 250.99, -1.063, 284.342, 16.764, 313.576, 40.755, 337.567, 69.988, 355.394, 103.341, 366.372, 139.53, 370.079, 177.165]], ["KO_CORNER_TL", [393.701, 3759.843, "L", 389.54, 3802.086, 377.218, 3842.707, 357.208, 3880.143, 330.279, 3912.956, 297.466, 3939.885, 260.03, 3959.895, 219.409, 3972.217, 177.165, 3976.378, 134.921, 3972.217, 94.301, 3959.895, 56.865, 3939.885, 24.052, 3912.956, -2.877, 3880.143, -22.887, 3842.707, -35.209, 3802.086, -39.37, 3759.843, -35.209, 3717.599, -22.887, 3676.978, -2.877, 3639.542, 24.052, 3606.729, 56.865, 3579.8, 94.301, 3559.79, 134.921, 3547.468, 177.165, 3543.307, 219.409, 3547.468, 260.03, 3559.79, 297.466, 3579.8, 330.279, 3606.729, 357.208, 3639.542, 377.218, 3676.978, 389.54, 3717.599, 393.701, 3759.843]], ["KO_CORNER_BR", [5921.26, 177.165, "L", 5917.553, 214.801, 5906.575, 250.99, 5888.748, 284.342, 5864.757, 313.576, 5835.523, 337.567, 5802.171, 355.394, 5765.982, 366.372, 5728.346, 370.079, 5690.711, 366.372, 5654.522, 355.394, 5621.17, 337.567, 5591.936, 313.576, 5567.945, 284.342, 5550.118, 250.99, 5539.14, 214.801, 5535.433, 177.165, 5539.14, 139.53, 5550.118, 103.341, 5567.945, 69.988, 5591.936, 40.755, 5621.17, 16.764, 5654.522, -1.063, 5690.711, -12.041, 5728.346, -15.748, 5765.982, -12.041, 5802.171, -1.063, 5835.523, 16.764, 5864.757, 40.755, 5888.748, 69.988, 5906.575, 103.341, 5917.553, 139.53, 5921.26, 177.165]], ["KO_CORNER_TR", [5909.449, 3759.843, "L", 5905.969, 3795.174, 5895.663, 3829.147, 5878.928, 3860.458, 5856.405, 3887.901, 5828.962, 3910.424, 5797.651, 3927.159, 5763.678, 3937.465, 5728.346, 3940.945, 5693.015, 3937.465, 5659.042, 3927.159, 5627.731, 3910.424, 5600.288, 3887.901, 5577.765, 3860.458, 5561.03, 3829.147, 5550.724, 3795.174, 5547.244, 3759.843, 5550.724, 3724.511, 5561.03, 3690.538, 5577.765, 3659.227, 5600.288, 3631.784, 5627.731, 3609.261, 5659.042, 3592.526, 5693.015, 3582.22, 5728.346, 3578.74, 5763.678, 3582.22, 5797.651, 3592.526, 5828.962, 3609.261, 5856.405, 3631.784, 5878.928, 3659.227, 5895.663, 3690.538, 5905.969, 3724.511, 5909.449, 3759.843]]];
for (const [kname, flat] of KEEPOUTS) {
  const kmp = eda.pcb_MathPolygon.createPolygon(flat);
  for (const lay of [1, 15, 16, 2]) {
    await eda.pcb_PrimitiveRegion.create(lay, kmp, [6, 7], `${kname}_L${lay}`, 0, false);
    log.keepoutsCreated += 1;
  }
}

// 3. P1-3 Extended L6 Bottom Soldermask Openings on VOUT_31V5 (strictly interior, >=0.55mm from all vias & pads; Top L5 stays 0)
const NEW_L6_FILLS = [{"area": 4.5, "bounds": [121.22, 46.85, 123.83, 49.46], "flat": [4772.357, 1844.614, "L", 4774.467, 1947.204, 4799.008, 1925.578, 4832.363, 1921.011, 4865.053, 1933.88, 4873.917, 1944.781, 4875.226, 1846.46, 4852.103, 1860.946, 4823.387, 1866.095, 4794.886, 1859.862, 4772.357, 1844.614]}, {"area": 5.81, "bounds": [118.05, 41.76, 122.48, 44.81], "flat": [4768.476, 1644.814, "L", 4754.703, 1656.11, 4732.282, 1655.023, 4723.408, 1647.315, 4711.891, 1659.695, 4668.404, 1660.118, 4647.597, 1694.8, 4661.282, 1708.462, 4707.327, 1705.38, 4723.715, 1715.467, 4728.238, 1724.136, 4727.507, 1764.143, 4822.136, 1669.163, 4794.886, 1663.012, 4768.476, 1644.814]}];
for (const f of NEW_L6_FILLS) {
  const mp = eda.pcb_MathPolygon.createPolygon(f.flat);
  await eda.pcb_PrimitiveFill.create(6, mp, '', 0, 10, false);
  log.l6FillsCreated += 1;
}

// 4. P1-3 AC_L_IN & AC_N_FILT outer-layer (L1 & L2 1oz) copper pour reinforcements (preserveSilos=false) + stitching vias
const AC_POURS = [
  { net: 'AC_L_IN', lay: 1, name: 'POUR_V221_AC_L_IN_L1_REINF', flat: [m(0.75), m(8.0), 'L', m(12.5), m(8.0), m(12.5), m(79.5), m(0.75), m(79.5), m(0.75), m(8.0)] },
  { net: 'AC_L_IN', lay: 2, name: 'POUR_V221_AC_L_IN_L2_SOUTH', flat: [m(0.75), m(8.0), 'L', m(12.5), m(8.0), m(12.5), m(46.0), m(0.75), m(46.0), m(0.75), m(8.0)] },
  { net: 'AC_L_IN', lay: 2, name: 'POUR_V221_AC_L_IN_L2_NORTH', flat: [m(0.75), m(57.0), 'L', m(12.5), m(57.0), m(12.5), m(79.5), m(0.75), m(79.5), m(0.75), m(57.0)] },
  { net: 'AC_N_FILT', lay: 1, name: 'POUR_V221_AC_N_FILT_L1_REINF', flat: [m(14.5), m(22.5), 'L', m(28.5), m(22.5), m(28.5), m(99.0), m(14.5), m(99.0), m(14.5), m(22.5)] },
  { net: 'AC_N_FILT', lay: 2, name: 'POUR_V221_AC_N_FILT_L2_SOUTH', flat: [m(14.5), m(23.5), 'L', m(28.5), m(23.5), m(28.5), m(58.0), m(14.5), m(58.0), m(14.5), m(23.5)] },
  { net: 'AC_N_FILT', lay: 2, name: 'POUR_V221_AC_N_FILT_L2_NORTH', flat: [m(14.5), m(65.0), 'L', m(28.5), m(65.0), m(28.5), m(99.0), m(14.5), m(99.0), m(14.5), m(65.0)] },
];
for (const p of AC_POURS) {
  const mp = eda.pcb_MathPolygon.createPolygon(p.flat);
  await eda.pcb_PrimitivePour.create(p.net, p.lay, mp, 'solid', false, p.name, 50, 8, false);
  log.acPoursCreated += 1;
}

const AC_VIAS = [
  ...[[1.5, 10], [1.5, 42], [1.5, 44], [1.5, 46], [1.5, 48], [1.5, 50], [1.5, 52], [1.5, 54], [1.5, 74]].map(([x, y]) => ({ net: 'AC_L_IN', x, y })),
  ...[[15.0, 32], [15.0, 34], [15.0, 38], [15.0, 40], [15.0, 46], [15.0, 54], [15.0, 56], [15.0, 72], [16.0, 88]].map(([x, y]) => ({ net: 'AC_N_FILT', x, y })),
];
for (const v of AC_VIAS) {
  await eda.pcb_PrimitiveVia.create(v.net, m(v.x), m(v.y), m(0.30), m(0.60));
  log.acViasCreated += 1;
}

// 5. Batch 3C: Rebuild all 4 copper layers, check DRC & Ratlines, and Save
const rebuilt = await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer([1, 15, 16, 2]);
log.rebuiltGroups = Array.isArray(rebuilt) ? rebuilt.length : 0;
log.drcDetailed = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
log.ratlines = await eda.pcb_Document.getRatlines({ limit: 200 });
log.saved = await eda.pcb_Document.save();
return log;
