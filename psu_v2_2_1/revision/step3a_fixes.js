// Batch 3A: Sync updated BOM props + P0-1 (R505.1->AUX_SEC_12V) + P1-2 (U702/C704/C708->VOUT_31V5) + P1-5 (R601 & D202)
const MM_TO_MIL = 39.37007874015748;
const m = (v) => Math.round(v * MM_TO_MIL * 1000) / 1000;

await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await new Promise((r) => setTimeout(r, 800));

const log = {
  attrsUpdated: [],
  padsModified: [],
  linesDeleted: null,
  linesCreated: 0,
  viasMoved: [],
  viasCreated: 0,
  compsMoved: [],
  r601PadsEnlarged: [],
  rebuiltGroups: 0,
  drcDetailed: null,
  ratlines: null,
  saved: false,
};

// 1. Build designator -> component map
const allComps = await eda.pcb_PrimitiveComponent.getAll();
const compByDes = {};
for (const c of allComps) {
  const des = String(c.getState_Designator ? c.getState_Designator() : '').trim();
  if (des) compByDes[des] = c;
}

// Helper to get pins of a component
async function getPinsMap(des) {
  const c = compByDes[des];
  if (!c) throw new Error('Missing component: ' + des);
  const pid = c.getState_PrimitiveId();
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(pid);
  const byNum = {};
  for (const p of pins || []) {
    byNum[String(p.getState_PadNumber())] = p;
  }
  return { comp: c, pid, byNum };
}

// 2. Sync updated BOM attributes to PCB2
const ATTR_UPDATES = {
  R210: { supplier: 'LCSC', supplierId: 'C2904253', manufacturer: 'Milliohm(毫欧)', manufacturerId: 'HoJLR2512-3W-82mR-1%', Value: '82mΩ', lcscName: '82mΩ ±1% 3W' },
  R211: { supplier: 'LCSC', supplierId: 'C2904253', manufacturer: 'Milliohm(毫欧)', manufacturerId: 'HoJLR2512-3W-82mR-1%', Value: '82mΩ', lcscName: '82mΩ ±1% 3W' },
  R212: { supplier: 'LCSC', supplierId: 'C2904253', manufacturer: 'Milliohm(毫欧)', manufacturerId: 'HoJLR2512-3W-82mR-1%', Value: '82mΩ', lcscName: '82mΩ ±1% 3W' },
  R522: { supplier: 'LCSC', supplierId: 'C17633', manufacturer: 'UNI-ROYAL(厚声)', manufacturerId: '0805W8F3302T5E', Value: '33kΩ', lcscName: '厚膜电阻 33kΩ ±1%' },
  R604: { supplier: 'LCSC', supplierId: 'C17673', manufacturer: 'UNI-ROYAL(厚声)', manufacturerId: '0805W8F4701T5E', Value: '4.7kΩ', lcscName: '4.7kΩ ±1% 125mW 厚膜电阻' },
  R713: { supplier: 'LCSC', supplierId: 'C17414', manufacturer: 'UNI-ROYAL(厚声)', manufacturerId: '0805W8F1002T5E', Value: '10kΩ', lcscName: '厚膜电阻 10kΩ ±1%' },
  C704: { supplier: 'LCSC', supplierId: 'C13585', manufacturer: 'SAMSUNG(三星)', manufacturerId: 'CL31A106KBHNNNE', Value: '10uF', lcscName: '10uF ±10% 50V' },
  D701: { supplier: 'LCSC', supplierId: 'C16015', manufacturer: 'MDD(辰达半导体)', manufacturerId: 'SS36', Value: 'SS36', lcscName: '电压:60V 电流:3A' },
  R709: { supplier: 'LCSC', supplierId: 'C17633', manufacturer: 'UNI-ROYAL(厚声)', manufacturerId: '0805W8F3302T5E', Value: '33kΩ', lcscName: '厚膜电阻 33kΩ ±1%' },
  R710: { supplier: 'LCSC', supplierId: 'C17673', manufacturer: 'UNI-ROYAL(厚声)', manufacturerId: '0805W8F4701T5E', Value: '4.7kΩ', lcscName: '4.7kΩ ±1% 125mW 厚膜电阻' },
  R715: { supplier: 'LCSC', supplierId: 'C17506', manufacturer: 'UNI-ROYAL(厚声)', manufacturerId: '0805W8F1802T5E', Value: '18kΩ', lcscName: '18kΩ ±1% 125mW 厚膜电阻' },
  R716: { supplier: 'LCSC', supplierId: 'C17394', manufacturer: 'UNI-ROYAL(厚声)', manufacturerId: '0805W8F1601T5E', Value: '1.6kΩ', lcscName: '厚膜电阻 1.6kΩ ±1%' },
};

