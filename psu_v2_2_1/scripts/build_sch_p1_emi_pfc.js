// Sheet 1/4: P1_EMI_PFC (Designators 100-299 + HS1, v2.2)
const PAGE_META = {
  projectId: 'ac5ac2ddc95f7acb55cd30bc8da5ff1c73b3dad4c5d051d6f4fd869897336ed2',
  schematicName: 'Schematic2',
  pageName: 'P1_EMI_PFC',
  pageUuid: '98aa56cb72331ffc',
};

const CODES_P1 = [
  'PROJ:J101_WIRE_AC_3P', 'C529795', 'C8852', 'C72690', 'C2976783', 'C2981467', 'C17929',
  'C5142780', 'C2974840', 'C2984755', 'C3148147', 'C88567', 'C502878',
  'C19723878', 'C2848130', 'PROJ:L201_157125_470UH', 'C3724881', 'C2904253', 'C81598',
  'C17927', 'C17650', 'C17630', 'C4328', 'C17421', 'C17414', 'C17394', 'C13424',
  'C15850', 'C49678', 'C696256', 'C107116', 'C107146', 'C28323', 'C1790', 'C4697',
];

await loadDevices(CODES_P1);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

// Page Header & Engineering Notes
await addText(PAGE_META, 90, 1120, 'SHEET 1/4: P1_EMI_PFC (v2.2.1) | 220VAC 单压输入 EMI 浪涌抑制与 85kHz CCM Boost PFC (397VDC)');
await addText(PAGE_META, 90, 1090, 'v2.2.1终审修订：D202=1N5408G(C2848130)；R213=1.6k(95℃ OTP)；R210-R212升级3x82mΩ 3W 2512(C2904253, 并联27.33mΩ, PFC PCL=14.63A<L201 17A)。');

const Y_ACL = 940;
const Y_ACN = 720;
const Y_HVP = 960;
const Y_HVN = 680;
const Y_PGND = 550;

// 1. AC Input Direct-Wire Solder Pads J101 (DNP: 1=PE, 2=AC_L_IN, 3=AC_N_IN)
const J101 = await placeComp(PAGE_META, 'PROJ:J101_WIRE_AC_3P', 135, 830, {
  rot: 180,
  designator: 'J101',
});
wb.pin('PE', J101.byNum['1']);
wb.pin('AC_L_IN', J101.byNum['2']);
wb.pin('AC_N_IN', J101.byNum['3']);

// PE branch from J101.1 down to (175, 630)
const pe1 = await placeNetFlag(PAGE_META, 'Ground', 'PE', 175, 610, 0);
wb.flagPt(pe1);
wb.poly('PE', [
  [J101.byNum['1'].x, J101.byNum['1'].y],
  [175, J101.byNum['1'].y],
  [pe1.x, pe1.y],
]);
wb.label('PE', 175, 700, 90);

// AC_N_IN from J101.3 to Y_ACN=720 spine (x=195..580)
wb.poly('AC_N_IN', [
  [J101.byNum['3'].x, J101.byNum['3'].y],
  [195, J101.byNum['3'].y],
  [195, Y_ACN],
  [580, Y_ACN],
]);
wb.label('AC_N_IN', 260, Y_ACN, 0);

// 2. Square Slow-Blow Fuse F101 (C529795, 2009T10A250V, 8.5x4.0mm P=5.08mm)
const F101 = await placeHoriz(PAGE_META, 'C529795', 270, Y_ACL, '1', {
  designator: 'F101',
  properties: { 'Supplier Part': 'C529795', Name: '2009T10A250V' },
});
await addText(PAGE_META, 230, 965, 'T10A/250V 立式方型慢断保险丝 (8.5x4mm)');
wb.pin('AC_L_IN', F101.byNum['1']);
wb.pin('AC_L_FUSED', F101.byNum['2']);
wb.poly('AC_L_IN', [
  [J101.byNum['2'].x, J101.byNum['2'].y],
  [210, J101.byNum['2'].y],
  [210, Y_ACL],
  [F101.byNum['1'].x, F101.byNum['1'].y],
]);
wb.label('AC_L_IN', 215, Y_ACL, 0);

