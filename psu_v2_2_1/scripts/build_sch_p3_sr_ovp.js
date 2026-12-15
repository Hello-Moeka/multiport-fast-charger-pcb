// Sheet 3/4: P3_SR_Output_OVP (Designators 400-599 + HS3, v2.2)
const PAGE_META = {
  projectId: 'ac5ac2ddc95f7acb55cd30bc8da5ff1c73b3dad4c5d051d6f4fd869897336ed2',
  schematicName: 'Schematic2',
  pageName: 'P3_SR_Output_OVP',
  pageUuid: '68e64f5c8d73aaf3',
};

const CODES_P3 = [
  'C5365715', 'C341726', 'C46550451', 'C53330120', 'C720917', 'C4944118',
  'PROJ:J401_WIRE_DC_4P', 'C181103', 'C79882', 'C118963', 'PROJ:RS8652XK_SINGLE', 'C5805820', 'C20526',
  'C479760', 'C81598', 'C4697',
  'C47019', 'C9189', 'C17513', 'C17521', 'C17414', 'C49678', 'C15850', 'C83170',
  'C17587', 'C32136', 'C17497', 'C17526', 'C17673', 'C17633', 'C17709',
  'C17442', 'C149504', 'C17474', 'C17609', 'C17630', 'C107149', 'C28323', 'C1790',
];

await loadDevices(CODES_P3);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 90, 1120, 'SHEET 3/4: P3_SR_Output_OVP (v2.2.1) | 双路同步整流、5×固态电容阵、U506独立基准OCP+RC补偿与OTP/OVP');
await addText(PAGE_META, 90, 1090, 'v2.2.1终审修订：R505.1由VOUT_31V5改接AUX_SEC_12V解除18V死锁；R522=33k(C17633)将L6599AD Pin8 DIS钳位3.45V(<5V上限)。');

// =========================================================================
// BLOCK 1 (Upper-Left, x=105..735, y=580..1030): Dual Synchronous Rectifier
// =========================================================================
const Y_SR_TOP = 1000;
const Y_SR_GATE = 930;
const Y_SR_GND = 595;

const U401 = await placeComp(PAGE_META, 'C5365715', 380, 785, { rot: 0, designator: 'U401' });

wb.seg('SGND', 110, Y_SR_GND, 735, Y_SR_GND);
const sgSr = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 380, 565, 0);
wb.flagPt(sgSr);
wb.orth('SGND', 380, Y_SR_GND, sgSr.x, sgSr.y, false);

// --- Arm B (Left: x=110..335) ---
wb.seg('SR_DRAIN_B', 110, Y_SR_TOP, 300, Y_SR_TOP);
wb.label('SR_DRAIN_B', 200, Y_SR_TOP, 0);

const R402 = await placeVertical(PAGE_META, 'C47019', 110, 880, '1', { designator: 'R402' }); // 10R 1W 2512
const C413 = await placeVertical(PAGE_META, 'C9189', 110, 710, '1', { designator: 'C413' }); // 470pF 1kV 1206
wb.connectPins('SR_DRAIN_B', R402.byNum['1'], { x: 110, y: Y_SR_TOP }, false);
wb.connectPins('SR_SNUB_B', R402.byNum['2'], C413.byNum['1'], false, true);
wb.connectPins('SGND', C413.byNum['2'], { x: 110, y: Y_SR_GND }, false);

const Q403 = await placeComp(PAGE_META, 'C341726', 170, 845, { rot: 0, designator: 'Q403' });
const Q404 = await placeComp(PAGE_META, 'C341726', 250, 845, { rot: 0, designator: 'Q404' });
const R407 = await placeVertical(PAGE_META, 'C17521', 140, 890, '1', { designator: 'R407' });
const R408 = await placeVertical(PAGE_META, 'C17521', 220, 890, '1', { designator: 'R408' });
const R412 = await placeVertical(PAGE_META, 'C17414', 320, 690, '1', { designator: 'R412' }); // v2.1 P2: B-phase SR_GATE_B pull-down

wb.connectPins('SR_DRAIN_B', Q403.byNum['2'], { x: 170, y: Y_SR_TOP }, false);
wb.connectPins('SR_DRAIN_B', Q404.byNum['2'], { x: 250, y: Y_SR_TOP }, false);
wb.connectPins('SGND', Q403.byNum['3'], { x: 170, y: Y_SR_GND }, false);
wb.connectPins('SGND', Q404.byNum['3'], { x: 250, y: Y_SR_GND }, false);

wb.connectPins('SR_GATE_B1', R407.byNum['2'], Q403.byNum['1'], false, true);
wb.connectPins('SR_GATE_B2', R408.byNum['2'], Q404.byNum['1'], false, true);

wb.pin('SR_GATE_B', U401.byNum['1']);
wb.pin('SR_GATE_B', R407.byNum['1']);
wb.pin('SR_GATE_B', R408.byNum['1']);
wb.pin('SR_GATE_B', R412.byNum['1']);
wb.poly('SR_GATE_B', [[345, 800], [320, 800], [320, Y_SR_GATE], [140, Y_SR_GATE], [140, R407.byNum['1'].y]]);
wb.seg('SR_GATE_B', 220, R408.byNum['1'].y, 220, Y_SR_GATE);
wb.seg('SR_GATE_B', 320, R412.byNum['1'].y, 320, 800);
wb.label('SR_GATE_B', 275, Y_SR_GATE, 0);
wb.connectPins('SGND', R412.byNum['2'], { x: 320, y: Y_SR_GND }, false);

// TEA2096T Pin 3 (DSB, 200V): low-impedance direct Kelvin connection to SR_DRAIN_B (no R404/ZD402)
wb.pin('SR_DRAIN_B', U401.byNum['3']);
wb.poly('SR_DRAIN_B', [[U401.byNum['3'].x, U401.byNum['3'].y], [300, U401.byNum['3'].y], [300, Y_SR_TOP]]);
wb.label('SR_DRAIN_B', 300, 850, 90);

