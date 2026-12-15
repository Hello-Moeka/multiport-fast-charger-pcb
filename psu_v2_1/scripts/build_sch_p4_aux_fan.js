// Sheet 4/4: P4_Aux_Fan_Ctrl (Designators 600-799, v2.1)
//   - Primary 13.71V Non-Isolated Buck: U601 (LNK305DN-TL C567590) + L601 (XRNR8040-1mH/M C5339763) + D601/D602 (ES1J)
//   - Secondary Isolated 12V Module: PS601 (LD05-23B12R2 C911412) + F601 (C354900) + R601 (C479307) + TVS601 (C309948)
//   - K101 Relay Delay: C610=10uF/25V(C15850), R612/R613=2x100R 1206(C17901)
//   - Quiet Zero-RPM Fan Curve: R701=2.7k(C17530), R705=100k, R706=1.24k, R709=47k, R710=15k, R715=20k, U701=LM358DR2G(C7950), Q701=BCP53-16(C41375110)
const PAGE_META = {
  projectId: 'fdc2b9ac53029a9c63d18df81d9513170a890a261dcfbc33e17a1c9ebc49def5',
  schematicName: 'Schematic2',
  pageName: 'P4_Aux_Fan_Ctrl',
  pageUuid: '09f9e997a75aec3f',
};

const CODES_P4 = [
  'C567590', 'C5339763', 'C911412', 'C354900', 'PROJ:R601_KNP1W_12R', 'C309948', 'C7428234',
  'C81598', 'C19077414', 'C20526', 'C8545', 'C44589', 'C51904464', 'PROJ:LM358DR_SINGLE',
  'C41375110', 'C8598', 'C479760', 'C2297', 'C84256', 'PROJ:J701_HDR_2P', 'PROJ:J702_HDR_4P',
  'C149504', 'C35220', 'C49678', 'C15850', 'C17414', 'C17673',
  'C17901', 'C17530', 'C17709', 'C17378', 'C17633', 'C17713',
  'C4328', 'C17520', 'C17630', 'C17475', 'C17604',
];

await loadDevices(CODES_P4);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 90, 1120, 'SHEET 4/4: P4_Aux_Fan_Ctrl (v2.1) | 全现货双路辅助源(LNK305DN非隔离13.71V + 金升阳LD05-23B12R2隔离12V)、K101延时与静音风扇温控');
await addText(PAGE_META, 90, 1090, 'v2.1锁定：删除T601/VIPER22A；初级U601=LNK305DN(1mH,15k/2.2k稳13.71V,R612/613=100R)；次级PS601=LD05-23B12R2(F601=C354900 1A/300V + R601=C479307 12R绕线立式 + TVS601)；R701=2.7k+R715=20k Zero-RPM静音曲线。');

// =========================================================================
// BLOCK 1 (Upper-Left, x=105..805, y=585..1030):
//   Relay Delay Driver (Q601=2N7002) + Primary 13.71V Buck (U601=LNK305DN + L601=1mH)
// =========================================================================
const Y_PRI_15V = 985;
const Y_PRI_GND = 590;

wb.seg('PGND', 110, Y_PRI_GND, 745, Y_PRI_GND);
const pgAux = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 355, 560, 0);
wb.flagPt(pgAux);
wb.orth('PGND', 355, Y_PRI_GND, pgAux.x, pgAux.y, false);

// VCC_PRI_15V primary rail x=115..785 at y=985
wb.seg('VCC_PRI_15V', 115, Y_PRI_15V, 785, Y_PRI_15V);
const pfPri15 = await placeNetFlag(PAGE_META, 'Power', 'VCC_PRI_15V', 330, 1015, 0);
wb.flagPt(pfPri15);
wb.orth('VCC_PRI_15V', 330, Y_PRI_15V, pfPri15.x, pfPri15.y, false);

// --- Sub-block 1A (x=115..345): ~150ms Relay Delay Driver (R610=33k, C610=10uF/25V, R612||R613=2x100R) ---
await addText(PAGE_META, 105, 1035, '初级继电器延时(2N7002+33k/10uF, R612||R613=100R) + LNK305DN 非隔离 13.71V Buck');
const R610 = await placeVertical(PAGE_META, 'C17633', 115, 880, '1', { designator: 'R610' }); // 33k
const C610 = await placeVertical(PAGE_META, 'C15850', 115, 700, '1', { designator: 'C610' }); // 10uF/25V 0805
const R611 = await placeHoriz(PAGE_META, 'C17414', 160, 775, '1', { designator: 'R611' });    // 10k to Q601.G
const R614 = await placeVertical(PAGE_META, 'C17713', 200, 690, '1', { designator: 'R614' }); // 47k G-S
const C612 = await placeVertical(PAGE_META, 'C49678', 235, 690, '1', { designator: 'C612' }); // 100nF G-S
const Q601 = await placeComp(PAGE_META, 'C8545', 275, 775, { rot: 0, designator: 'Q601' });   // 2N7002: 1=G, 2=S, 3=D