// AC_L_FUSED spine x=F101.2..580 at Y_ACL=940
wb.seg('AC_L_FUSED', F101.byNum['2'].x, Y_ACL, 580, Y_ACL);
wb.label('AC_L_FUSED', 330, Y_ACL, 0);

// 3. MOV RV101 (14D471K 300VAC C8852), X2 Cap CX101, and 2S2P Bleeder R101..R104 between AC_L_FUSED & AC_N_IN
const RV101 = await placeVertical(PAGE_META, 'C8852', 355, 830, '1', { designator: 'RV101' });
wb.connectPins('AC_L_FUSED', RV101.byNum['1'], { x: RV101.byNum['1'].x, y: Y_ACL }, false);
wb.connectPins('AC_N_IN', RV101.byNum['2'], { x: RV101.byNum['2'].x, y: Y_ACN }, false);

const CX101 = await placeVertical(PAGE_META, 'C2981467', 415, 830, '1', { designator: 'CX101' });
wb.connectPins('AC_L_FUSED', CX101.byNum['1'], { x: CX101.byNum['1'].x, y: Y_ACL }, false);
wb.connectPins('AC_N_IN', CX101.byNum['2'], { x: CX101.byNum['2'].x, y: Y_ACN }, false);

for (const [rTopDes, rBotDes, midNet, xCol] of [
  ['R101', 'R102', 'EMI_BLEED_M1', 475],
  ['R103', 'R104', 'EMI_BLEED_M2', 535],
]) {
  const rT = await placeVertical(PAGE_META, 'C17929', xCol, 885, '1', { designator: rTopDes });
  const rB = await placeVertical(PAGE_META, 'C17929', xCol, 775, '1', { designator: rBotDes });
  wb.connectPins('AC_L_FUSED', rT.byNum['1'], { x: xCol, y: Y_ACL }, false);
  wb.connectPins(midNet, rT.byNum['2'], rB.byNum['1'], false, true);
  wb.connectPins('AC_N_IN', rB.byNum['2'], { x: xCol, y: Y_ACN }, false);
}

// 4. Common-Mode Choke LF101 (Pin 1->4 = L, Pin 2->3 = N)
const LF101 = await placeComp(PAGE_META, 'C5142780', 630, 830, { rot: 0, designator: 'LF101' });
wb.pin('AC_L_FUSED', LF101.byNum['1']);
wb.pin('AC_N_IN', LF101.byNum['2']);
wb.pin('AC_L_FILT', LF101.byNum['4']);
wb.pin('AC_N_FILT', LF101.byNum['3']);

wb.poly('AC_L_FUSED', [[580, Y_ACL], [580, LF101.byNum['1'].y], [LF101.byNum['1'].x, LF101.byNum['1'].y]]);
wb.poly('AC_N_IN', [[580, Y_ACN], [580, LF101.byNum['2'].y], [LF101.byNum['2'].x, LF101.byNum['2'].y]]);

wb.poly('AC_L_FILT', [[LF101.byNum['4'].x, LF101.byNum['4'].y], [680, LF101.byNum['4'].y], [680, Y_ACL], [860, Y_ACL]]);
wb.poly('AC_N_FILT', [[LF101.byNum['3'].x, LF101.byNum['3'].y], [680, LF101.byNum['3'].y], [680, Y_ACN], [990, Y_ACN]]);
wb.label('AC_L_FILT', 735, Y_ACL, 0);
wb.label('AC_N_FILT', 830, Y_ACN, 0);

// 5. Stage-2 X2 Cap CX102 & Safety Y1 Caps CY101 / CY102 to PE
const CX102 = await placeVertical(PAGE_META, 'C2981467', 720, 830, '1', { designator: 'CX102' });
wb.connectPins('AC_L_FILT', CX102.byNum['1'], { x: 720, y: Y_ACL }, false);
wb.connectPins('AC_N_FILT', CX102.byNum['2'], { x: 720, y: Y_ACN }, false);

