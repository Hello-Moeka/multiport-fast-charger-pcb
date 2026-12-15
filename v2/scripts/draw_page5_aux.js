const PAGE_META = {
  projectId: '099b35b41b11c63c3bf0769109bce07031c7da3442f615eecf2baf4883ecb4a0',
  schematicName: 'Schematic2',
  pageName: 'P5',
  pageUuid: '8f2da9ab92bab852',
};

const t0 = Date.now();
const CODES = [
  'C2873264', 'C135307', 'C48986181', 'C54157512',
  'C107146', 'C107149', 'C113831',
  'C273994', 'C276305', 'C114540', 'C137568',
  'C131337',
];

await loadDevices(CODES);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 80, 1090, 'SHEET 5/5: 05_Aux_12V_Fan_LM5163 | 12V 散热风扇辅助降压电源 (14 器件, V2.1)');
await addText(PAGE_META, 80, 1050, '设计参数：LM5163DDAR (0.5A/0.75A限流, 适配12V 6010风扇<=0.20A) @ 500.6kHz (RON=60.4k) | SMNR6045-470MT 47uH | 22uF/25V X7R (C54157512)。');

// 1. U701 (LM5163DDAR) at center (680, 740)
const U701 = await placeComp(PAGE_META, 'C2873264', 680, 740, { rot: 0, designator: 'U701' });
await markNoConnect(PAGE_META, U701, ['6']); // Pin 6 = PGOOD (NC)

// Check U701 pin numbers & sides from lib_Symbol:
// Left (-55): 1=GND(+10), 2=VIN(0), 3=EN/UVLO(-10), 4=RON(-20)? Let's connect by exact byNum & side!
const pushOut = async (pinObj, type, net, dist) => {
  const dx = pinObj.side === 'left' ? -dist : (pinObj.side === 'right' ? dist : 0);
  const dy = pinObj.side === 'bottom' ? -dist : (pinObj.side === 'top' ? dist : 0);
  await wb.tiePinToFlag(PAGE_META, pinObj, type, net, dx, dy, 0, true);
};

// Pin 1 (GND) & Pin 9 (EP)
await pushOut(U701.byNum['1'], 'Ground', 'GND', 110);
await pushOut(U701.byNum['9'], 'Ground', 'GND', 45);

// Pin 2 (VIN) & Pin 3 (EN/UVLO) strapped to BUS_32V_FUSED
const vinBarX = U701.byNum['2'].x - 45;
wb.pin('BUS_32V_FUSED', U701.byNum['2']);
wb.pin('BUS_32V_FUSED', U701.byNum['3']);
wb.orth('BUS_32V_FUSED', U701.byNum['2'].x, U701.byNum['2'].y, vinBarX, U701.byNum['2'].y, true);
wb.orth('BUS_32V_FUSED', U701.byNum['3'].x, U701.byNum['3'].y, vinBarX, U701.byNum['3'].y, true);
wb.seg('BUS_32V_FUSED', vinBarX, Math.min(U701.byNum['2'].y, U701.byNum['3'].y), vinBarX, Math.max(U701.byNum['2'].y, U701.byNum['3'].y));
const pfVin = await placeNetFlag(PAGE_META, 'Power', 'BUS_32V_FUSED', vinBarX - 35, U701.byNum['2'].y + 25, 0);
wb.pt('BUS_32V_FUSED', pfVin.x, pfVin.y);
wb.orth('BUS_32V_FUSED', vinBarX, U701.byNum['2'].y, pfVin.x, pfVin.y, true);

// Pins 4 (RON), 5 (FB), 7 (BST), 8 (SW)
await wb.tieOutwardLabel(PAGE_META, U701.byNum['4'], 'AUX_RON', 45);
await wb.tieOutwardLabel(PAGE_META, U701.byNum['5'], 'AUX_FB',  45);
await wb.tieOutwardLabel(PAGE_META, U701.byNum['7'], 'AUX_BST', 90);
await wb.tieOutwardLabel(PAGE_META, U701.byNum['8'], 'AUX_SW',  45);

// 2. Input Caps C701, C702 (2.2uF/100V) on left block (x=280..360, y=740)
const pfBusIn = await placeNetFlag(PAGE_META, 'Power', 'BUS_32V_FUSED', 280, 860, 0);
wb.pt('BUS_32V_FUSED', pfBusIn.x, pfBusIn.y);
wb.seg('BUS_32V_FUSED', 280, 825, 360, 825);
wb.orth('BUS_32V_FUSED', 280, 825, pfBusIn.x, pfBusIn.y, false);
wb.seg('GND', 280, 655, 360, 655);
const gfIn = await placeNetFlag(PAGE_META, 'Ground', 'GND', 280, 620, 0);
wb.pt('GND', gfIn.x, gfIn.y);
wb.orth('GND', 280, 655, gfIn.x, gfIn.y, false);

for (const [des, cx] of [['C701', 280], ['C702', 360]]) {
  const cap = await placeVertical(PAGE_META, 'C48986181', cx, 740, '1', { designator: des });
  wb.pin('BUS_32V_FUSED', cap.byNum['1']);
  wb.pin('GND', cap.byNum['2']);
  wb.orth('BUS_32V_FUSED', cap.byNum['1'].x, cap.byNum['1'].y, cap.byNum['1'].x, 825, false);
  wb.orth('GND', cap.byNum['2'].x, cap.byNum['2'].y, cap.byNum['2'].x, 655, false);
}