wb.connectPins('VCC_PRI_15V', R610.byNum['1'], { x: 115, y: Y_PRI_15V }, false);
wb.connectPins('PGND', C610.byNum['2'], { x: 115, y: Y_PRI_GND }, false);
wb.pin('RELAY_RC_DLY', R610.byNum['2']);
wb.pin('RELAY_RC_DLY', C610.byNum['1']);
wb.pin('RELAY_RC_DLY', R611.byNum['1']);
wb.seg('RELAY_RC_DLY', 115, C610.byNum['1'].y, 115, R610.byNum['2'].y);
wb.seg('RELAY_RC_DLY', 115, 775, R611.byNum['1'].x, 775);
wb.label('RELAY_RC_DLY', 115, 815, 90);

wb.pin('RELAY_Q601_B', R611.byNum['2']);
wb.pin('RELAY_Q601_B', R614.byNum['1']);
wb.pin('RELAY_Q601_B', C612.byNum['1']);
wb.pin('RELAY_Q601_B', Q601.byNum['1']);
wb.seg('RELAY_Q601_B', R611.byNum['2'].x, 775, Q601.byNum['1'].x, 775);
wb.seg('RELAY_Q601_B', 200, R614.byNum['1'].y, 200, 775);
wb.seg('RELAY_Q601_B', 235, C612.byNum['1'].y, 235, 775);
wb.label('RELAY_Q601_B', 215, 775, 0);

wb.connectPins('PGND', R614.byNum['2'], { x: 200, y: Y_PRI_GND }, false);
wb.connectPins('PGND', C612.byNum['2'], { x: 235, y: Y_PRI_GND }, false);
wb.connectPins('PGND', Q601.byNum['2'], { x: Q601.byNum['2'].x, y: Y_PRI_GND }, false);

// 2x 100R 1206 (R612 || R613) dropping 13.71V -> 12.04V K101 Coil + C611 + Freewheeling D604
const R612 = await placeVertical(PAGE_META, 'C17901', 180, 930, '1', { designator: 'R612' });
const R613 = await placeVertical(PAGE_META, 'C17901', 225, 930, '1', { designator: 'R613' });
const C611 = await placeVertical(PAGE_META, 'C49678', 325, 690, '1', { designator: 'C611' });
const D604 = await placeVertical(PAGE_META, 'C81598', 285, 845, '1', { designator: 'D604' });

wb.connectPins('VCC_PRI_15V', R612.byNum['1'], { x: 180, y: Y_PRI_15V }, false);
wb.connectPins('VCC_PRI_15V', R613.byNum['1'], { x: 225, y: Y_PRI_15V }, false);

wb.pin('RELAY_COIL_POS', R612.byNum['2']);
wb.pin('RELAY_COIL_POS', R613.byNum['2']);
wb.pin('RELAY_COIL_POS', D604.byNum['1']);
wb.pin('RELAY_COIL_POS', C611.byNum['1']);
wb.poly('RELAY_COIL_POS', [[180, R612.byNum['2'].y], [180, 885], [325, 885], [325, C611.byNum['1'].y]]);
wb.seg('RELAY_COIL_POS', 225, 885, 225, R613.byNum['2'].y);
wb.seg('RELAY_COIL_POS', 285, D604.byNum['1'].y, 285, 885);
wb.label('RELAY_COIL_POS', 255, 885, 0);
wb.connectPins('PGND', C611.byNum['2'], { x: 325, y: Y_PRI_GND }, false);

wb.pin('RELAY_COIL_DRV', Q601.byNum['3']);
wb.pin('RELAY_COIL_DRV', D604.byNum['2']);
wb.seg('RELAY_COIL_DRV', 285, Q601.byNum['3'].y, 285, D604.byNum['2'].y);
wb.seg('RELAY_COIL_DRV', 285, 810, 315, 810);
wb.label('RELAY_COIL_DRV', 300, 810, 0);

// --- Sub-block 1B (x=370..500): VCC_PRI_15V Output Filter C601 (100uF/25V), C604 (100nF), ZD601 (18V), Preload R604 (2.0k) ---
const C601 = await placeVertical(PAGE_META, 'C44589', 370, 865, '1', { designator: 'C601' });
const C604 = await placeVertical(PAGE_META, 'C49678', 410, 865, '1', { designator: 'C604' });
const ZD601 = await placeVertical(PAGE_META, 'C19077414', 450, 865, '1', { designator: 'ZD601' });
const R604 = await placeVertical(PAGE_META, 'C17604', 490, 865, '1', { designator: 'R604' });

wb.connectPins('VCC_PRI_15V', C601.byNum['1'], { x: 370, y: Y_PRI_15V }, false);
wb.connectPins('VCC_PRI_15V', C604.byNum['1'], { x: 410, y: Y_PRI_15V }, false);
wb.connectPins('VCC_PRI_15V', ZD601.byNum['1'], { x: 450, y: Y_PRI_15V }, false);
wb.connectPins('VCC_PRI_15V', R604.byNum['1'], { x: 490, y: Y_PRI_15V }, false);