for (const [des, u] of Object.entries(ATTR_UPDATES)) {
  const c = compByDes[des];
  if (!c) throw new Error('Attr sync missing comp: ' + des);
  const pid = c.getState_PrimitiveId();
  const prevOther = (c.getState_OtherProperty ? c.getState_OtherProperty() : {}) || {};
  const nextOther = {
    ...prevOther,
    Value: u.Value,
    'LCSC Part Name': u.lcscName,
    'Supplier Part': u.supplierId,
    'Manufacturer Part': u.manufacturerId,
  };
  await eda.pcb_PrimitiveComponent.modify(pid, {
    supplier: u.supplier,
    supplierId: u.supplierId,
    manufacturer: u.manufacturer,
    manufacturerId: u.manufacturerId,
    otherProperty: nextOther,
  });
  log.attrsUpdated.push(des);
}

// 3. Pad network updates: P0-1 (R505.1 -> AUX_SEC_12V) & P1-2 (U702.1, C704.1, C708.1 -> VOUT_31V5)
for (const [des, pinNum, newNet] of [
  ['R505', '1', 'AUX_SEC_12V'],
  ['U702', '1', 'VOUT_31V5'],
  ['C704', '1', 'VOUT_31V5'],
  ['C708', '1', 'VOUT_31V5'],
]) {
  const { byNum } = await getPinsMap(des);
  const p = byNum[pinNum];
  if (!p) throw new Error(`Missing pad ${des}.${pinNum}`);
  await eda.pcb_PrimitivePad.modify(p.getState_PrimitiveId(), { net: newNet });
  log.padsModified.push(`${des}.${pinNum}->${newNet}`);
}

// 4. Delete obsolete tracks (keeping R510.1 VOUT_31V5 supply via add57b5f47739b3d intact!)
const DEL_LINE_IDS = [
  // P0-1 R505.1 end stub (only last 2 segments!)
  '77f068cbffb90c35', '0d1791ce60c371c3',
  // P1-2 C704.1 AUX_SEC_12V stub
  'd41001a4404083ad', '0c7262e365f447b3', '501529ab8a93a931',
  // P1-2 U702.1 AUX_SEC_12V stub + dead-end tail (4a243081f08b7768, 6b16a8552c67f02d)
  '5cbef4cae7ca7637', 'da2860ad7127c14e', 'afa98df59545ad8e', '6b16a8552c67f02d', '4a243081f08b7768',
  // P1-2 C708.1 AUX_SEC_12V pass-through segments
  'a9be42e00bb09986', '4d2438db4cf59c4b', '1ee27fe2e8822356', '10710edac9374a35',
  // P1-5 R601.1 & R601.2 old stubs
  '7cecf698e5ae207e',
  // P1-5 D202 pad1/pad2 old tracks
  '71a45c30314fb44a', '04368ad16b172d99',
  // P1-5 D202 clearance adjustments: LLC_HVG_DRV (L1/L16), LLC_BOOT (L2), LLC_HVG (L2)
  'bcd2e3a72d450bc6', 'fde45dd8ed4d835c', 'b06e018e10d6c158', '4f35dbf7501a085d',
  '3ea277ea8fd70e7a', 'f7b95c0c1442d15e', '915af48fb4581003', 'c7f03d9f1e4f8c32',
  '153b033f352d480d', '7836d176094afbbd', '22abac5583892abb', '6f501a23157d8f17',
  '1506a3f80f812a60', 'ee3022d9ec950747', '033596e893f94604', '782459262ab77b28',
  'f9a41f186de34323', '4004e04823c96556',
  '5a4dececd4abdedf', '78ce94c38a563dc9', 'f9db4bd90b924f2f', '1715ac0b887176c0',
];
log.linesDeleted = await eda.pcb_PrimitiveLine.delete(DEL_LINE_IDS);

// 5. Move via d272bad9461c8aa4 (LLC_HVG_DRV) south from (59.17, 21.73) to (59.17, 20.40)
await eda.pcb_PrimitiveVia.modify('d272bad9461c8aa4', { x: m(59.17), y: m(20.40) });
log.viasMoved.push('d272bad9461c8aa4->(59.17,20.40)');