wb.pin('SGND', U401.byNum['2']);
wb.pin('SGND', U401.byNum['4']);
wb.poly('SGND', [[345, 790], [335, 790], [335, Y_SR_GND]]);
wb.seg('SGND', 335, 770, 345, 770);

// --- Arm A (Right: x=425..665) ---
wb.seg('SR_DRAIN_A', 465, Y_SR_TOP, 650, Y_SR_TOP);
wb.label('SR_DRAIN_A', 555, Y_SR_TOP, 0);

wb.pin('SGND', U401.byNum['5']);
wb.poly('SGND', [[415, 770], [425, 770], [425, Y_SR_GND]]);

wb.pin('AUX_SEC_12V', U401.byNum['7']);
wb.poly('AUX_SEC_12V', [[415, 790], [425, 790], [425, 855]]);
const pfSrVcc = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 425, 875, 0);
wb.flagPt(pfSrVcc);
wb.orth('AUX_SEC_12V', 425, 855, pfSrVcc.x, pfSrVcc.y, false);

// TEA2096T Pin 6 (DSA, 200V): low-impedance direct Kelvin connection to SR_DRAIN_A (no R403/ZD401)
wb.pin('SR_DRAIN_A', U401.byNum['6']);
wb.poly('SR_DRAIN_A', [[U401.byNum['6'].x, U401.byNum['6'].y], [465, U401.byNum['6'].y], [465, Y_SR_TOP]]);
wb.label('SR_DRAIN_A', 465, 850, 90);

const Q401 = await placeComp(PAGE_META, 'C341726', 535, 845, { rot: 0, designator: 'Q401' });
const Q402 = await placeComp(PAGE_META, 'C341726', 615, 845, { rot: 0, designator: 'Q402' });
const R405 = await placeVertical(PAGE_META, 'C17521', 505, 890, '1', { designator: 'R405' });
const R406 = await placeVertical(PAGE_META, 'C17521', 585, 890, '1', { designator: 'R406' });
const R409 = await placeVertical(PAGE_META, 'C17414', 440, 690, '1', { designator: 'R409' });

wb.connectPins('SR_DRAIN_A', Q401.byNum['2'], { x: 535, y: Y_SR_TOP }, false);
wb.connectPins('SR_DRAIN_A', Q402.byNum['2'], { x: 615, y: Y_SR_TOP }, false);
wb.connectPins('SGND', Q401.byNum['3'], { x: 535, y: Y_SR_GND }, false);
wb.connectPins('SGND', Q402.byNum['3'], { x: 615, y: Y_SR_GND }, false);

wb.connectPins('SR_GATE_A1', R405.byNum['2'], Q401.byNum['1'], false, true);
wb.connectPins('SR_GATE_A2', R406.byNum['2'], Q402.byNum['1'], false, true);

wb.pin('SR_GATE_A', U401.byNum['8']);
wb.pin('SR_GATE_A', R405.byNum['1']);
wb.pin('SR_GATE_A', R406.byNum['1']);
wb.pin('SR_GATE_A', R409.byNum['1']);
wb.poly('SR_GATE_A', [[415, 800], [440, 800], [440, Y_SR_GATE], [585, Y_SR_GATE], [585, R406.byNum['1'].y]]);
wb.seg('SR_GATE_A', 505, R405.byNum['1'].y, 505, Y_SR_GATE);
wb.seg('SR_GATE_A', 440, R409.byNum['1'].y, 440, 800);
wb.label('SR_GATE_A', 475, Y_SR_GATE, 0);
wb.connectPins('SGND', R409.byNum['2'], { x: 440, y: Y_SR_GND }, false);

const R401 = await placeVertical(PAGE_META, 'C47019', 650, 880, '1', { designator: 'R401' }); // 10R 1W 2512
const C412 = await placeVertical(PAGE_META, 'C9189', 650, 710, '1', { designator: 'C412' }); // 470pF 1kV 1206
wb.connectPins('SR_DRAIN_A', R401.byNum['1'], { x: 650, y: Y_SR_TOP }, false);
wb.connectPins('SR_SNUB_A', R401.byNum['2'], C412.byNum['1'], false, true);
wb.connectPins('SGND', C412.byNum['2'], { x: 650, y: Y_SR_GND }, false);

const pfSrDec = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 715, 765, 0);
wb.flagPt(pfSrDec);
wb.seg('AUX_SEC_12V', 695, 740, 735, 740);
wb.orth('AUX_SEC_12V', 715, 740, pfSrDec.x, pfSrDec.y, false);
const C414 = await placeVertical(PAGE_META, 'C49678', 695, 670, '1', { designator: 'C414' });
const C415 = await placeVertical(PAGE_META, 'C15850', 735, 670, '1', { designator: 'C415' });
wb.connectPins('AUX_SEC_12V', C414.byNum['1'], { x: 695, y: 740 }, false);
wb.connectPins('SGND', C414.byNum['2'], { x: 695, y: Y_SR_GND }, false);
wb.connectPins('AUX_SEC_12V', C415.byNum['1'], { x: 735, y: 740 }, false);
wb.connectPins('SGND', C415.byNum['2'], { x: 735, y: Y_SR_GND }, false);

const HS3A = await placeComp(PAGE_META, 'C4697', 705, 885, { rot: 0, designator: 'HS3A' });
const HS3B = await placeComp(PAGE_META, 'C4697', 755, 885, { rot: 0, designator: 'HS3B' });
wb.pin('SGND', HS3A.byNum['1']);
wb.pin('SGND', HS3B.byNum['1']);
const xHs3Gnd = HS3A.byNum['1'].x - 15;
const yHs3Bot = Math.min(HS3A.byNum['1'].y, HS3B.byNum['1'].y) - 15;
wb.poly('SGND', [
  [HS3A.byNum['1'].x, HS3A.byNum['1'].y],
  [xHs3Gnd, HS3A.byNum['1'].y],
  [xHs3Gnd, yHs3Bot],
  [HS3B.byNum['1'].x - 10, yHs3Bot],
  [HS3B.byNum['1'].x - 10, HS3B.byNum['1'].y],
  [HS3B.byNum['1'].x, HS3B.byNum['1'].y],
]);
await wb.tiePinToFlag(PAGE_META, { x: xHs3Gnd, y: yHs3Bot }, 'Ground', 'SGND', 0, -25, 0, false);