const CY101 = await placeVertical(PAGE_META, 'C2974840', 785, 885, '1', { designator: 'CY101' });
wb.connectPins('AC_L_FILT', CY101.byNum['1'], { x: 785, y: Y_ACL }, false);
await wb.tiePinToFlag(PAGE_META, CY101.byNum['2'], 'Ground', 'PE', 0, -25, 0, false);

const CY102 = await placeVertical(PAGE_META, 'C2974840', 785, 665, '1', { designator: 'CY102' });
wb.connectPins('AC_N_FILT', CY102.byNum['1'], { x: 785, y: Y_ACN }, false);
await wb.tiePinToFlag(PAGE_META, CY102.byNum['2'], 'Ground', 'PE', 0, -25, 0, false);

// 6. Power Inrush NTC RT101 (MF72-5D15) & Bypass Relay K101 (HF115F/012-1HS3AF)
const RT101 = await placeHoriz(PAGE_META, 'C72690', 890, Y_ACL, '1', { designator: 'RT101' });
wb.pin('AC_L_FILT', RT101.byNum['1']);
wb.pin('AC_L_NTC', RT101.byNum['2']);
wb.seg('AC_L_NTC', RT101.byNum['2'].x, Y_ACL, 990, Y_ACL);
wb.label('AC_L_NTC', 950, Y_ACL, 0);

// Place K101 cleanly in dedicated sub-block (x=250, y=360) with paired 16A contact pins (5&6 = AC_L_FILT, 7&8 = AC_L_NTC)
await addText(PAGE_META, 120, 480, '开机 140ms 浪涌旁路继电器 (初级域 12V 线圈，触点并联旁路 RT101)');
const K101 = await placeComp(PAGE_META, 'C2976783', 260, 360, { rot: 0, designator: 'K101' });
// Coil pins: 1 (bottom, x=230,y=320) -> RELAY_COIL_POS, 2 (top, x=230,y=400) -> RELAY_COIL_DRV
await wb.tieOutwardLabel(PAGE_META, K101.byNum['2'], 'RELAY_COIL_DRV', 65, 'top');
await wb.tieOutwardLabel(PAGE_META, K101.byNum['1'], 'RELAY_COIL_POS', 65, 'bottom');
// Contact pole A: pins 5 (280,320) & 6 (280,400) -> AC_L_FILT
wb.pin('AC_L_FILT', K101.byNum['6']);
wb.pin('AC_L_FILT', K101.byNum['5']);
wb.poly('AC_L_FILT', [
  [K101.byNum['6'].x, K101.byNum['6'].y],
  [K101.byNum['6'].x, 425],
  [265, 425],
  [265, 295],
  [K101.byNum['5'].x, 295],
  [K101.byNum['5'].x, K101.byNum['5'].y],
]);
wb.seg('AC_L_FILT', 265, 425, 265, 450);
wb.label('AC_L_FILT', 265, 440, 90);
// Contact pole B: pins 7 (290,320) & 8 (290,400) -> AC_L_NTC
wb.pin('AC_L_NTC', K101.byNum['8']);
wb.pin('AC_L_NTC', K101.byNum['7']);
wb.poly('AC_L_NTC', [
  [K101.byNum['8'].x, K101.byNum['8'].y],
  [K101.byNum['8'].x, 425],
  [335, 425],
  [335, 295],
  [K101.byNum['7'].x, 295],
  [K101.byNum['7'].x, K101.byNum['7'].y],
]);
wb.seg('AC_L_NTC', 335, 425, 385, 425);
wb.label('AC_L_NTC', 360, 425, 0);

