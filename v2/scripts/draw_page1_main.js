const PAGE_META = {
  projectId: '099b35b41b11c63c3bf0769109bce07031c7da3442f615eecf2baf4883ecb4a0',
  schematicName: 'Schematic2',
  pageName: 'P1',
  pageUuid: '1bf57b82c95745ad',
};

const t0 = Date.now();
const CODES = ['C428722', 'C720195', 'C3039953', 'C437638', 'C48986181', 'C84376', 'C136374', 'C136390'];
await loadDevices(CODES);
await clearPageSource(PAGE_META);

const wb = new WireBuilder();

// Title & Warning
await addText(PAGE_META, 80, 1090, 'SHEET 1/5: 01_Main_Input_Protection | 31.5V 输入总保护与六路分路熔断 (V2.0)');
await addText(PAGE_META, 80, 1050, '【安全提示】31.5V 直流输入，建议先接好 XT60 再上电，避免强电源带电热插拔（方案 C 整板 2,260uF，Sim-1 短线浪涌 997A / F1401 I2t 30.6%）。');
await addText(PAGE_META, 80, 1015, '说明：保留 40A 一次性总熔断 + SMCJ33A (C3039953) 钳位 + 6路独立 2410 快断分路保险丝（C口 10A JFC2410-2100FS / A口 8A JFC2410-1800TS）。');

const BUS_Y = 860;
const GND_Y = 540;

// 1. Input Connector J1401 (XT60PW-F)
const J1401 = await placeComp(PAGE_META, 'C428722', 180, 820, { rot: 180, designator: 'J1401' });
const jPlus = J1401.byNum['3'];
const jMinus = J1401.byNum['4'];
await markNoConnect(PAGE_META, J1401, ['1', '2']);
wb.pin('MAIN_IN_RAW', jPlus);
wb.pin('GND', jMinus);

// 2. Main Fuse F1401 (40A 72VDC)
const F1401 = await placeComp(PAGE_META, 'C720195', 360, BUS_Y, { rot: 0, designator: 'F1401' });
const f1In = F1401.byNum['1'].x <= F1401.byNum['2'].x ? F1401.byNum['1'] : F1401.byNum['2'];
const f1Out = f1In.num === '1' ? F1401.byNum['2'] : F1401.byNum['1'];
wb.pin('MAIN_IN_RAW', f1In);
wb.pin('BUS_32V_FUSED', f1Out);

// Wire J1401 '+' -> F1401 pin 1
wb.orth('MAIN_IN_RAW', jPlus.x, jPlus.y, f1In.x, f1In.y, true);
wb.label('MAIN_IN_RAW', 290, jPlus.y, 0);

// Wire J1401 '-' safely around top-left to GND spine (y=540) without crossing jPlus
const gndLoopY = Math.max(jMinus.y + 80, 920);
wb.poly('GND', [
  [jMinus.x, jMinus.y],
  [jMinus.x + 25, jMinus.y],
  [jMinus.x + 25, gndLoopY],
  [120, gndLoopY],
  [120, GND_Y],
  [840, GND_Y],
]);
const gfMain = await placeNetFlag(PAGE_META, 'Ground', 'GND', 120, 490, 0);
wb.pt('GND', gfMain.x, gfMain.y);
wb.orth('GND', 120, GND_Y, gfMain.x, gfMain.y, false);

// Main BUS_32V_FUSED horizontal spine from F1401.2 to x=940
wb.orth('BUS_32V_FUSED', f1Out.x, f1Out.y, 940, BUS_Y, true);
const pfBus = await placeNetFlag(PAGE_META, 'Power', 'BUS_32V_FUSED', 420, 920, 0);
wb.pt('BUS_32V_FUSED', pfBus.x, pfBus.y);
wb.orth('BUS_32V_FUSED', 420, BUS_Y, pfBus.x, pfBus.y, false);

// Protection & Bulk Caps between BUS_Y (860) and GND_Y (540)
// NOTE: C3039953 Pin 1 = K (Cathode), Pin 2 = A (Anode)
const D1401 = await placeVertical(PAGE_META, 'C3039953', 480, 700, '1', { designator: 'D1401' }); // Pin 1 (K) UP -> BUS, Pin 2 (A) DOWN -> GND
wb.pin('BUS_32V_FUSED', D1401.byNum['1']);
wb.pin('GND', D1401.byNum['2']);
wb.orth('BUS_32V_FUSED', D1401.byNum['1'].x, D1401.byNum['1'].y, D1401.byNum['1'].x, BUS_Y, false);
wb.orth('GND', D1401.byNum['2'].x, D1401.byNum['2'].y, D1401.byNum['2'].x, GND_Y, false);