wb.seg('PGND', 370, 800, 490, 800);
wb.seg('PGND', 370, Y_PRI_GND, 370, 800);
wb.connectPins('PGND', C601.byNum['2'], { x: 370, y: 800 }, false);
wb.connectPins('PGND', C604.byNum['2'], { x: 410, y: 800 }, false);
wb.connectPins('PGND', ZD601.byNum['2'], { x: 450, y: 800 }, false);
wb.connectPins('PGND', R604.byNum['2'], { x: 490, y: 800 }, false);

// --- Sub-block 1C (x=520..785): PI LNK305DN-TL (U601) High-Side Buck -> 13.71V VCC_PRI_15V ---
// U601 at (685, 685): 1=BP(655,705), 2=FB(655,695), 4=D(655,675), 5=S(715,675), 6=S(715,685), 7=S(715,695), 8=S(715,705)
const U601 = await placeComp(PAGE_META, 'C567590', 685, 685, { rot: 0, designator: 'U601' });
await wb.tiePinToFlag(PAGE_META, U601.byNum['4'], 'Power', 'V_PFC_400V', -55, 0, 0, true);

// Freewheeling Diode D601 (ES1J: 1=K top -> LNK_SW_NODE, 2=A bot -> PGND) at (745, 645)
const D601 = await placeVertical(PAGE_META, 'C7428234', 745, 645, '1', { designator: 'D601' });
wb.connectPins('PGND', D601.byNum['2'], { x: 745, y: Y_PRI_GND }, false);

// Buck Inductor L601 (XRNR8040-1mH/M) placed horizontally at (765, 815): 1=left (LNK_SW_NODE), 2=right (VCC_PRI_15V)
const L601 = await placeHoriz(PAGE_META, 'C5339763', 765, 815, '1', { designator: 'L601' });
wb.pin('VCC_PRI_15V', L601.byNum['2']);
wb.poly('VCC_PRI_15V', [[L601.byNum['2'].x, L601.byNum['2'].y], [785, L601.byNum['2'].y], [785, Y_PRI_15V]]);

// Feedback Diode D602 (ES1J: 2=A right -> VCC_PRI_15V, 1=K left -> LNK_FB_SUP) at (665, 920)
const D602 = await placeHoriz(PAGE_META, 'C7428234', 665, 920, '1', { designator: 'D602' });
wb.pin('VCC_PRI_15V', D602.byNum['2']);
wb.poly('VCC_PRI_15V', [[D602.byNum['2'].x, 920], [725, 920], [725, Y_PRI_15V]]);

// Sample Cap C605 (10uF/25V), Upper FB R602 (15k), Lower FB R603 (2.2k), BP Cap C603 (100nF)
const C605 = await placeVertical(PAGE_META, 'C15850', 610, 845, '1', { designator: 'C605' });  // 1=865, 2=825
const R602 = await placeVertical(PAGE_META, 'C17475', 565, 880, '1', { designator: 'R602' });  // 1=900, 2=860
const R603 = await placeVertical(PAGE_META, 'C17520', 565, 800, '1', { designator: 'R603' });  // 1=820, 2=780
const C603 = await placeVertical(PAGE_META, 'C49678', 525, 795, '1', { designator: 'C603' });  // 1=815, 2=775

// LNK_FB_SUP (y=920): D602.1 -> C605.1 -> R602.1
wb.pin('LNK_FB_SUP', D602.byNum['1']);
wb.pin('LNK_FB_SUP', C605.byNum['1']);
wb.pin('LNK_FB_SUP', R602.byNum['1']);
wb.poly('LNK_FB_SUP', [[D602.byNum['1'].x, 920], [565, 920], [565, R602.byNum['1'].y]]);
wb.seg('LNK_FB_SUP', 610, C605.byNum['1'].y, 610, 920);
wb.label('LNK_FB_SUP', 590, 920, 0);

// LNK_FB_PRI: R602.2 -> R603.1 -> U601.2 (FB)
wb.pin('LNK_FB_PRI', R602.byNum['2']);
wb.pin('LNK_FB_PRI', R603.byNum['1']);
wb.pin('LNK_FB_PRI', U601.byNum['2']);
wb.seg('LNK_FB_PRI', 565, R603.byNum['1'].y, 565, R602.byNum['2'].y);
wb.poly('LNK_FB_PRI', [[565, 840], [590, 840], [590, U601.byNum['2'].y], [U601.byNum['2'].x, U601.byNum['2'].y]]);
wb.label('LNK_FB_PRI', 590, 805, 90);

// LNK_BP: C603.1 -> U601.1 (BP)
wb.pin('LNK_BP', C603.byNum['1']);
wb.pin('LNK_BP', U601.byNum['1']);
wb.poly('LNK_BP', [[525, C603.byNum['1'].y], [505, C603.byNum['1'].y], [505, U601.byNum['1'].y], [U601.byNum['1'].x, U601.byNum['1'].y]]);
wb.label('LNK_BP', 505, 750, 90);