// Primary Heatsink HS1A (BD101) + HS1B (Q201 + D201) - 2x C4697 (35x15.3x35mm 黑色高齿单针)
const HS1A = await placeComp(PAGE_META, 'C4697', 475, 360, { rot: 0, designator: 'HS1A' });
const HS1B = await placeComp(PAGE_META, 'C4697', 535, 360, { rot: 0, designator: 'HS1B' });
wb.pin('PGND', HS1A.byNum['1']);
wb.pin('PGND', HS1B.byNum['1']);
const xHs1Gnd = Math.min(HS1A.byNum['1'].x, HS1B.byNum['1'].x) - 15;
const yHs1Bot = Math.min(HS1A.byNum['1'].y, HS1B.byNum['1'].y) - 20;
wb.poly('PGND', [
  [HS1A.byNum['1'].x, HS1A.byNum['1'].y],
  [xHs1Gnd, HS1A.byNum['1'].y],
  [xHs1Gnd, HS1B.byNum['1'].y - 15],
  [HS1B.byNum['1'].x, HS1B.byNum['1'].y - 15],
  [HS1B.byNum['1'].x, HS1B.byNum['1'].y],
]);
const pgHs1 = await placeNetFlag(PAGE_META, 'Ground', 'PGND', xHs1Gnd, yHs1Bot, 0);
wb.flagPt(pgHs1);
wb.orth('PGND', xHs1Gnd, HS1A.byNum['1'].y, pgHs1.x, pgHs1.y, false);

// 7. 25A Bridge Rectifier BD101 (GBJ2510: 1=+, 2=AC, 3=AC, 4=-)
const BD101 = await placeComp(PAGE_META, 'C2984755', 1045, 830, { rot: 0, designator: 'BD101' });
wb.pin('HV_RECT_POS', BD101.byNum['1']);
wb.pin('AC_L_NTC', BD101.byNum['2']);
wb.pin('AC_N_FILT', BD101.byNum['3']);
wb.pin('HV_RECT_RET', BD101.byNum['4']);

wb.poly('AC_L_NTC', [[990, Y_ACL], [990, BD101.byNum['2'].y], [BD101.byNum['2'].x, BD101.byNum['2'].y]]);
wb.poly('AC_N_FILT', [[990, Y_ACN], [990, BD101.byNum['3'].y], [BD101.byNum['3'].x, BD101.byNum['3'].y]]);
wb.poly('HV_RECT_POS', [[BD101.byNum['1'].x, BD101.byNum['1'].y], [1010, BD101.byNum['1'].y], [1010, Y_HVP], [1160, Y_HVP]]);
wb.poly('HV_RECT_RET', [[BD101.byNum['4'].x, BD101.byNum['4'].y], [1010, BD101.byNum['4'].y], [1010, Y_HVN], [1160, Y_HVN]]);
wb.label('HV_RECT_POS', 1120, Y_HVP, 0);
wb.label('HV_RECT_RET', 1030, Y_HVN, 0);

// 8. Bridge HF Film Cap C101 (1uF/450V CBB21 P=10mm C3148147) & 3x 82mR 3W 2512 Shunts R210..R212 (27.33mR -> PCL=14.63A)
const C101 = await placeVertical(PAGE_META, 'C3148147', 1095, 820, '2', {
  designator: 'C101',
});
wb.connectPins('HV_RECT_POS', C101.byNum['2'], { x: 1095, y: Y_HVP }, false);
wb.connectPins('HV_RECT_RET', C101.byNum['1'], { x: 1095, y: Y_HVN }, false);

// PGND power spine x=1045..1565 at Y_PGND=550
wb.seg('PGND', 1045, Y_PGND, 1565, Y_PGND);
const pgMain = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 1200, 515, 0);
wb.flagPt(pgMain);
wb.orth('PGND', 1200, Y_PGND, pgMain.x, pgMain.y, false);

for (const [des, xSh] of [['R210', 1050], ['R211', 1100], ['R212', 1150]]) {
  const rs = await placeVertical(PAGE_META, 'C2904253', xSh, 615, '1', { designator: des });
  wb.connectPins('HV_RECT_RET', rs.byNum['1'], { x: xSh, y: Y_HVN }, false);
  wb.connectPins('PGND', rs.byNum['2'], { x: xSh, y: Y_PGND }, false);
}