// =========================================================================
// BLOCK 2 (Upper-Right, x=790..1550, y=620..1030): 27A Output Filter, Shunts & J401
// =========================================================================
await addText(PAGE_META, 790, 1035, '31.5V/27A 输出电容阵(5x固态220uF[17.5A_rms] + 1000uF电解 + 6x10uF MLCC) + 0.5mΩ检流 + 4孔直焊焊盘(DNP)');
const Y_VOUT = 965;
const Y_OGND = 735;

wb.seg('VOUT_31V5', 790, Y_VOUT, 1485, Y_VOUT);
const pfVoMain = await placeNetFlag(PAGE_META, 'Power', 'VOUT_31V5', 1025, 1000, 0);
wb.flagPt(pfVoMain);
wb.orth('VOUT_31V5', 1025, Y_VOUT, pfVoMain.x, pfVoMain.y, false);
wb.label('VOUT_31V5', 1350, Y_VOUT, 0);

wb.seg('SGND', 790, Y_OGND, 1345, Y_OGND);
const sgOut = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 1025, 700, 0);
wb.flagPt(sgOut);
wb.orth('SGND', 1025, Y_OGND, sgOut.x, sgOut.y, false);

for (const [des, code, xCap] of [
  ['C401', 'C46550451', 790],
  ['C402', 'C46550451', 835],
  ['C403', 'C46550451', 880],
  ['C404', 'C46550451', 925],
  ['C416', 'C46550451', 970],
  ['C405', 'C53330120', 1020],
  ['C406', 'C720917', 1065],
  ['C407', 'C720917', 1105],
  ['C408', 'C720917', 1145],
  ['C409', 'C720917', 1185],
  ['C410', 'C720917', 1225],
  ['C411', 'C720917', 1265],
]) {
  const cp = await placeVertical(PAGE_META, code, xCap, 850, '1', { designator: des });
  wb.connectPins('VOUT_31V5', cp.byNum['1'], { x: xCap, y: Y_VOUT }, false);
  wb.connectPins('SGND', cp.byNum['2'], { x: xCap, y: Y_OGND }, false);
}

const R410 = await placeHoriz(PAGE_META, 'C4944118', 1390, Y_OGND, '1', { designator: 'R410' });
const R411 = await placeHoriz(PAGE_META, 'C4944118', 1390, 685, '1', { designator: 'R411' });
wb.pin('SGND', R410.byNum['1']);
wb.pin('SGND', R411.byNum['1']);
wb.poly('SGND', [[1345, Y_OGND], [R410.byNum['1'].x, Y_OGND]]);
wb.poly('SGND', [[1345, Y_OGND], [1345, 685], [R411.byNum['1'].x, 685]]);

const J401 = await placeComp(PAGE_META, 'PROJ:J401_WIRE_DC_4P', 1495, 885, {
  rot: 0,
  designator: 'J401',
});
wb.pin('VOUT_31V5', J401.byNum['1']);
wb.pin('VOUT_31V5', J401.byNum['2']);
wb.poly('VOUT_31V5', [[1465, Y_VOUT], [1465, J401.byNum['1'].y]]);
wb.poly('VOUT_31V5', [[1485, Y_VOUT], [1485, J401.byNum['2'].y]]);

wb.pin('VOUT_RET_NEG', R410.byNum['2']);
wb.pin('VOUT_RET_NEG', R411.byNum['2']);
wb.pin('VOUT_RET_NEG', J401.byNum['3']);
wb.pin('VOUT_RET_NEG', J401.byNum['4']);
wb.poly('VOUT_RET_NEG', [[R410.byNum['2'].x, Y_OGND], [1525, Y_OGND], [1525, J401.byNum['4'].y]]);
wb.poly('VOUT_RET_NEG', [[R411.byNum['2'].x, 685], [1435, 685], [1435, Y_OGND]]);
wb.seg('VOUT_RET_NEG', 1505, Y_OGND, 1505, J401.byNum['3'].y);
wb.label('VOUT_RET_NEG', 1475, Y_OGND, 0);

// =========================================================================
// BLOCK 3 (Lower-Left, x=105..875, y=140..515):
//   Failsafe Trim (U501 + RV501), 35ms Soft-Start (Q501), 31.2A OCP (U505A), Opto U502
// =========================================================================
await addText(PAGE_META, 105, 515, '主稳压 TL431 + 电位器开路失效安全微调(29.9~33.1V) + 35ms防过冲软启 + 31.2A恒流OCP');
const Y_FBGND = 145;
wb.seg('SGND', 110, Y_FBGND, 900, Y_FBGND);
const sgFb = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 310, 115, 0);
wb.flagPt(sgFb);
wb.orth('SGND', 310, Y_FBGND, sgFb.x, sgFb.y, false);

const pfVoFb = await placeNetFlag(PAGE_META, 'Power', 'VOUT_31V5', 165, 480, 0);
wb.flagPt(pfVoFb);
wb.seg('VOUT_31V5', 115, 455, 175, 455);
wb.orth('VOUT_31V5', 165, 455, pfVoFb.x, pfVoFb.y, false);

const C503 = await placeVertical(PAGE_META, 'C49678', 115, 300, '1', { designator: 'C503' });
wb.connectPins('VOUT_31V5', C503.byNum['1'], { x: 115, y: 455 }, false);
wb.connectPins('SGND', C503.byNum['2'], { x: 115, y: Y_FBGND }, false);