// LNK_SW_NODE horizontal spine y=760: C603.2, R603.2, C605.2, L601.1, D601.1, U601.5..8 (S)
wb.pin('LNK_SW_NODE', C603.byNum['2']);
wb.pin('LNK_SW_NODE', R603.byNum['2']);
wb.pin('LNK_SW_NODE', C605.byNum['2']);
wb.pin('LNK_SW_NODE', L601.byNum['1']);
wb.pin('LNK_SW_NODE', D601.byNum['1']);
wb.seg('LNK_SW_NODE', 525, 760, 745, 760);
wb.seg('LNK_SW_NODE', 525, 760, 525, C603.byNum['2'].y);
wb.seg('LNK_SW_NODE', 565, 760, 565, R603.byNum['2'].y);
wb.seg('LNK_SW_NODE', 610, 760, 610, C605.byNum['2'].y);
wb.seg('LNK_SW_NODE', 745, D601.byNum['1'].y, 745, L601.byNum['1'].y);
for (const p of ['5', '6', '7', '8']) {
  wb.pin('LNK_SW_NODE', U601.byNum[p]);
  wb.seg('LNK_SW_NODE', U601.byNum[p].x, U601.byNum[p].y, 730, U601.byNum[p].y);
}
wb.seg('LNK_SW_NODE', 730, U601.byNum['5'].y, 730, 760);
wb.label('LNK_SW_NODE', 660, 760, 0);

// =========================================================================
// BLOCK 2 (Upper-Right, x=830..1535, y=585..1030):
//   Secondary Isolated 12.0V Module PS601 (LD05-23B12R2 C911412) + F601 + R601 + TVS601
// =========================================================================
await addText(PAGE_META, 830, 1035, '次级隔离 AUX_SEC_12V: 金升阳 LD05-23B12R2 (4000VAC) + 立式慢断 F601(C354900 1A/300V) + 立式绕线 R601(C479307 12R/1W) + TVS601');
const Y_SEC_12V = 965;
const Y_SEC_GND = 590;

wb.seg('SGND', 1050, Y_SEC_GND, 1445, Y_SEC_GND);
const sgAux12 = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 1200, 560, 0);
wb.flagPt(sgAux12);
wb.orth('SGND', 1200, Y_SEC_GND, sgAux12.x, sgAux12.y, false);

// PS601 (LD05-23B12R2 C911412) at (1000, 835):
//   Left (965): 1=ACN(840), 2=ACL(830) | Right (1035): 5=+VO(840), 4=-VO(830)
const PS601 = await placeComp(PAGE_META, 'C911412', 1000, 835, { rot: 0, designator: 'PS601' });

// Primary AC feed to PS601: AC_L_FUSED -> F601 (1A/300V C354900) -> R601 (12R/1W KNP1W C479307) -> PS601.2 (ACL); AC_N_IN -> PS601.1 (ACN)
const F601 = await placeHoriz(PAGE_META, 'C354900', 870, 780, '1', { designator: 'F601' });
const R601 = await placeHoriz(PAGE_META, 'PROJ:R601_KNP1W_12R', 935, 780, '1', { designator: 'R601' });
await wb.tieOutwardLabel(PAGE_META, F601.byNum['1'], 'AC_L_FUSED', 40, 'left');
wb.connectPins('AC_AUX_FUSED', F601.byNum['2'], R601.byNum['1'], true, true);
wb.pin('AC_AUX_LIM', R601.byNum['2']);
wb.pin('AC_AUX_LIM', PS601.byNum['2']);
wb.poly('AC_AUX_LIM', [[R601.byNum['2'].x, R601.byNum['2'].y], [960, R601.byNum['2'].y], [960, PS601.byNum['2'].y], [PS601.byNum['2'].x, PS601.byNum['2'].y]]);
wb.label('AC_AUX_LIM', 960, 800, 90);
await wb.tieOutwardLabel(PAGE_META, PS601.byNum['1'], 'AC_N_IN', 55, 'left');

// Secondary DC output: PS601.5 (+VO) -> AUX_SEC_12V (y=965), PS601.4 (-VO) -> SGND (y=590)
wb.pin('AUX_SEC_12V', PS601.byNum['5']);
wb.poly('AUX_SEC_12V', [[PS601.byNum['5'].x, PS601.byNum['5'].y], [1060, PS601.byNum['5'].y], [1060, Y_SEC_12V], [1445, Y_SEC_12V]]);
const pfSec12 = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 1200, 1000, 0);
wb.flagPt(pfSec12);
wb.orth('AUX_SEC_12V', 1200, Y_SEC_12V, pfSec12.x, pfSec12.y, false);

wb.pin('SGND', PS601.byNum['4']);
wb.poly('SGND', [[PS601.byNum['4'].x, PS601.byNum['4'].y], [1050, PS601.byNum['4'].y], [1050, Y_SEC_GND]]);