// 9. Boost PFC Stage: L201 (XGY 157125 470uH), D202 (S3M bypass), Q201 (NCE65TF099T), D201 (HC3D10065A SiC), C201..C202, C211
const L201 = await placeHoriz(PAGE_META, 'PROJ:L201_157125_470UH', 1205, Y_HVP, '1', {
  designator: 'L201',
});
wb.pin('HV_RECT_POS', L201.byNum['1']);
wb.pin('PFC_SW', L201.byNum['2']);
wb.orth('HV_RECT_POS', 1160, Y_HVP, L201.byNum['1'].x, L201.byNum['1'].y, true);
wb.orth('PFC_SW', L201.byNum['2'].x, L201.byNum['2'].y, 1305, Y_HVP, true);
wb.label('PFC_SW', 1265, Y_HVP, 0);

// Surge bypass diode D202 (1N5408G C2848130 1kV/3A IFSM=200A: 2=A -> HV_RECT_POS, 1=K -> V_PFC_400V)
const D202 = await placeHoriz(PAGE_META, 'C2848130', 1270, 1035, '2', { designator: 'D202' });
wb.pin('HV_RECT_POS', D202.byNum['2']);
wb.pin('V_PFC_400V', D202.byNum['1']);
wb.poly('HV_RECT_POS', [[1160, Y_HVP], [1160, 1035], [D202.byNum['2'].x, D202.byNum['2'].y]]);

// SiC Boost Diode D201 (HC3D10065A: 2=A -> PFC_SW, 1=C -> V_PFC_400V)
const D201 = await placeHoriz(PAGE_META, 'C19723878', 1325, Y_HVP, '2', { designator: 'D201' });
wb.pin('PFC_SW', D201.byNum['2']);
wb.pin('V_PFC_400V', D201.byNum['1']);
wb.seg('V_PFC_400V', D201.byNum['1'].x, Y_HVP, 1565, Y_HVP);
wb.poly('V_PFC_400V', [[D202.byNum['1'].x, D202.byNum['1'].y], [1375, 1035], [1375, Y_HVP]]);
const pf400 = await placeNetFlag(PAGE_META, 'Power', 'V_PFC_400V', 1425, 1010, 0);
wb.flagPt(pf400);
wb.orth('V_PFC_400V', 1425, Y_HVP, pf400.x, pf400.y, false);

// PFC Main Switch Q201 (TO-247: 2=D -> PFC_SW, 3=S -> PGND, 1=G -> PFC_GATE_DRV)
const Q201 = await placeComp(PAGE_META, 'C502878', 1280, 755, { rot: 0, designator: 'Q201' });
wb.connectPins('PFC_SW', Q201.byNum['2'], { x: Q201.byNum['2'].x, y: Y_HVP }, false);
wb.connectPins('PGND', Q201.byNum['3'], { x: Q201.byNum['3'].x, y: Y_PGND }, false);
await wb.tieOutwardLabel(PAGE_META, Q201.byNum['1'], 'PFC_GATE_DRV', 55, 'left');

// Bulk Capacitors C201, C202 (2x 270uF/450V Rubycon 450MXG270MEFCSN25X45 C3724881, Pin 1 = +, Pin 2 = -) + HV HF Decoupling C211 (100nF/630V 1812 C696256)
for (const [des, xCap] of [['C201', 1415], ['C202', 1495]]) {
  const cb = await placeVertical(PAGE_META, 'C3724881', xCap, 755, '1', { designator: des });
  wb.connectPins('V_PFC_400V', cb.byNum['1'], { x: xCap, y: Y_HVP }, false);
  wb.connectPins('PGND', cb.byNum['2'], { x: xCap, y: Y_PGND }, false);
}
const C211 = await placeVertical(PAGE_META, 'C696256', 1565, 755, '1', { designator: 'C211' });
wb.connectPins('V_PFC_400V', C211.byNum['1'], { x: 1565, y: Y_HVP }, false);
wb.connectPins('PGND', C211.byNum['2'], { x: 1565, y: Y_PGND }, false);