const R501 = await placeVertical(PAGE_META, 'C17587', 175, 385, '1', { designator: 'R501' });
const R502 = await placeVertical(PAGE_META, 'C32136', 175, 225, '1', { designator: 'R502' });
const R503 = await placeVertical(PAGE_META, 'C17497', 240, 275, '1', { designator: 'R503' });
const RV501 = await placeComp(PAGE_META, 'C118963', 240, 200, { rot: 180, designator: 'RV501' }); // 1=(240,220)TOP, 2=(260,200)RIGHT, 3=(240,180)BOT

wb.connectPins('VOUT_31V5', R501.byNum['1'], { x: 175, y: 455 }, false);
wb.connectPins('SGND', R502.byNum['2'], { x: 175, y: Y_FBGND }, false);
wb.connectPins('TRIM_POT_TOP', R503.byNum['2'], RV501.byNum['1'], false, true);
wb.pin('SGND', RV501.byNum['2']);
wb.pin('SGND', RV501.byNum['3']);
wb.poly('SGND', [[RV501.byNum['2'].x, RV501.byNum['2'].y], [275, RV501.byNum['2'].y], [275, Y_FBGND]]);
wb.connectPins('SGND', RV501.byNum['3'], { x: RV501.byNum['3'].x, y: Y_FBGND }, false);

// U501 (HKT TL431 C181103: 1=REF, 2=CATHODE, 3=ANODE) at (335, 255) rot=180 -> 3=A(345,225), 1=REF(345,285), 2=C(335,285)
const U501 = await placeComp(PAGE_META, 'C181103', 335, 255, { rot: 180, designator: 'U501' });
wb.connectPins('SGND', U501.byNum['3'], { x: U501.byNum['3'].x, y: Y_FBGND }, false);

const R504 = await placeHoriz(PAGE_META, 'C17414', 330, 355, '1', { designator: 'R504' });
const C501 = await placeHoriz(PAGE_META, 'C49678', 405, 355, '2', { designator: 'C501' });
const C502 = await placeHoriz(PAGE_META, 'C107149', 365, 395, '1', { designator: 'C502' });

wb.pin('FB_REF_NODE', R501.byNum['2']);
wb.pin('FB_REF_NODE', R502.byNum['1']);
wb.pin('FB_REF_NODE', R503.byNum['1']);
wb.pin('FB_REF_NODE', U501.byNum['1']);
wb.pin('FB_REF_NODE', R504.byNum['1']);
wb.pin('FB_REF_NODE', C502.byNum['1']);
wb.seg('FB_REF_NODE', 175, R502.byNum['1'].y, 175, R501.byNum['2'].y);
wb.poly('FB_REF_NODE', [[175, 315], [365, 315], [365, U501.byNum['1'].y], [U501.byNum['1'].x, U501.byNum['1'].y]]);
wb.seg('FB_REF_NODE', 240, R503.byNum['1'].y, 240, 315);
wb.poly('FB_REF_NODE', [[290, 315], [290, 395], [C502.byNum['1'].x, 395]]);
wb.seg('FB_REF_NODE', 290, 355, R504.byNum['1'].x, 355);
wb.label('FB_REF_NODE', 210, 315, 0);

wb.connectPins('FB_COMP_RC', R504.byNum['2'], C501.byNum['2'], true, true);

// Optocoupler #1 U502 (EL1018) at (565, 425); R505.1 powered from AUX_SEC_12V (prevents 18V VOUT clamp deadlock)
const U502 = await placeComp(PAGE_META, 'C79882', 565, 425, { rot: 0, designator: 'U502' });
const R505 = await placeHoriz(PAGE_META, 'C17526', 460, 435, '1', { designator: 'R505' });
const R506 = await placeVertical(PAGE_META, 'C17513', 505, 375, '1', { designator: 'R506' });

await wb.tiePinToFlag(PAGE_META, R505.byNum['1'], 'Power', 'AUX_SEC_12V', -25, 25, 0, true);
wb.pin('FB_OPTO_AN', R505.byNum['2']);
wb.pin('FB_OPTO_AN', R506.byNum['1']);
wb.pin('FB_OPTO_AN', U502.byNum['1']);
wb.seg('FB_OPTO_AN', R505.byNum['2'].x, 435, U502.byNum['1'].x, 435);
wb.seg('FB_OPTO_AN', 505, R506.byNum['1'].y, 505, 435);
wb.label('FB_OPTO_AN', 495, 435, 0);

await wb.tieOutwardLabel(PAGE_META, U502.byNum['4'], 'LLC_FB_OPTO', 45, 'right');
await wb.tiePinToFlag(PAGE_META, U502.byNum['3'], 'Ground', 'PGND', 25, -25, 0, true);

const D501 = await placeHoriz(PAGE_META, 'C81598', 480, 265, '2', { designator: 'D501' });
const D502 = await placeHoriz(PAGE_META, 'C81598', 480, 310, '2', { designator: 'D502' });

wb.pin('FB_COMP', U501.byNum['2']);
wb.pin('FB_COMP', C501.byNum['1']);
wb.pin('FB_COMP', C502.byNum['2']);
wb.pin('FB_COMP', R506.byNum['2']);
wb.pin('FB_COMP', U502.byNum['2']);
wb.pin('FB_COMP', D501.byNum['2']);
wb.pin('FB_COMP', D502.byNum['2']);
wb.poly('FB_COMP', [[U501.byNum['2'].x, U501.byNum['2'].y], [U501.byNum['2'].x, 330], [440, 330], [440, 265], [D501.byNum['2'].x, 265]]);
wb.poly('FB_COMP', [[440, 330], [440, 395], [C502.byNum['2'].x, 395]]);
wb.seg('FB_COMP', C501.byNum['1'].x, 355, 440, 355);
wb.seg('FB_COMP', 440, 310, D502.byNum['2'].x, 310);
wb.poly('FB_COMP', [[440, 335], [505, 335], [505, R506.byNum['2'].y]]);
wb.poly('FB_COMP', [[505, 335], [520, 335], [520, U502.byNum['2'].y]]);
wb.label('FB_COMP', 440, 290, 90);