// Protection TVS601 (SMBJ20A C309948: 1=K top -> AUX_SEC_12V, 2=A bot -> SGND) + Filter Caps + Bleeder R609
for (const [des, code, xC] of [
  ['TVS601', 'C309948', 1105],
  ['C602', 'C51904464', 1160],
  ['C606', 'C49678', 1215],
  ['C607', 'C15850', 1270],
  ['C608', 'C49678', 1325],
  ['C609', 'C49678', 1380],
  ['R609', 'C17673', 1435],
]) {
  const ca = await placeVertical(PAGE_META, code, xC, 785, '1', { designator: des });
  wb.connectPins('AUX_SEC_12V', ca.byNum['1'], { x: xC, y: Y_SEC_12V }, false);
  wb.connectPins('SGND', ca.byNum['2'], { x: xC, y: Y_SEC_GND }, false);
}

// =========================================================================
// BLOCK 3 (Lower-Left & Center, x=110..1150, y=145..525):
//   High-Side NTC Fan Linear Regulator with Open-Wire 100% Full-Speed Failsafe (R701=2.7k)
// =========================================================================
await addText(PAGE_META, 105, 550, '高边 NTC Zero-RPM 静音温控 (<=45℃ 停转 0V -> 52℃ 5.1V 静音起步 -> 62℃ 11.75V 满速；NTC 断线仍强制 100% 满速)');
const Y_FAN_12V = 500;
const Y_FAN_GND = 150;

wb.seg('AUX_SEC_12V', 120, Y_FAN_12V, 965, Y_FAN_12V);
const pfFan12 = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 350, 525, 0);
wb.flagPt(pfFan12);
wb.orth('AUX_SEC_12V', 350, Y_FAN_12V, pfFan12.x, pfFan12.y, false);

wb.seg('SGND', 120, Y_FAN_GND, 1130, Y_FAN_GND);
const sgFan = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 560, 120, 0);
wb.flagPt(sgFan);
wb.orth('SGND', 560, Y_FAN_GND, sgFan.x, sgFan.y, false);

// 1) High-Side NTC Sensing: RT701 (10k B=3950) from AUX_SEC_12V -> FAN_NTC_NODE -> R701 (2.7k) || R702 (470k) || C701 (100nF) to SGND
const RT701 = await placeVertical(PAGE_META, 'C479760', 120, 420, '1', { designator: 'RT701' });
const R701 = await placeVertical(PAGE_META, 'C17530', 120, 235, '1', { designator: 'R701' }); // 2.7k (v2.1 quiet curve)
const R702 = await placeVertical(PAGE_META, 'C17709', 165, 235, '1', { designator: 'R702' }); // 470k
const C701 = await placeVertical(PAGE_META, 'C49678', 210, 235, '1', { designator: 'C701' }); // 100nF

wb.connectPins('AUX_SEC_12V', RT701.byNum['1'], { x: 120, y: Y_FAN_12V }, false);
wb.connectPins('SGND', R701.byNum['2'], { x: 120, y: Y_FAN_GND }, false);
wb.connectPins('SGND', R702.byNum['2'], { x: 165, y: Y_FAN_GND }, false);
wb.connectPins('SGND', C701.byNum['2'], { x: 210, y: Y_FAN_GND }, false);

// 2) Open-Wire Threshold Divider (0.15V): R703 (100k) + R704 (1.24k) + C702 (100nF) at x=265..310
const R703 = await placeVertical(PAGE_META, 'C149504', 265, 420, '1', { designator: 'R703' });
const R704 = await placeVertical(PAGE_META, 'C17378', 265, 235, '1', { designator: 'R704' }); // 1.24k
const C702 = await placeVertical(PAGE_META, 'C49678', 310, 235, '1', { designator: 'C702' });
wb.connectPins('AUX_SEC_12V', R703.byNum['1'], { x: 265, y: Y_FAN_12V }, false);
wb.connectPins('SGND', R704.byNum['2'], { x: 265, y: Y_FAN_GND }, false);
wb.connectPins('SGND', C702.byNum['2'], { x: 310, y: Y_FAN_GND }, false);

// 3) U701 (LM358DR2G C7950 single symbol wrapper) at (425, 355) rot=180
const U701 = await placeComp(PAGE_META, 'PROJ:LM358DR_SINGLE', 425, 355, {
  rot: 180,
  designator: 'U701',
});

wb.pin('FAN_OPEN_TH', R703.byNum['2']);
wb.pin('FAN_OPEN_TH', R704.byNum['1']);
wb.pin('FAN_OPEN_TH', C702.byNum['1']);
wb.pin('FAN_OPEN_TH', U701.byNum['5']);
wb.seg('FAN_OPEN_TH', 265, R704.byNum['1'].y, 265, R703.byNum['2'].y);
wb.poly('FAN_OPEN_TH', [[265, 315], [310, 315], [310, C702.byNum['1'].y]]);
wb.poly('FAN_OPEN_TH', [[310, 315], [340, 315], [340, U701.byNum['5'].y], [U701.byNum['5'].x, U701.byNum['5'].y]]);
wb.label('FAN_OPEN_TH', 290, 315, 0);