// 10. CCM PFC Controller U201 (UCC28180DR) & 17 Control Passives (R201..R209, C204..C210)
await addText(PAGE_META, 560, 485, 'CCM Boost PFC 控制核心 U201 (UCC28180DR, f_sw=85kHz, 3×1206 高压串联采样)');
const U201 = await placeComp(PAGE_META, 'C88567', 810, 330, { rot: 0, designator: 'U201' });
const Y_UGND = 150;
wb.seg('PGND', 540, Y_UGND, 1110, Y_UGND);
const pgU201 = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 720, 125, 0);
wb.flagPt(pgU201);
wb.orth('PGND', 720, Y_UGND, pgU201.x, pgU201.y, false);

// Pin 1: GND (750, 340) -> left to 720 -> down to Y_UGND
wb.pin('PGND', U201.byNum['1']);
wb.poly('PGND', [[U201.byNum['1'].x, U201.byNum['1'].y], [720, U201.byNum['1'].y], [720, Y_UGND]]);

// Pin 2: ICOMP (750, 330) -> x=670 -> C207 (2.2nF) to PGND
const C207 = await placeVertical(PAGE_META, 'C107146', 670, 235, '1', { designator: 'C207' });
wb.pin('PFC_ICOMP', U201.byNum['2']);
wb.pin('PFC_ICOMP', C207.byNum['1']);
wb.poly('PFC_ICOMP', [[U201.byNum['2'].x, U201.byNum['2'].y], [670, U201.byNum['2'].y], [670, C207.byNum['1'].y]]);
wb.label('PFC_ICOMP', 695, U201.byNum['2'].y, 0);
wb.connectPins('PGND', C207.byNum['2'], { x: 670, y: Y_UGND }, false);

// Pin 3: ISENSE (750, 320) -> x=615 -> C206 (330pF) to PGND, and R205 (330R) left to HV_RECT_RET
const C206 = await placeVertical(PAGE_META, 'C107116', 615, 235, '1', { designator: 'C206' });
const R205 = await placeHoriz(PAGE_META, 'C17630', 555, 320, '1', { designator: 'R205' });
wb.pin('PFC_ISENSE', U201.byNum['3']);
wb.pin('PFC_ISENSE', C206.byNum['1']);
wb.pin('PFC_ISENSE', R205.byNum['2']);
wb.seg('PFC_ISENSE', R205.byNum['2'].x, 320, U201.byNum['3'].x, 320);
wb.seg('PFC_ISENSE', 615, 320, 615, C206.byNum['1'].y);
wb.label('PFC_ISENSE', 640, 320, 0);
wb.connectPins('PGND', C206.byNum['2'], { x: 615, y: Y_UGND }, false);
await wb.tieOutwardLabel(PAGE_META, R205.byNum['1'], 'HV_RECT_RET', 45, 'left');

// Pin 4: FREQ (750, 310) -> x=540 -> R206 (20k) to PGND
const R206 = await placeVertical(PAGE_META, 'C4328', 540, 235, '1', { designator: 'R206' });
wb.pin('PFC_FREQ', U201.byNum['4']);
wb.pin('PFC_FREQ', R206.byNum['1']);
wb.poly('PFC_FREQ', [[U201.byNum['4'].x, U201.byNum['4'].y], [695, 310], [695, 285], [540, 285], [540, R206.byNum['1'].y]]);
wb.label('PFC_FREQ', 580, 285, 0);
wb.connectPins('PGND', R206.byNum['2'], { x: 540, y: Y_UGND }, false);