// 35ms Soft-Start Q501 (PNP rot=180 at 565, 220: B=575,220; E=555,240; C=555,200)
const Q501 = await placeComp(PAGE_META, 'C5805820', 565, 220, { rot: 180, designator: 'Q501' });
const R507 = await placeHoriz(PAGE_META, 'C17673', 585, 265, '1', { designator: 'R507' });
wb.pin('SEC_SS_EMIT', D501.byNum['1']);
wb.pin('SEC_SS_EMIT', Q501.byNum['2']);
wb.pin('SEC_SS_EMIT', R507.byNum['1']);
wb.seg('SEC_SS_EMIT', D501.byNum['1'].x, 265, R507.byNum['1'].x, 265);
wb.orth('SEC_SS_EMIT', Q501.byNum['2'].x, Q501.byNum['2'].y, Q501.byNum['2'].x, 265, false);
wb.label('SEC_SS_EMIT', 530, 265, 0);
await wb.tiePinToFlag(PAGE_META, R507.byNum['2'], 'Power', 'AUX_SEC_12V', 20, 10, 0, true);
wb.connectPins('SGND', Q501.byNum['3'], { x: Q501.byNum['3'].x, y: Y_FBGND }, false);

const C504 = await placeVertical(PAGE_META, 'C28323', 640, 185, '1', { designator: 'C504' });
const R509 = await placeVertical(PAGE_META, 'C17709', 685, 185, '1', { designator: 'R509' });
const R508 = await placeVertical(PAGE_META, 'C17633', 660, 295, '1', { designator: 'R508' });
wb.pin('SS_RAMP_NODE', Q501.byNum['1']);
wb.pin('SS_RAMP_NODE', C504.byNum['1']);
wb.pin('SS_RAMP_NODE', R509.byNum['1']);
wb.pin('SS_RAMP_NODE', R508.byNum['2']);
wb.poly('SS_RAMP_NODE', [[Q501.byNum['1'].x, Q501.byNum['1'].y], [685, Q501.byNum['1'].y], [685, R509.byNum['1'].y]]);
wb.seg('SS_RAMP_NODE', 640, C504.byNum['1'].y, 640, Q501.byNum['1'].y);
wb.seg('SS_RAMP_NODE', 660, Q501.byNum['1'].y, 660, R508.byNum['2'].y);
wb.label('SS_RAMP_NODE', 615, Q501.byNum['1'].y, 0);
wb.connectPins('SGND', C504.byNum['2'], { x: 640, y: Y_FBGND }, false);
wb.connectPins('SGND', R509.byNum['2'], { x: 685, y: Y_FBGND }, false);
await wb.tiePinToFlag(PAGE_META, R508.byNum['1'], 'Power', 'AUX_SEC_12V', 0, 15, 0, false);

// =========================================================================
// CENTER BRIDGE: U505 (RUNIC RS8652XK C5372649 32V Zero-Drift Rail-to-Rail Dual OpAmp) at (865, 365)
// =========================================================================
const U505 = await placeComp(PAGE_META, 'PROJ:RS8652XK_SINGLE', 865, 365, {
  rot: 0,
  designator: 'U505',
});

wb.pin('SGND', U505.byNum['4']);
wb.poly('SGND', [[U505.byNum['4'].x, U505.byNum['4'].y], [795, U505.byNum['4'].y], [795, Y_FBGND]]);

const R521 = await placeHoriz(PAGE_META, 'C17630', 765, 540, '1', { designator: 'R521' });
wb.pin('OCP_OUT_SEC', U505.byNum['1']);
wb.pin('OCP_OUT_SEC', R521.byNum['2']);
wb.poly('OCP_OUT_SEC', [[U505.byNum['1'].x, U505.byNum['1'].y], [795, U505.byNum['1'].y], [795, 540], [R521.byNum['2'].x, 540]]);
wb.label('OCP_OUT_SEC', 795, 455, 90);
wb.pin('OCP_DRV_SEC', D502.byNum['1']);
wb.pin('OCP_DRV_SEC', R521.byNum['1']);
wb.poly('OCP_DRV_SEC', [[D502.byNum['1'].x, 310], [545, 310], [545, 345], [695, 345], [695, 540], [R521.byNum['1'].x, 540]]);
wb.label('OCP_DRV_SEC', 625, 345, 0);

// v2.2 P1-1: Independent 2.495V Reference U506 (TL431) + R524 (2.4k from AUX_SEC_12V) -> OCP_VREF_2V5 (eliminates 0V startup deadlock!)
const U506 = await placeComp(PAGE_META, 'C181103', 865, 220, { rot: 180, designator: 'U506' }); // 3=A(875,190), 1=REF(875,250), 2=C(865,250)
const R524 = await placeVertical(PAGE_META, 'C17526', 825, 275, '1', { designator: 'R524' });  // 2.4k -> I_k = 3.96mA
wb.connectPins('SGND', U506.byNum['3'], { x: U506.byNum['3'].x, y: Y_FBGND }, false);
await wb.tiePinToFlag(PAGE_META, R524.byNum['1'], 'Power', 'AUX_SEC_12V', 0, 15, 0, false);
wb.pin('OCP_VREF_2V5', R524.byNum['2']);
wb.pin('OCP_VREF_2V5', U506.byNum['1']);
wb.pin('OCP_VREF_2V5', U506.byNum['2']);
wb.poly('OCP_VREF_2V5', [[825, R524.byNum['2'].y], [U506.byNum['2'].x, R524.byNum['2'].y], [U506.byNum['2'].x, U506.byNum['2'].y]]);
wb.seg('OCP_VREF_2V5', U506.byNum['2'].x, U506.byNum['2'].y, U506.byNum['1'].x, U506.byNum['1'].y);
wb.label('OCP_VREF_2V5', 845, R524.byNum['2'].y, 0);