const D702 = await placeHoriz(PAGE_META, 'C8598', 545, 455, '2', { designator: 'D702' });
wb.pin('FAN_NTC_NODE', RT701.byNum['2']);
wb.pin('FAN_NTC_NODE', R701.byNum['1']);
wb.pin('FAN_NTC_NODE', R702.byNum['1']);
wb.pin('FAN_NTC_NODE', C701.byNum['1']);
wb.pin('FAN_NTC_NODE', U701.byNum['6']);
wb.pin('FAN_NTC_NODE', D702.byNum['2']);
wb.seg('FAN_NTC_NODE', 120, R701.byNum['1'].y, 120, RT701.byNum['2'].y);
wb.poly('FAN_NTC_NODE', [[120, 360], [U701.byNum['6'].x, U701.byNum['6'].y]]);
wb.seg('FAN_NTC_NODE', 165, R702.byNum['1'].y, 165, 360);
wb.seg('FAN_NTC_NODE', 210, C701.byNum['1'].y, 210, 455);
wb.seg('FAN_NTC_NODE', 210, 455, D702.byNum['2'].x, 455);
wb.label('FAN_NTC_NODE', 185, 360, 0);

const D703 = await placeHoriz(PAGE_META, 'C8598', 545, 295, '2', { designator: 'D703' });
wb.pin('FAN_OPEN_CMP', U701.byNum['7']);
wb.pin('FAN_OPEN_CMP', D703.byNum['2']);
wb.poly('FAN_OPEN_CMP', [[U701.byNum['7'].x, U701.byNum['7'].y], [355, U701.byNum['7'].y], [355, 295], [D703.byNum['2'].x, 295]]);
wb.label('FAN_OPEN_CMP', 440, 295, 0);

const C704 = await placeVertical(PAGE_META, 'C49678', 370, 205, '1', { designator: 'C704' });
const pfU701Vcc = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 405, 265, 0);
wb.flagPt(pfU701Vcc);
wb.pin('AUX_SEC_12V', U701.byNum['8']);
wb.pin('AUX_SEC_12V', C704.byNum['1']);
wb.poly('AUX_SEC_12V', [[U701.byNum['8'].x, U701.byNum['8'].y], [370, U701.byNum['8'].y], [370, C704.byNum['1'].y]]);
wb.poly('AUX_SEC_12V', [[370, 245], [405, 245], [pfU701Vcc.x, pfU701Vcc.y]]);
wb.connectPins('SGND', C704.byNum['2'], { x: 370, y: Y_FAN_GND }, false);

const sgU701g = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 490, 385, 0);
wb.flagPt(sgU701g);
wb.pin('SGND', U701.byNum['4']);
wb.poly('SGND', [[U701.byNum['4'].x, U701.byNum['4'].y], [490, U701.byNum['4'].y], [sgU701g.x, sgU701g.y]]);

// 4) Cold Quiet-Floor Divider (0.147V < Vf_D701 for Zero-RPM; keep pads for optional minimum floor): R705 (100k) + R706 (1.24k) + D701 (B5819W)
const R705 = await placeVertical(PAGE_META, 'C149504', 675, 460, '1', { designator: 'R705' }); // 100k
const R706 = await placeVertical(PAGE_META, 'C17378', 675, 380, '1', { designator: 'R706' }); // 1.24k
const D701 = await placeHoriz(PAGE_META, 'C8598', 625, 420, '1', { designator: 'D701' });
wb.connectPins('AUX_SEC_12V', R705.byNum['1'], { x: 675, y: Y_FAN_12V }, false);
await wb.tiePinToFlag(PAGE_META, R706.byNum['2'], 'Ground', 'SGND', 0, -20, 0, false);
wb.pin('FAN_FLOOR_REF', R705.byNum['2']);
wb.pin('FAN_FLOOR_REF', R706.byNum['1']);
wb.pin('FAN_FLOOR_REF', D701.byNum['2']);
wb.seg('FAN_FLOOR_REF', 675, R706.byNum['1'].y, 675, R705.byNum['2'].y);
wb.seg('FAN_FLOOR_REF', D701.byNum['2'].x, 420, 675, 420);
wb.label('FAN_FLOOR_REF', 660, 420, 0);

const R707 = await placeVertical(PAGE_META, 'C4328', 585, 225, '1', { designator: 'R707' });
const C703 = await placeVertical(PAGE_META, 'C49678', 630, 225, '1', { designator: 'C703' });
wb.pin('FAN_CMD_MAX', D702.byNum['1']);
wb.pin('FAN_CMD_MAX', D701.byNum['1']);
wb.pin('FAN_CMD_MAX', D703.byNum['1']);
wb.pin('FAN_CMD_MAX', U701.byNum['3']);
wb.pin('FAN_CMD_MAX', R707.byNum['1']);
wb.pin('FAN_CMD_MAX', C703.byNum['1']);
wb.poly('FAN_CMD_MAX', [[D702.byNum['1'].x, 455], [585, 455], [585, R707.byNum['1'].y]]);
wb.seg('FAN_CMD_MAX', 585, 420, D701.byNum['1'].x, 420);
wb.seg('FAN_CMD_MAX', D703.byNum['1'].x, 295, 585, 295);
wb.seg('FAN_CMD_MAX', U701.byNum['3'].x, 360, 585, 360);
wb.poly('FAN_CMD_MAX', [[585, 275], [630, 275], [630, C703.byNum['1'].y]]);
wb.label('FAN_CMD_MAX', 530, 360, 0);
wb.connectPins('SGND', R707.byNum['2'], { x: 585, y: Y_FAN_GND }, false);
wb.connectPins('SGND', C703.byNum['2'], { x: 630, y: Y_FAN_GND }, false);