// Pin 8: GATE (870, 340) -> PFC_GATE -> R208 (11.8R) || D203 (1N4148W) -> PFC_GATE_DRV (+ R209 10k pull-down)
const R208 = await placeHoriz(PAGE_META, 'C17421', 960, 415, '1', { designator: 'R208' });
const D203 = await placeHoriz(PAGE_META, 'C81598', 960, 460, '1', { designator: 'D203' }); // 1=K left (PFC_GATE), 2=A right (PFC_GATE_DRV)
const R209 = await placeVertical(PAGE_META, 'C17414', 1035, 345, '1', { designator: 'R209' });
wb.pin('PFC_GATE', U201.byNum['8']);
wb.pin('PFC_GATE', R208.byNum['1']);
wb.pin('PFC_GATE', D203.byNum['1']);
wb.poly('PFC_GATE', [[U201.byNum['8'].x, U201.byNum['8'].y], [905, 340], [905, 460], [D203.byNum['1'].x, 460]]);
wb.seg('PFC_GATE', 905, 415, R208.byNum['1'].x, 415);
wb.label('PFC_GATE', 905, 380, 90);

wb.pin('PFC_GATE_DRV', R208.byNum['2']);
wb.pin('PFC_GATE_DRV', D203.byNum['2']);
wb.pin('PFC_GATE_DRV', R209.byNum['1']);
wb.poly('PFC_GATE_DRV', [[D203.byNum['2'].x, 460], [1035, 460], [1035, R209.byNum['1'].y]]);
wb.seg('PFC_GATE_DRV', R208.byNum['2'].x, 415, 1090, 415);
wb.label('PFC_GATE_DRV', 1065, 415, 0);
const pgGdrv = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 1035, 295, 0);
wb.flagPt(pgGdrv);
wb.connectPins('PGND', R209.byNum['2'], pgGdrv, false);

// Pin 7: VCC (870, 330) -> VCC_PRI_15V + C205 (100nF) & C204 (10uF)
const pfVcc1 = await placeNetFlag(PAGE_META, 'Power', 'VCC_PRI_15V', 955, 365, 0);
wb.flagPt(pfVcc1);
wb.pin('VCC_PRI_15V', U201.byNum['7']);
wb.poly('VCC_PRI_15V', [[U201.byNum['7'].x, 330], [995, 330]]);
wb.orth('VCC_PRI_15V', 955, 330, pfVcc1.x, pfVcc1.y, false);
const C205 = await placeVertical(PAGE_META, 'C49678', 940, 235, '1', { designator: 'C205' });
const C204 = await placeVertical(PAGE_META, 'C15850', 995, 235, '1', { designator: 'C204' });
wb.connectPins('VCC_PRI_15V', C205.byNum['1'], { x: 940, y: 330 }, false);
wb.connectPins('PGND', C205.byNum['2'], { x: 940, y: Y_UGND }, false);
wb.connectPins('VCC_PRI_15V', C204.byNum['1'], { x: 995, y: 330 }, false);
wb.connectPins('PGND', C204.byNum['2'], { x: 995, y: Y_UGND }, false);

// Pin 5: VCOMP (870, 310) -> C209 (100nF) to PGND + R207 (20k) -> C208 (1uF) to PGND
const C209 = await placeVertical(PAGE_META, 'C49678', 885, 235, '1', { designator: 'C209' });
const R207 = await placeVertical(PAGE_META, 'C4328', 830, 255, '1', { designator: 'R207' });
const C208 = await placeVertical(PAGE_META, 'C28323', 830, 190, '1', { designator: 'C208' });
wb.pin('PFC_VCOMP', U201.byNum['5']);
wb.pin('PFC_VCOMP', C209.byNum['1']);
wb.pin('PFC_VCOMP', R207.byNum['1']);
wb.poly('PFC_VCOMP', [[U201.byNum['5'].x, 310], [885, 310], [885, C209.byNum['1'].y]]);
wb.poly('PFC_VCOMP', [[885, 290], [830, 290], [830, R207.byNum['1'].y]]);
wb.label('PFC_VCOMP', 860, 290, 0);
wb.connectPins('PGND', C209.byNum['2'], { x: 885, y: Y_UGND }, false);
wb.connectPins('PFC_VCOMP_RC', R207.byNum['2'], C208.byNum['1'], false, true);
wb.connectPins('PGND', C208.byNum['2'], { x: 830, y: Y_UGND }, false);