// v2.2 P1-1: Local RC Compensation across U505 Ch.A (R525=10k + C509=10nF: OCP_OUT_SEC <-> OCP_COMP_RC <-> OCP_IN_NEG)
const R525 = await placeHoriz(PAGE_META, 'C17414', 655, 515, '1', { designator: 'R525' }); // 10k
const C509 = await placeHoriz(PAGE_META, 'C83170', 655, 475, '1', { designator: 'C509' });  // 10nF
await wb.tieOutwardLabel(PAGE_META, R525.byNum['1'], 'OCP_OUT_SEC', 30, 'left');
await wb.tieOutwardLabel(PAGE_META, C509.byNum['1'], 'OCP_IN_NEG', 30, 'left');
wb.pin('OCP_COMP_RC', R525.byNum['2']);
wb.pin('OCP_COMP_RC', C509.byNum['2']);
wb.poly('OCP_COMP_RC', [[R525.byNum['2'].x, 515], [685, 515], [685, 475], [C509.byNum['2'].x, 475]]);
wb.label('OCP_COMP_RC', 685, 495, 90);

// Inverting Shunt Sense: VOUT_RET_NEG (+I_out*0.5mR) -> R518 (1k) -> Pin 2 (1IN-, OCP_IN_NEG) + C507 (100nF to SGND)
// Non-Inverting Threshold (+15.69mV = 31.38A): OCP_VREF_2V5 (2.495V) -> R519 (158k) -> Pin 3 (1IN+, OCP_IN_POS) -> R520 (1k) -> SGND
const R518 = await placeVertical(PAGE_META, 'C17513', 735, 445, '2', { designator: 'R518' });
const C507 = await placeVertical(PAGE_META, 'C49678', 735, 205, '1', { designator: 'C507' });
const R519 = await placeVertical(PAGE_META, 'C17474', 775, 445, '2', { designator: 'R519' });
const R520 = await placeVertical(PAGE_META, 'C17513', 775, 205, '1', { designator: 'R520' });

wb.pin('OCP_IN_NEG', U505.byNum['2']);
wb.pin('OCP_IN_NEG', R518.byNum['1']);
wb.pin('OCP_IN_NEG', C507.byNum['1']);
wb.seg('OCP_IN_NEG', 735, C507.byNum['1'].y, 735, R518.byNum['1'].y);
wb.seg('OCP_IN_NEG', 735, U505.byNum['2'].y, U505.byNum['2'].x, U505.byNum['2'].y);
wb.label('OCP_IN_NEG', 735, 315, 90);
wb.connectPins('SGND', C507.byNum['2'], { x: 735, y: Y_FBGND }, false);
await wb.tieOutwardLabel(PAGE_META, R518.byNum['2'], 'VOUT_RET_NEG', 35, 'top');

wb.pin('OCP_IN_POS', U505.byNum['3']);
wb.pin('OCP_IN_POS', R519.byNum['1']);
wb.pin('OCP_IN_POS', R520.byNum['1']);
wb.seg('OCP_IN_POS', 775, R520.byNum['1'].y, 775, R519.byNum['1'].y);
wb.seg('OCP_IN_POS', 775, U505.byNum['3'].y, U505.byNum['3'].x, U505.byNum['3'].y);
wb.label('OCP_IN_POS', 775, 295, 90);
wb.connectPins('SGND', R520.byNum['2'], { x: 775, y: Y_FBGND }, false);
await wb.tieOutwardLabel(PAGE_META, R519.byNum['2'], 'OCP_VREF_2V5', 45, 'top');

// =========================================================================
// BLOCK 4 (Lower-Right, x=910..1555, y=235..540 — above title block!):
//   95C Secondary OTP (U505B + RT501) + Independent 34.78V OVP (U503 + U504 + SCR Latch Q502/Q503)
// =========================================================================
await addText(PAGE_META, 930, 555, '独立硬件 OVP (34.78V, U503+U504) + 次级 95℃ OTP (RT501) + 晶闸管故障自锁');
const Y_OVP_TOP = 505;
const Y_OVP_GND = 235;

wb.seg('SGND', 935, Y_OVP_GND, 1385, Y_OVP_GND);
const sgOvp = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 1135, 205, 0);
wb.flagPt(sgOvp);
wb.orth('SGND', 1135, Y_OVP_GND, sgOvp.x, sgOvp.y, false);

// AUX_SEC_12V top bar for OTP, SCR Latch & OVP Opto Anode (x=935..1395, y=505)
wb.seg('AUX_SEC_12V', 935, Y_OVP_TOP, 1395, Y_OVP_TOP);
const pfAuxOvp = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 995, 530, 0);
wb.flagPt(pfAuxOvp);
wb.orth('AUX_SEC_12V', 995, Y_OVP_TOP, pfAuxOvp.x, pfAuxOvp.y, false);

// U505 Pin 8 (VCC) -> x=935 (up to Y_OVP_TOP, down to C508 -> SGND)
const C508 = await placeVertical(PAGE_META, 'C49678', 935, 300, '1', { designator: 'C508' });
wb.pin('AUX_SEC_12V', U505.byNum['8']);
wb.pin('AUX_SEC_12V', C508.byNum['1']);
wb.poly('AUX_SEC_12V', [[U505.byNum['8'].x, U505.byNum['8'].y], [935, U505.byNum['8'].y], [935, Y_OVP_TOP]]);
wb.seg('AUX_SEC_12V', 935, C508.byNum['1'].y, 935, U505.byNum['8'].y);
wb.connectPins('SGND', C508.byNum['2'], { x: 935, y: Y_OVP_GND }, false);

// U505 Pin 5 (2IN+) -> short downward stub to OCP_VREF_2V5 (2.495V independent reference)
await wb.tieOutwardLabel(PAGE_META, U505.byNum['5'], 'OCP_VREF_2V5', 35, 'bottom');