// 6. Create new clean vias (0 VIP, >= 0.55mm from all mask openings)
const NEW_VIAS = [
  // P0-1 AUX_SEC_12V R505.1 -> U505.8
  { net: 'AUX_SEC_12V', x: 114.75, y: 24.00, d: 0.25, pad: 0.55 },
  { net: 'AUX_SEC_12V', x: 114.75, y: 8.50, d: 0.25, pad: 0.55 },
  // P1-2 VOUT_31V5 fan buck input fanout
  { net: 'VOUT_31V5', x: 111.25, y: 68.25, d: 0.30, pad: 0.60 }, // C708.1
  { net: 'VOUT_31V5', x: 114.75, y: 59.41, d: 0.30, pad: 0.60 }, // C704.1
  { net: 'VOUT_31V5', x: 122.59, y: 63.18, d: 0.30, pad: 0.60 }, // U702.1 #1
  { net: 'VOUT_31V5', x: 123.34, y: 63.18, d: 0.30, pad: 0.60 }, // U702.1 #2
  // P1-5 LLC_BOOT via near U301.16
  { net: 'LLC_BOOT', x: 65.40, y: 23.50, d: 0.25, pad: 0.55 },
];
for (const v of NEW_VIAS) {
  await eda.pcb_PrimitiveVia.create(v.net, m(v.x), m(v.y), m(v.d), m(v.pad));
  log.viasCreated += 1;
}

// 7. Create all replacement octilinear tracks
const NEW_LINES = [
  // P0-1 R505.1 (115.75,22.50) -> via (114.75,24.00) -> L1 -> via (114.75,8.50) -> (115.94,8.85)
  { net: 'AUX_SEC_12V', lay: 2, x1: 115.75, y1: 22.50, x2: 115.75, y2: 23.00, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 2, x1: 115.75, y1: 23.00, x2: 114.75, y2: 24.00, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 1, x1: 114.75, y1: 24.00, x2: 114.75, y2: 8.50, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 2, x1: 114.75, y1: 8.50, x2: 115.10, y2: 8.85, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 2, x1: 115.10, y1: 8.85, x2: 115.94, y2: 8.85, w: 0.25 },

  // P1-2 AUX_SEC_12V C708.1 bypass
  { net: 'AUX_SEC_12V', lay: 2, x1: 110.05, y1: 71.63, x2: 109.57, y2: 71.15, w: 0.22 },
  { net: 'AUX_SEC_12V', lay: 2, x1: 109.57, y1: 71.15, x2: 109.57, y2: 67.82, w: 0.22 },

  // P1-2 VOUT_31V5 fanouts
  { net: 'VOUT_31V5', lay: 2, x1: 111.50, y1: 69.75, x2: 111.50, y2: 68.50, w: 0.45 },
  { net: 'VOUT_31V5', lay: 2, x1: 111.50, y1: 68.50, x2: 111.25, y2: 68.25, w: 0.45 },
  { net: 'VOUT_31V5', lay: 2, x1: 115.75, y1: 60.91, x2: 115.75, y2: 60.41, w: 0.45 },
  { net: 'VOUT_31V5', lay: 2, x1: 115.75, y1: 60.41, x2: 114.75, y2: 59.41, w: 0.45 },
  { net: 'VOUT_31V5', lay: 2, x1: 123.34, y1: 64.93, x2: 123.34, y2: 63.18, w: 0.50 },
  { net: 'VOUT_31V5', lay: 2, x1: 123.34, y1: 63.18, x2: 122.59, y2: 63.18, w: 0.50 },

  // P1-5 R601 new connections at (96.75, 67.50) -> pads at (94.21, 67.50) & (99.29, 67.50)
  { net: 'AC_AUX_FUSED', lay: 2, x1: 94.21, y1: 67.50, x2: 93.54, y2: 67.50, w: 0.34 },
  { net: 'AC_AUX_FUSED', lay: 2, x1: 93.54, y1: 67.50, x2: 91.79, y2: 69.25, w: 0.34 },
  { net: 'AC_AUX_LIM', lay: 2, x1: 99.29, y1: 69.25, x2: 99.29, y2: 67.50, w: 0.34 },

  // P1-5 D202 at (60.50, 22.85) -> pads at (57.85, 22.85) & (63.15, 22.85)
  { net: 'V_PFC_400V', lay: 15, x1: 57.85, y1: 22.85, x2: 57.85, y2: 19.80, w: 0.22 },
  { net: 'HV_RECT_POS', lay: 15, x1: 60.15, y1: 23.50, x2: 60.80, y2: 22.85, w: 0.18 },
  { net: 'HV_RECT_POS', lay: 15, x1: 60.80, y1: 22.85, x2: 63.15, y2: 22.85, w: 0.18 },

  // P1-5 LLC_HVG_DRV rerouted to via (59.17, 20.40)
  { net: 'LLC_HVG_DRV', lay: 16, x1: 59.17, y1: 20.19, x2: 59.17, y2: 20.40, w: 0.20 },
  { net: 'LLC_HVG_DRV', lay: 1, x1: 54.10, y1: 21.30, x2: 55.00, y2: 20.40, w: 0.20 },
  { net: 'LLC_HVG_DRV', lay: 1, x1: 55.00, y1: 20.40, x2: 59.17, y2: 20.40, w: 0.20 },

  // P1-5 LLC_BOOT routed clean via L15 from (62.01,25.00) to (65.40,23.50) then L2 to U301.16 (67.01,23.20),
  // plus keep (59.41,25.40) connected to (62.01,25.00) cleanly!
  { net: 'LLC_BOOT', lay: 2, x1: 59.41, y1: 25.40, x2: 61.61, y2: 25.40, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 61.61, y1: 25.40, x2: 62.01, y2: 25.00, w: 0.17 },
  { net: 'LLC_BOOT', lay: 15, x1: 62.01, y1: 25.00, x2: 63.90, y2: 25.00, w: 0.17 },
  { net: 'LLC_BOOT', lay: 15, x1: 63.90, y1: 25.00, x2: 65.40, y2: 23.50, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 65.40, y1: 23.50, x2: 65.70, y2: 23.20, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 65.70, y1: 23.20, x2: 67.01, y2: 23.20, w: 0.17 },

  // P1-5 LLC_HVG lowered to y=21.10 avoiding D202.2
  { net: 'LLC_HVG', lay: 2, x1: 61.00, y1: 19.70, x2: 60.16, y2: 20.54, w: 0.20 },
  { net: 'LLC_HVG', lay: 2, x1: 60.16, y1: 20.54, x2: 60.72, y2: 21.10, w: 0.20 },
  { net: 'LLC_HVG', lay: 2, x1: 60.72, y1: 21.10, x2: 66.18, y2: 21.10, w: 0.20 },
  { net: 'LLC_HVG', lay: 2, x1: 66.18, y1: 21.10, x2: 67.01, y2: 21.93, w: 0.20 },
];
for (const l of NEW_LINES) {
  await eda.pcb_PrimitiveLine.create(l.net, l.lay, m(l.x1), m(l.y1), m(l.x2), m(l.y2), m(l.w), false);
  log.linesCreated += 1;
}