// 5) Closed-Loop 2x Linear Regulator Stage: U701.1 -> R708 (2.2k) -> Q702 (MMBT3904) -> R711 (330R) -> Q701 (BCP53-16 C41375110)
const R708 = await placeHoriz(PAGE_META, 'C17520', 745, 265, '1', { designator: 'R708' });
const Q702 = await placeComp(PAGE_META, 'C20526', 815, 265, { rot: 0, designator: 'Q702' });
const R711 = await placeVertical(PAGE_META, 'C17630', 825, 350, '1', { designator: 'R711' });
const R712 = await placeVertical(PAGE_META, 'C17414', 865, 455, '1', { designator: 'R712' });
// C41375110 at (945,420) rot=180: 1=B(965,420), 3=E(945,440 TOP), 2=C(945,400 BOT), 4=C(935,400 BOT)
const Q701 = await placeComp(PAGE_META, 'C41375110', 945, 420, { rot: 180, designator: 'Q701' });

wb.pin('FAN_AMP_OUT', U701.byNum['1']);
wb.pin('FAN_AMP_OUT', R708.byNum['1']);
wb.poly('FAN_AMP_OUT', [[U701.byNum['1'].x, 340], [520, 340], [520, 265], [R708.byNum['1'].x, 265]]);
wb.label('FAN_AMP_OUT', 690, 265, 0);

wb.connectPins('FAN_Q702_B', R708.byNum['2'], Q702.byNum['1'], true, true);
wb.connectPins('SGND', Q702.byNum['2'], { x: Q702.byNum['2'].x, y: Y_FAN_GND }, false);
wb.connectPins('FAN_Q702_C', Q702.byNum['3'], R711.byNum['2'], false, true);

wb.connectPins('AUX_SEC_12V', R712.byNum['1'], { x: 865, y: Y_FAN_12V }, false);
wb.connectPins('AUX_SEC_12V', Q701.byNum['3'], { x: Q701.byNum['3'].x, y: Y_FAN_12V }, false);

wb.pin('FAN_Q701_BASE', R711.byNum['1']);
wb.pin('FAN_Q701_BASE', R712.byNum['2']);
wb.pin('FAN_Q701_BASE', Q701.byNum['1']);
wb.poly('FAN_Q701_BASE', [[825, R711.byNum['1'].y], [825, 415], [865, 415], [865, R712.byNum['2'].y]]);
wb.poly('FAN_Q701_BASE', [[865, 415], [865, 465], [975, 465], [975, Q701.byNum['1'].y], [Q701.byNum['1'].x, Q701.byNum['1'].y]]);
wb.label('FAN_Q701_BASE', 895, 465, 0);

const R709 = await placeVertical(PAGE_META, 'C17713', 1015, 315, '1', { designator: 'R709' }); // 47k
const R710 = await placeVertical(PAGE_META, 'C17475', 1015, 215, '1', { designator: 'R710' }); // 15k
const R715 = await placeVertical(PAGE_META, 'C4328', 945, 305, '1', { designator: 'R715' }); // 20k offset pullup for Zero-RPM
const C705 = await placeVertical(PAGE_META, 'C15850', 1075, 265, '1', { designator: 'C705' });
const J701 = await placeComp(PAGE_META, 'PROJ:J701_HDR_2P', 1150, 360, { rot: 0, designator: 'J701' });

wb.pin('FAN_OUT_PWM_LIN', Q701.byNum['2']);
wb.pin('FAN_OUT_PWM_LIN', Q701.byNum['4']);
wb.pin('FAN_OUT_PWM_LIN', R709.byNum['1']);
wb.pin('FAN_OUT_PWM_LIN', C705.byNum['1']);
wb.pin('FAN_OUT_PWM_LIN', J701.byNum['1']);
wb.poly('FAN_OUT_PWM_LIN', [[Q701.byNum['4'].x, Q701.byNum['4'].y], [Q701.byNum['4'].x, 365], [J701.byNum['1'].x, J701.byNum['1'].y]]);
wb.orth('FAN_OUT_PWM_LIN', Q701.byNum['2'].x, Q701.byNum['2'].y, Q701.byNum['2'].x, 365, false);
wb.seg('FAN_OUT_PWM_LIN', 1015, R709.byNum['1'].y, 1015, 365);
wb.seg('FAN_OUT_PWM_LIN', 1075, C705.byNum['1'].y, 1075, 365);
wb.label('FAN_OUT_PWM_LIN', 1050, 365, 0);