// U505 Pin 6 (2IN-) -> OTP_SEC_NODE at x=995: R517 (3.24k) + RT501 (10k NTC)
const R517 = await placeVertical(PAGE_META, 'C17609', 995, 435, '1', { designator: 'R517' });
const RT501 = await placeVertical(PAGE_META, 'C479760', 995, 300, '1', { designator: 'RT501' });
wb.connectPins('AUX_SEC_12V', R517.byNum['1'], { x: 995, y: Y_OVP_TOP }, false);
wb.connectPins('SGND', RT501.byNum['2'], { x: 995, y: Y_OVP_GND }, false);
wb.pin('OTP_SEC_NODE', U505.byNum['6']);
wb.pin('OTP_SEC_NODE', R517.byNum['2']);
wb.pin('OTP_SEC_NODE', RT501.byNum['1']);
wb.seg('OTP_SEC_NODE', 995, RT501.byNum['1'].y, 995, R517.byNum['2'].y);
wb.seg('OTP_SEC_NODE', U505.byNum['6'].x, U505.byNum['6'].y, 995, U505.byNum['6'].y);
wb.label('OTP_SEC_NODE', 965, U505.byNum['6'].y, 0);

// U505 Pin 7 (2OUT) -> OTP_SEC_CMP_OUT -> R523 (4.7k limiter) -> OTP_SEC_OUT -> D503 (1N4148W: 2=A, 1=K -> FAULT_TRIG_B)
const R523 = await placeHoriz(PAGE_META, 'C17673', 1020, 490, '1', { designator: 'R523' });
const D503 = await placeHoriz(PAGE_META, 'C81598', 1095, 490, '2', { designator: 'D503' });
wb.pin('OTP_SEC_CMP_OUT', U505.byNum['7']);
wb.pin('OTP_SEC_CMP_OUT', R523.byNum['1']);
wb.poly('OTP_SEC_CMP_OUT', [[U505.byNum['7'].x, U505.byNum['7'].y], [960, U505.byNum['7'].y], [960, 490], [R523.byNum['1'].x, 490]]);
wb.label('OTP_SEC_CMP_OUT', 960, 425, 90);
wb.connectPins('OTP_SEC_OUT', R523.byNum['2'], D503.byNum['2'], true, true);

const pfVoOvp = await placeNetFlag(PAGE_META, 'Power', 'VOUT_31V5', 1135, 460, 0);
wb.flagPt(pfVoOvp);
const R510 = await placeVertical(PAGE_META, 'C17442', 1135, 425, '1', { designator: 'R510' }); // 127k
const R511 = await placeVertical(PAGE_META, 'C17526', 1135, 375, '1', { designator: 'R511' });  // 2.4k (total 129.4k)
const R512 = await placeVertical(PAGE_META, 'C17414', 1135, 285, '1', { designator: 'R512' });  // 10.0k
const C505 = await placeVertical(PAGE_META, 'C1790', 1180, 285, '1', { designator: 'C505' });   // 100pF

wb.connectPins('VOUT_31V5', R510.byNum['1'], pfVoOvp, false);
wb.connectPins('OVP_DIV_MID', R510.byNum['2'], R511.byNum['1'], false, true);
wb.connectPins('SGND', R512.byNum['2'], { x: 1135, y: Y_OVP_GND }, false);
wb.connectPins('SGND', C505.byNum['2'], { x: 1180, y: Y_OVP_GND }, false);

// U503 (HKT TL431 C181103) at (1225, 295) rot=180 -> 3=A(1235,265), 1=REF(1235,325), 2=C(1225,325)
const U503 = await placeComp(PAGE_META, 'C181103', 1225, 295, { rot: 180, designator: 'U503' });
wb.connectPins('SGND', U503.byNum['3'], { x: U503.byNum['3'].x, y: Y_OVP_GND }, false);

wb.pin('OVP_SENSE_NODE', R511.byNum['2']);
wb.pin('OVP_SENSE_NODE', R512.byNum['1']);
wb.pin('OVP_SENSE_NODE', C505.byNum['1']);
wb.pin('OVP_SENSE_NODE', U503.byNum['1']);
wb.seg('OVP_SENSE_NODE', 1135, R512.byNum['1'].y, 1135, R511.byNum['2'].y);
wb.poly('OVP_SENSE_NODE', [[1135, 335], [1255, 335], [1255, U503.byNum['1'].y], [U503.byNum['1'].x, U503.byNum['1'].y]]);
wb.seg('OVP_SENSE_NODE', 1180, C505.byNum['1'].y, 1180, 335);
wb.label('OVP_SENSE_NODE', 1185, 335, 0);

// SCR Fault Latch: Q502 (MMBT3906 PNP rot=180 at 1320, 440 -> B=1330,440; E=1310,460; C=1310,420)
//              and Q503 (MMBT3904 NPN rot=0   at 1375, 315 -> B=1365,315; C=1385,335; E=1385,295)
const Q502 = await placeComp(PAGE_META, 'C5805820', 1320, 440, { rot: 180, designator: 'Q502' });
const R515 = await placeVertical(PAGE_META, 'C17414', 1345, 475, '1', { designator: 'R515' }); // B-E pull-up on Q502
const R514 = await placeVertical(PAGE_META, 'C17673', 1345, 405, '1', { designator: 'R514' }); // Q502 base resistor to OVP_K_SEC

wb.connectPins('AUX_SEC_12V', Q502.byNum['2'], { x: 1310, y: Y_OVP_TOP }, false);
wb.connectPins('AUX_SEC_12V', R515.byNum['1'], { x: 1345, y: Y_OVP_TOP }, false);
wb.pin('OVP_SCR_PB', Q502.byNum['1']);
wb.pin('OVP_SCR_PB', R515.byNum['2']);
wb.pin('OVP_SCR_PB', R514.byNum['1']);
wb.seg('OVP_SCR_PB', 1345, R514.byNum['1'].y, 1345, R515.byNum['2'].y);
wb.seg('OVP_SCR_PB', Q502.byNum['1'].x, 440, 1345, 440);