for (const [des, code, xPos] of [
  ['C1404', 'C437638', 560],
  ['C1405', 'C437638', 640],
  ['C1402', 'C48986181', 715],
  ['C1403', 'C48986181', 780],
]) {
  const cap = await placeVertical(PAGE_META, code, xPos, 700, '1', { designator: des });
  wb.pin('BUS_32V_FUSED', cap.byNum['1']);
  wb.pin('GND', cap.byNum['2']);
  wb.orth('BUS_32V_FUSED', cap.byNum['1'].x, cap.byNum['1'].y, cap.byNum['1'].x, BUS_Y, false);
  wb.orth('GND', cap.byNum['2'].x, cap.byNum['2'].y, cap.byNum['2'].x, GND_Y, false);
}

// R1401 + R1402 Bleed Divider
const R1401 = await placeVertical(PAGE_META, 'C84376', 840, 770, '1', { designator: 'R1401' });
const R1402 = await placeVertical(PAGE_META, 'C84376', 840, 630, '1', { designator: 'R1402' });
wb.pin('BUS_32V_FUSED', R1401.byNum['1']);
wb.pin('MAIN_BLEED_MID', R1401.byNum['2']);
wb.pin('MAIN_BLEED_MID', R1402.byNum['1']);
wb.pin('GND', R1402.byNum['2']);
wb.orth('BUS_32V_FUSED', R1401.byNum['1'].x, R1401.byNum['1'].y, R1401.byNum['1'].x, BUS_Y, false);
wb.orth('MAIN_BLEED_MID', R1401.byNum['2'].x, R1401.byNum['2'].y, R1402.byNum['1'].x, R1402.byNum['1'].y, false);
wb.label('MAIN_BLEED_MID', 840, r3((R1401.byNum['2'].y + R1402.byNum['1'].y) / 2), 0);
wb.orth('GND', R1402.byNum['2'].x, R1402.byNum['2'].y, R1402.byNum['2'].x, GND_Y, false);

// 3. Branch Fuses (F801..F1301) on vertical spine x=940
await addText(PAGE_META, 960, 960, '6 路独立分支快断保险丝 (Type-C 140W 升级 10A / Type-A 8A)');
const branches = [
  { des: 'F801',  code: 'C136374', net: 'C1_VIN', y: 900 },
  { des: 'F901',  code: 'C136374', net: 'C2_VIN', y: 810 },
  { des: 'F1001', code: 'C136374', net: 'C3_VIN', y: 720 },
  { des: 'F1101', code: 'C136374', net: 'C4_VIN', y: 630 },
  { des: 'F1201', code: 'C136390', net: 'A1_VIN', y: 540 },
  { des: 'F1301', code: 'C136390', net: 'A2_VIN', y: 450 },
];

wb.seg('BUS_32V_FUSED', 940, 900, 940, 450);
for (const b of branches) {
  const f = await placeComp(PAGE_META, b.code, 1080, b.y, { rot: 0, designator: b.des });
  const pinLeft = f.byNum['1'].x <= f.byNum['2'].x ? f.byNum['1'] : f.byNum['2'];
  const pinRight = pinLeft.num === '1' ? f.byNum['2'] : f.byNum['1'];
  wb.pin('BUS_32V_FUSED', pinLeft);
  wb.orth('BUS_32V_FUSED', 940, b.y, pinLeft.x, pinLeft.y, true);
  await wb.tiePinToFlag(PAGE_META, pinRight, 'Power', b.net, 100, 20, 0, true);
}

const flushRes = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 15000 });
await sleep(1800);

await eda.dmt_EditorControl.openDocument(PAGE_META.pageUuid);
await sleep(1200);
const drc = await eda.sch_Drc.check(true, false, true);
const nl = await eda.sch_Netlist.getNetlist('JLCEDA');

return {
  elapsedMs: Date.now() - t0,
  flushRes,
  d1401Pins: { k: D1401.byNum['1'], a: D1401.byNum['2'] },
  j1401Pins: { plus: jPlus, minus: jMinus },
  drcCount: Array.isArray(drc) ? drc.length : drc,
  drc,
  compCount: Object.keys(JSON.parse(nl).components || {}).length,
};