wb.connectPins('SGND', R710.byNum['2'], { x: 1015, y: Y_FAN_GND }, false);
wb.connectPins('SGND', C705.byNum['2'], { x: 1075, y: Y_FAN_GND }, false);
wb.pin('SGND', J701.byNum['2']);
wb.poly('SGND', [[J701.byNum['2'].x, J701.byNum['2'].y], [1115, J701.byNum['2'].y], [1115, Y_FAN_GND]]);

await wb.tiePinToFlag(PAGE_META, R715.byNum['1'], 'Power', 'AUX_SEC_12V', 0, 20, 0, false);
wb.pin('FAN_FB_HALF', R715.byNum['2']);
wb.pin('FAN_FB_HALF', R709.byNum['2']);
wb.pin('FAN_FB_HALF', R710.byNum['1']);
wb.seg('FAN_FB_HALF', 1015, R710.byNum['1'].y, 1015, R709.byNum['2'].y);
wb.poly('FAN_FB_HALF', [[945, R715.byNum['2'].y], [945, 265], [1015, 265]]);
wb.label('FAN_FB_HALF', 980, 265, 0);

wb.pin('FAN_FB_HALF', U701.byNum['2']);
wb.poly('FAN_FB_HALF', [[U701.byNum['2'].x, 350], [505, 350], [505, 320], [565, 320]]);
wb.label('FAN_FB_HALF', 540, 320, 0);

// =========================================================================
// BLOCK 4 (Lower-Right above title block, x=1225..1545, y=260..525):
//   PWR_OK (Green LED701) + FAULT (Red LED702) + 4P Panel Header J702
// =========================================================================
await addText(PAGE_META, 1220, 550, '双色状态指示灯与外壳面板排针 J702');
const J702 = await placeComp(PAGE_META, 'PROJ:J702_HDR_4P', 1505, 390, { rot: 0, designator: 'J702' });

const R713 = await placeHoriz(PAGE_META, 'C17673', 1295, 455, '1', { designator: 'R713' });
const LED701 = await placeVertical(PAGE_META, 'C2297', 1365, 395, '1', { designator: 'LED701' });
await wb.tiePinToFlag(PAGE_META, R713.byNum['1'], 'Power', 'VOUT_31V5', -35, 15, 0, true);

wb.pin('LED_PWROK_ANODE', R713.byNum['2']);
wb.pin('LED_PWROK_ANODE', LED701.byNum['1']);
wb.pin('LED_PWROK_ANODE', J702.byNum['1']);
wb.poly('LED_PWROK_ANODE', [[R713.byNum['2'].x, 455], [1445, 455], [1445, 405], [1485, 405]]);
wb.seg('LED_PWROK_ANODE', 1365, LED701.byNum['1'].y, 1365, 455);
wb.label('LED_PWROK_ANODE', 1405, 455, 0);

const sgLed = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 1365, 315, 0);
wb.flagPt(sgLed);
wb.pin('SGND', LED701.byNum['2']);
wb.pin('SGND', J702.byNum['2']);
wb.seg('SGND', 1365, sgLed.y, 1365, LED701.byNum['2'].y);
wb.poly('SGND', [[1365, 355], [1430, 355], [1430, 395], [1485, 395]]);

// Red FAULT LED702 (NCD0805R1 C84256: 2=+, 1=-) + R714 (2.2k from AUX_SEC_12V)
const R714 = await placeHoriz(PAGE_META, 'C17520', 1295, 295, '1', { designator: 'R714' });
const LED702 = await placeHoriz(PAGE_META, 'C84256', 1390, 295, '2', { designator: 'LED702' });
await wb.tiePinToFlag(PAGE_META, R714.byNum['1'], 'Power', 'AUX_SEC_12V', -35, 15, 0, true);

wb.pin('LED_FAULT_ANODE', R714.byNum['2']);
wb.pin('LED_FAULT_ANODE', LED702.byNum['2']);
wb.pin('LED_FAULT_ANODE', J702.byNum['3']);
wb.seg('LED_FAULT_ANODE', R714.byNum['2'].x, 295, LED702.byNum['2'].x, 295);
wb.poly('LED_FAULT_ANODE', [[1345, 295], [1345, 265], [1455, 265], [1455, 385], [1485, 385]]);
wb.label('LED_FAULT_ANODE', 1395, 265, 0);

wb.pin('FAULT_LATCH_SEC', LED702.byNum['1']);
wb.pin('FAULT_LATCH_SEC', J702.byNum['4']);
wb.poly('FAULT_LATCH_SEC', [[LED702.byNum['1'].x, 295], [1470, 295], [1470, 375], [1485, 375]]);
wb.label('FAULT_LATCH_SEC', 1440, 295, 0);

const flushP4 = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 15000 });
return { page: 'P4_Aux_Fan_Ctrl', flushP4 };