const Q503 = await placeComp(PAGE_META, 'C20526', 1375, 315, { rot: 0, designator: 'Q503' });
const R516 = await placeVertical(PAGE_META, 'C17414', 1295, 275, '1', { designator: 'R516' });
const C506 = await placeVertical(PAGE_META, 'C49678', 1340, 275, '1', { designator: 'C506' });
wb.connectPins('SGND', Q503.byNum['2'], { x: 1385, y: Y_OVP_GND }, false);
wb.connectPins('SGND', R516.byNum['2'], { x: 1295, y: Y_OVP_GND }, false);
wb.connectPins('SGND', C506.byNum['2'], { x: 1340, y: Y_OVP_GND }, false);

// FAULT_TRIG_B connects D503.1 (1115,490), Q502.3 (1310,420), Q503.1 (1365,315), R516.1, C506.1
wb.pin('FAULT_TRIG_B', D503.byNum['1']);
wb.pin('FAULT_TRIG_B', Q502.byNum['3']);
wb.pin('FAULT_TRIG_B', Q503.byNum['1']);
wb.pin('FAULT_TRIG_B', R516.byNum['1']);
wb.pin('FAULT_TRIG_B', C506.byNum['1']);
wb.poly('FAULT_TRIG_B', [[D503.byNum['1'].x, 490], [1285, 490], [1285, 315], [Q503.byNum['1'].x, 315]]);
wb.poly('FAULT_TRIG_B', [[1295, R516.byNum['1'].y], [1295, 315]]);
wb.poly('FAULT_TRIG_B', [[1310, 315], [1310, Q502.byNum['3'].y]]);
wb.seg('FAULT_TRIG_B', 1340, C506.byNum['1'].y, 1340, 315);
wb.label('FAULT_TRIG_B', 1190, 490, 0);

// Optocoupler #2 U504 (EL1018 — Independent OVP/OTP Shutdown) at (1465, 425)
// Left(1420): 1=AN(435), 2=CAT(415); Right(1510): 4=COL(435), 3=EM(415)
const U504 = await placeComp(PAGE_META, 'C79882', 1465, 425, { rot: 0, designator: 'U504' });
const R513 = await placeVertical(PAGE_META, 'C17513', 1395, 470, '1', { designator: 'R513' }); // 1k from AUX_SEC_12V to U504.1
wb.connectPins('AUX_SEC_12V', R513.byNum['1'], { x: 1395, y: Y_OVP_TOP }, false);
wb.pin('OVP_OPTO_AN', R513.byNum['2']);
wb.pin('OVP_OPTO_AN', U504.byNum['1']);
wb.poly('OVP_OPTO_AN', [[1395, R513.byNum['2'].y], [1395, 435], [1420, 435]]);
wb.label('OVP_OPTO_AN', 1405, 435, 0);

// D504 (1N4148W: 2=A -> OVP_K_SEC, 1=K -> FAULT_LATCH_SEC) horizontally at (1425, 335)
const D504 = await placeHoriz(PAGE_META, 'C81598', 1425, 335, '1', { designator: 'D504' }); // left='1'(K=FAULT_LATCH_SEC), right='2'(A=OVP_K_SEC)
wb.pin('FAULT_LATCH_SEC', Q503.byNum['3']);
wb.pin('FAULT_LATCH_SEC', D504.byNum['1']);
wb.seg('FAULT_LATCH_SEC', Q503.byNum['3'].x, 335, D504.byNum['1'].x, 335);
wb.poly('FAULT_LATCH_SEC', [[1395, 335], [1395, 275], [1465, 275]]);
wb.label('FAULT_LATCH_SEC', 1435, 275, 0);

// OVP_K_SEC connects U503.2 (1225,325), R514.2 (1345,385), D504.2 (1445,335), and U504.2 (1420,415)!
wb.pin('OVP_K_SEC', U503.byNum['2']);
wb.pin('OVP_K_SEC', R514.byNum['2']);
wb.pin('OVP_K_SEC', D504.byNum['2']);
wb.pin('OVP_K_SEC', U504.byNum['2']);
wb.poly('OVP_K_SEC', [[U503.byNum['2'].x, U503.byNum['2'].y], [U503.byNum['2'].x, 355], [1275, 355], [1275, 375], [1455, 375], [1455, 335], [D504.byNum['2'].x, 335]]);
wb.seg('OVP_K_SEC', 1345, 375, 1345, R514.byNum['2'].y);
wb.poly('OVP_K_SEC', [[1410, 375], [1410, 415], [1420, 415]]);
wb.label('OVP_K_SEC', 1380, 375, 0);

// U504 Primary Side (Isolation Crossing #2!): 4=COL -> R522 (33k C17633) -> VCC_PRI_15V; 3=EM -> LLC_DIS_LAT (3.45V < 5.0V max)!
const R522 = await placeVertical(PAGE_META, 'C17633', 1535, 475, '1', { designator: 'R522' });
await wb.tiePinToFlag(PAGE_META, R522.byNum['1'], 'Power', 'VCC_PRI_15V', 0, 15, 0, false);
wb.pin('OVP_PRI_COL', U504.byNum['4']);
wb.pin('OVP_PRI_COL', R522.byNum['2']);
wb.poly('OVP_PRI_COL', [[1510, 435], [1535, 435], [1535, R522.byNum['2'].y]]);
wb.label('OVP_PRI_COL', 1525, 435, 0);

wb.pin('LLC_DIS_LAT', U504.byNum['3']);
wb.seg('LLC_DIS_LAT', 1510, 415, 1575, 415);
wb.label('LLC_DIS_LAT', 1545, 415, 0);

const flushP3 = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 15000 });
return { page: 'P3_SR_Output_OVP', flushP3 };