// Pin 6: VSENSE (870, 320) -> route cleanly to x=1110: R204 (38.3k) || C210 (100pF) to PGND, and 3x1M 1206 (R201..R203) to V_PFC_400V
const R204 = await placeVertical(PAGE_META, 'C17650', 1055, 235, '1', { designator: 'R204' });
const C210 = await placeVertical(PAGE_META, 'C1790', 1110, 235, '1', { designator: 'C210' });
wb.pin('PFC_VSENSE', U201.byNum['6']);
wb.pin('PFC_VSENSE', R204.byNum['1']);
wb.pin('PFC_VSENSE', C210.byNum['1']);
wb.poly('PFC_VSENSE', [[U201.byNum['6'].x, 320], [920, 320], [920, 280], [1110, 280], [1110, C210.byNum['1'].y]]);
wb.seg('PFC_VSENSE', 1055, 280, 1055, R204.byNum['1'].y);
wb.label('PFC_VSENSE', 1080, 280, 0);
wb.connectPins('PGND', R204.byNum['2'], { x: 1055, y: Y_UGND }, false);
wb.connectPins('PGND', C210.byNum['2'], { x: 1110, y: Y_UGND }, false);

const R203 = await placeVertical(PAGE_META, 'C17927', 1110, 330, '1', { designator: 'R203' });
const R202 = await placeVertical(PAGE_META, 'C17927', 1110, 400, '1', { designator: 'R202' });
const R201 = await placeVertical(PAGE_META, 'C17927', 1110, 470, '1', { designator: 'R201' });
wb.connectPins('PFC_VSENSE', R203.byNum['2'], { x: 1110, y: 280 }, false);
wb.connectPins('PFC_VS_M2', R202.byNum['2'], R203.byNum['1'], false, true);
wb.connectPins('PFC_VS_M1', R201.byNum['2'], R202.byNum['1'], false, true);
await wb.tiePinToFlag(PAGE_META, R201.byNum['1'], 'Power', 'V_PFC_400V', 0, 20, 0, false);

// 11. HS1 Dedicated Primary 95C OTP Sensor (v2.2 calibrated for 15.84V): RT201 (100k) + R213 (1.6k C17394) + D204 (1N4148W) -> LLC_DIS_LAT
await addText(PAGE_META, 1210, 455, 'v2.2 HS1(BD101+Q201) 专用初级 95℃ 过温保护 (R213=1.6k 适配 15.84V 线或接入 LLC_DIS_LAT)');
const RT201 = await placeVertical(PAGE_META, 'C13424', 1270, 345, '1', { designator: 'RT201' });
const R213 = await placeVertical(PAGE_META, 'C17394', 1270, 215, '1', { designator: 'R213' });
const D204 = await placeHoriz(PAGE_META, 'C81598', 1325, 280, '2', { designator: 'D204' }); // 2=A left (HS1_OTP_DIV), 1=K right (LLC_DIS_LAT)
await wb.tiePinToFlag(PAGE_META, RT201.byNum['1'], 'Power', 'VCC_PRI_15V', 0, 25, 0, false);
await wb.tiePinToFlag(PAGE_META, R213.byNum['2'], 'Ground', 'PGND', 0, -25, 0, false);
wb.pin('HS1_OTP_DIV', RT201.byNum['2']);
wb.pin('HS1_OTP_DIV', R213.byNum['1']);
wb.pin('HS1_OTP_DIV', D204.byNum['2']);
wb.seg('HS1_OTP_DIV', 1270, R213.byNum['1'].y, 1270, RT201.byNum['2'].y);
wb.seg('HS1_OTP_DIV', 1270, 280, D204.byNum['2'].x, 280);
wb.label('HS1_OTP_DIV', 1270, 245, 90);
await wb.tieOutwardLabel(PAGE_META, D204.byNum['1'], 'LLC_DIS_LAT', 55, 'right');

const flushP1 = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 15000 });
return { page: 'P1_EMI_PFC', flushP1 };