// 3. RON Resistor R701 (60.4k) & BST Cap C705 (2.2nF)
const R701 = await placeVertical(PAGE_META, 'C273994', 450, 740, '1', { designator: 'R701' });
await wb.tieOutwardLabel(PAGE_META, R701.byNum['1'], 'AUX_RON', 30, 'up');
await wb.tiePinToFlag(PAGE_META, R701.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

const C705 = await placeHoriz(PAGE_META, 'C107146', 920, 830, '1', { designator: 'C705' });
await wb.tieOutwardLabel(PAGE_META, C705.byNum['1'], 'AUX_SW',  35, 'left');
await wb.tieOutwardLabel(PAGE_META, C705.byNum['2'], 'AUX_BST', 35, 'right');

// 4. Inductor L701 (47uH SMNR6045-470MT) & Output Filter C703, C704 (22uF/25V X7R)
const L701 = await placeHoriz(PAGE_META, 'C135307', 920, 740, '1', { designator: 'L701' });
await wb.tieOutwardLabel(PAGE_META, L701.byNum['1'], 'AUX_SW', 40, 'left');
wb.pin('FAN_12V', L701.byNum['2']);
wb.seg('FAN_12V', L701.byNum['2'].x, L701.byNum['2'].y, 1140, 740);
wb.orth('FAN_12V', 1040, 740, 1040, 825, false);
wb.seg('FAN_12V', 1040, 825, 1140, 825);
const pfFan = await placeNetFlag(PAGE_META, 'Power', 'FAN_12V', 1040, 860, 0);
wb.pt('FAN_12V', pfFan.x, pfFan.y);
wb.orth('FAN_12V', 1040, 825, pfFan.x, pfFan.y, false);

wb.seg('GND', 1040, 655, 1140, 655);
const gfOut = await placeNetFlag(PAGE_META, 'Ground', 'GND', 1040, 620, 0);
wb.pt('GND', gfOut.x, gfOut.y);
wb.orth('GND', 1040, 655, gfOut.x, gfOut.y, false);

for (const [des, cx] of [['C703', 1040], ['C704', 1140]]) {
  const cap = await placeVertical(PAGE_META, 'C54157512', cx, 740, '1', { designator: des });
  wb.pin('FAN_12V', cap.byNum['1']);
  wb.pin('GND', cap.byNum['2']);
  wb.orth('FAN_12V', cap.byNum['1'].x, cap.byNum['1'].y, cap.byNum['1'].x, 825, false);
  wb.orth('GND', cap.byNum['2'].x, cap.byNum['2'].y, cap.byNum['2'].x, 655, false);
}

// 5. Feedback Divider R702 (453k) & R703 (49.9k) + COT Ripple Network (R704 220k, C706 3.3nF, C707 56pF)
const R702 = await placeVertical(PAGE_META, 'C276305', 1240, 800, '1', { designator: 'R702' });
const R703 = await placeVertical(PAGE_META, 'C114540', 1240, 670, '1', { designator: 'R703' });
await wb.tiePinToFlag(PAGE_META, R702.byNum['1'], 'Power', 'FAN_12V', 0, 30, 0, false);
wb.pin('AUX_FB', R702.byNum['2']);
wb.pin('AUX_FB', R703.byNum['1']);
wb.orth('AUX_FB', R702.byNum['2'].x, R702.byNum['2'].y, R703.byNum['1'].x, R703.byNum['1'].y, false);
wb.seg('AUX_FB', 1170, 735, 1240, 735);
wb.label('AUX_FB', 1200, 735, 0);
await wb.tiePinToFlag(PAGE_META, R703.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

// Ripple network below: R704 (AUX_SW -> AUX_RIPPLE), C706 (AUX_RIPPLE -> FAN_12V), C707 (AUX_RIPPLE -> AUX_FB)
const R704 = await placeHoriz(PAGE_META, 'C137568', 560, 500, '1', { designator: 'R704' });
await wb.tieOutwardLabel(PAGE_META, R704.byNum['1'], 'AUX_SW', 40, 'left');
wb.pin('AUX_RIPPLE', R704.byNum['2']);

const C706 = await placeHoriz(PAGE_META, 'C107149', 700, 540, '1', { designator: 'C706' });
wb.pin('AUX_RIPPLE', C706.byNum['1']);
await wb.tiePinToFlag(PAGE_META, C706.byNum['2'], 'Power', 'FAN_12V', 35, 25, 0, true);

const C707 = await placeHoriz(PAGE_META, 'C113831', 700, 460, '1', { designator: 'C707' });
wb.pin('AUX_RIPPLE', C707.byNum['1']);
await wb.tieOutwardLabel(PAGE_META, C707.byNum['2'], 'AUX_FB', 40, 'right');

wb.orth('AUX_RIPPLE', R704.byNum['2'].x, R704.byNum['2'].y, 635, 500, true);
wb.seg('AUX_RIPPLE', 635, 460, 635, 540);
wb.orth('AUX_RIPPLE', 635, 540, C706.byNum['1'].x, C706.byNum['1'].y, true);
wb.orth('AUX_RIPPLE', 635, 460, C707.byNum['1'].x, C707.byNum['1'].y, true);
wb.label('AUX_RIPPLE', 605, 500, 0);

// 6. Fan Socket J701 (B2B-PH-K-S(LF)(SN), PH2.0-2P) at x=1420, y=740
const J701 = await placeComp(PAGE_META, 'C131337', 1420, 740, { rot: 0, designator: 'J701' });
await wb.tiePinToFlag(PAGE_META, J701.byNum['1'], 'Ground', 'GND',     55,  25, 0, true);
await wb.tiePinToFlag(PAGE_META, J701.byNum['2'], 'Power',  'FAN_12V', 55, -25, 0, true);

const flushRes = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 25000 });
await sleep(1500);

return {
  page: 'P5',
  elapsedMs: Date.now() - t0,
  flushRes,
};