// 8. Move R601 to (96.75, 67.50) & enlarge THT drills 1.00 -> 1.20mm / pad 2.20 -> 2.40mm
const r601Pid = compByDes['R601'].getState_PrimitiveId();
await eda.pcb_PrimitiveComponent.modify(r601Pid, { x: m(96.75), y: m(67.50) });
log.compsMoved.push('R601->(96.75,67.50)');
const r601Pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(r601Pid);
for (const p of r601Pins || []) {
  const pid = p.getState_PrimitiveId();
  await eda.pcb_PrimitivePad.modify(pid, {
    pad: ['ELLIPSE', m(2.40), m(2.40)],
    hole: ['ROUND', m(1.20)],
  });
  log.r601PadsEnlarged.push(String(p.getState_PadNumber()));
}

// 9. Move D202 to (60.50, 22.85)
const d202Pid = compByDes['D202'].getState_PrimitiveId();
await eda.pcb_PrimitiveComponent.modify(d202Pid, { x: m(60.50), y: m(22.85) });
log.compsMoved.push('D202->(60.50,22.85)');

// 10. Rebuild pours & check DRC + Ratlines
const rebuilt = await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer([1, 15, 16, 2]);
log.rebuiltGroups = Array.isArray(rebuilt) ? rebuilt.length : 0;
log.drcDetailed = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
log.ratlines = await eda.pcb_Document.getRatlines({ limit: 200 });

const drcErrs = Array.isArray(log.drcDetailed) ? log.drcDetailed.length : (log.drcDetailed?.items?.length ?? log.drcDetailed?.total ?? -1);
const ratCount = Array.isArray(log.ratlines) ? log.ratlines.length : (log.ratlines?.items?.length ?? log.ratlines?.total ?? -1);
if (drcErrs === 0 && ratCount === 0) {
  log.saved = await eda.pcb_Document.save();
}
return log;
