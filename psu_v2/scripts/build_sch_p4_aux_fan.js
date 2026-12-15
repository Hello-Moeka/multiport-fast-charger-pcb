// Sheet 4/4: P4_Aux_Fan_Ctrl (Designators 600-799, v2: +D602A/B, C613, C614, R615, 2N7002 Q601)
const PAGE_META = {
  projectId: '1dd4eced51f5b75cd3015dde1cb26e9cfd2ee47fc8fc3df303e3a11afe4b733d',
  schematicName: 'Schematic2',
  pageName: 'P4_Aux_Fan_Ctrl',
  pageUuid: '09f9e997a75aec3f',
};

const CODES_P4 = [
  'PROJ:U601_VIPER22A_SO8', 'PROJ:T601_EE19_TIW', 'C23892', 'C79882', 'C330229', 'C7428234', 'C16015',
  'C2099', 'C19077414', 'C5143135', 'C8545', 'C44589', 'C432364', 'C51904464', 'PROJ:LM358DR_SINGLE',
  'C5378684', 'C64885', 'C479760', 'C2297', 'C2889166', 'PROJ:J701_HDR_2P', 'PROJ:J702_HDR_4P',
  'C17407', 'C325905', 'C35220', 'C49678', 'C15850', 'C84376', 'C17513', 'C17673', 'C325788',
  'C429130', 'C86052', 'C137579', 'C844627', 'C17378', 'C706276', 'C17713', 'C17903',
  'C114566', 'C17520', 'C17630',
];

await loadDevices(CODES_P4);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 90, 1120, 'SHEET 4/4: P4_Aux_Fan_Ctrl (v2) | 10W独立反激辅助源(双管隔离VDD_VIPER)、2N7002继电器延时、NTC断线满速温控风扇与状态指示');
await addText(PAGE_META, 90, 1090, 'v2锁定：D602A+C613(22uF/50V)+C614专供VDD_VIPER(U601.4/U603.4)，D602B+R615(10R)供VCC_PRI_15V；Q601=2N7002+33k/4.7uF/10k/47k稳态11.82V；C607/C705=10uF/25V。');

// =========================================================================
// BLOCK 1 (Upper-Left, x=110..810, y=605..1030):
//   140ms Relay Delay + VIPER22ADIP-E (U601) + EE19 Flyback Transformer (T601)
// =========================================================================
const Y_PRI_15V = 985;
const Y_PRI_GND = 605;

wb.seg('PGND', 110, Y_PRI_GND, 595, Y_PRI_GND);
const pgAux = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 355, 575, 0);
wb.flagPt(pgAux);
wb.orth('PGND', 355, Y_PRI_GND, pgAux.x, pgAux.y, false);

// VCC_PRI_15V primary rail x=115..465 at y=985
wb.seg('VCC_PRI_15V', 115, Y_PRI_15V, 465, Y_PRI_15V);
const pfPri15 = await placeNetFlag(PAGE_META, 'Power', 'VCC_PRI_15V', 330, 1015, 0);
wb.flagPt(pfPri15);
wb.orth('VCC_PRI_15V', 330, Y_PRI_15V, pfPri15.x, pfPri15.y, false);

// --- Sub-block 1A (x=115..310): ~150ms Relay Delay Driver (Q601=2N7002, R610=33k, C610=4.7uF, R611=10k, R614=47k, C611..C612, D604) ---
await addText(PAGE_META, 105, 1035, '初级继电器延时吸合(2N7002+33k/4.7uF) + 双管隔离 VDD_VIPER / VCC_PRI_15V');
const R610 = await placeVertical(PAGE_META, 'C706276', 115, 880, '1', { designator: 'R610' }); // 33k
const C610 = await placeVertical(PAGE_META, 'C86052', 115, 700, '1', { designator: 'C610' });  // 4.7uF/50V 1210
const R611 = await placeHoriz(PAGE_META, 'C84376', 160, 775, '1', { designator: 'R611' });     // 10k to Q601.G
const R614 = await placeVertical(PAGE_META, 'C17713', 200, 690, '1', { designator: 'R614' });  // 47k G-S
const C612 = await placeVertical(PAGE_META, 'C49678', 235, 690, '1', { designator: 'C612' });  // 100nF G-S
const Q601 = await placeComp(PAGE_META, 'C8545', 275, 775, { rot: 0, designator: 'Q601' });    // 2N7002: 1=G(255,775), 2=S(285,755), 3=D(285,795)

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

// 2x 160R 1206 (R612 || R613) dropping VCC_PRI_15V -> RELAY_COIL_POS + C611 + Freewheeling D604
const R612 = await placeVertical(PAGE_META, 'C429130', 180, 930, '1', { designator: 'R612' });
const R613 = await placeVertical(PAGE_META, 'C429130', 225, 930, '1', { designator: 'R613' });
const C611 = await placeVertical(PAGE_META, 'C49678', 325, 690, '1', { designator: 'C611' });
const D604 = await placeVertical(PAGE_META, 'C2099', 285, 845, '1', { designator: 'D604' }); // 1=K top (RELAY_COIL_POS), 2=A bot (RELAY_COIL_DRV)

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

// --- Sub-block 1B (x=365..465): VCC_PRI_15V Filter C601 (100uF/25V), C604 (100nF), Clamp ZD601 (18V), Rectifier D602 (ES1J) ---
const C601 = await placeVertical(PAGE_META, 'C44589', 370, 865, '1', { designator: 'C601' });
const C604 = await placeVertical(PAGE_META, 'C49678', 415, 865, '1', { designator: 'C604' });
const ZD601 = await placeVertical(PAGE_META, 'C19077414', 460, 865, '1', { designator: 'ZD601' }); // 1=K top, 2=A bot

wb.connectPins('VCC_PRI_15V', C601.byNum['1'], { x: 370, y: Y_PRI_15V }, false);
wb.connectPins('VCC_PRI_15V', C604.byNum['1'], { x: 415, y: Y_PRI_15V }, false);
wb.connectPins('VCC_PRI_15V', ZD601.byNum['1'], { x: 460, y: Y_PRI_15V }, false);

wb.seg('PGND', 370, 800, 460, 800);
wb.seg('PGND', 370, Y_PRI_GND, 370, 800);
wb.connectPins('PGND', C601.byNum['2'], { x: 370, y: 800 }, false);
wb.connectPins('PGND', C604.byNum['2'], { x: 415, y: 800 }, false);
wb.connectPins('PGND', ZD601.byNum['2'], { x: 460, y: 800 }, false);

// --- Sub-block 1C (x=385..765): Isolated VDD_VIPER (C613 22uF/50V + C614 100nF), U601 (VIPER22A), RCD Clamp, Dual Rectifier D602A/D602B + R615, T601 ---
const C613 = await placeVertical(PAGE_META, 'C432364', 395, 675, '1', { designator: 'C613' }); // 22uF/50V: 1=+, 2=-
const C614 = await placeVertical(PAGE_META, 'C49678', 425, 675, '1', { designator: 'C614' });  // 100nF/50V
const pfVddViper = await placeNetFlag(PAGE_META, 'Power', 'VDD_VIPER', 410, 770, 0);
wb.flagPt(pfVddViper);
wb.seg('VDD_VIPER', 395, 745, 425, 745);
wb.orth('VDD_VIPER', 410, 745, pfVddViper.x, pfVddViper.y, false);
wb.connectPins('VDD_VIPER', C613.byNum['1'], { x: 395, y: 745 }, false);
wb.connectPins('VDD_VIPER', C614.byNum['1'], { x: 425, y: 745 }, false);
wb.connectPins('PGND', C613.byNum['2'], { x: 395, y: Y_PRI_GND }, false);
wb.connectPins('PGND', C614.byNum['2'], { x: 425, y: Y_PRI_GND }, false);

const U601 = await placeComp(PAGE_META, 'PROJ:U601_VIPER22A_SO8', 535, 705, { rot: 0, designator: 'U601' });
wb.connectPins('PGND', U601.byNum['1'], { x: 575, y: Y_PRI_GND }, false);
wb.connectPins('PGND', U601.byNum['2'], { x: 565, y: Y_PRI_GND }, false);

// U601 Pin 3 (FB, 495, 700) -> AUX_FB_PRI: C605 (100nF) || R603 (10k) to PGND
const C605 = await placeVertical(PAGE_META, 'C49678', 455, 655, '1', { designator: 'C605' });
const R603 = await placeVertical(PAGE_META, 'C84376', 490, 655, '1', { designator: 'R603' });
wb.pin('AUX_FB_PRI', U601.byNum['3']);
wb.pin('AUX_FB_PRI', C605.byNum['1']);
wb.pin('AUX_FB_PRI', R603.byNum['1']);
wb.poly('AUX_FB_PRI', [[495, 700], [450, 700]]);
wb.seg('AUX_FB_PRI', 455, C605.byNum['1'].y, 455, 700);
wb.seg('AUX_FB_PRI', 490, R603.byNum['1'].y, 490, 700);
wb.label('AUX_FB_PRI', 470, 700, 0);
wb.connectPins('PGND', C605.byNum['2'], { x: 455, y: Y_PRI_GND }, false);
wb.connectPins('PGND', R603.byNum['2'], { x: 490, y: Y_PRI_GND }, false);

// T601 (Custom EE19 5+5P TIW, no LCSC empty-bobbin part in BOM) placed at (720, 820):
//   Left (678): 5(860)=NC, 3(830)=AUX_PRI_AC, 2(820)=AUX_DRAIN, 1(790)=V_PFC_400V
//   Right (760): 9(860)=NC, 10(850)=SGND, 8(840)=NC, 4(820)=PGND, 6(800)=AUX_SEC_AC, 7(790)=NC
const T601 = await placeComp(PAGE_META, 'PROJ:T601_EE19_TIW', 720, 820, {
  rot: 0,
  designator: 'T601',
});
await markNoConnect(PAGE_META, T601, ['5', '7', '8', '9']);

// Dual-Diode Isolation:
//   Branch B (VCC_PRI_15V): T601.3 (AUX_PRI_AC) -> D602B (2=A, 1=K -> AUX_PRI_RECT) -> R615 (10R 1206: 1->AUX_PRI_RECT, 2->VCC_PRI_15V)
//   Branch A (VDD_VIPER):   T601.3 (AUX_PRI_AC) -> D602A (2=A, 1=K -> VDD_VIPER) -> U601.4 (VDD) + C613/C614 + U603.4
const R615 = await placeHoriz(PAGE_META, 'C17903', 490, Y_PRI_15V, '2', { designator: 'R615' });       // 2 left (470, VCC_PRI_15V), 1 right (510, AUX_PRI_RECT)
const D602B = await placeHoriz(PAGE_META, 'C7428234', 555, Y_PRI_15V, '1', { designator: 'D602B' });   // 1=K left (530, AUX_PRI_RECT), 2=A right (570, AUX_PRI_AC)
const D602A = await placeHoriz(PAGE_META, 'C7428234', 555, 945, '1', { designator: 'D602A' });         // 1=K left (530, VDD_VIPER), 2=A right (570, AUX_PRI_AC)

wb.connectPins('VCC_PRI_15V', R615.byNum['2'], { x: 465, y: Y_PRI_15V }, true);
wb.connectPins('AUX_PRI_RECT', R615.byNum['1'], D602B.byNum['1'], true, true);

wb.pin('VDD_VIPER', D602A.byNum['1']);
wb.pin('VDD_VIPER', U601.byNum['4']);
wb.poly('VDD_VIPER', [[D602A.byNum['1'].x, 945], [515, 945], [515, 765], [525, 765], [525, 740]]);
wb.label('VDD_VIPER', 515, 860, 90);

wb.pin('AUX_PRI_AC', D602B.byNum['2']);
wb.pin('AUX_PRI_AC', D602A.byNum['2']);
wb.pin('AUX_PRI_AC', T601.byNum['3']);
wb.poly('AUX_PRI_AC', [[D602B.byNum['2'].x, Y_PRI_15V], [590, Y_PRI_15V], [590, 830], [678, 830]]);
wb.seg('AUX_PRI_AC', D602A.byNum['2'].x, 945, 590, 945);
wb.label('AUX_PRI_AC', 590, 910, 90);

// U601 Pins 5,6,7,8 -> AUX_DRAIN (y=820) -> T601.2 (678, 820) + D601 (US1M: 2=A bot, 1=K top -> AUX_RCD_CLAMP)
const D601 = await placeVertical(PAGE_META, 'C330229', 560, 865, '1', { designator: 'D601' }); // 1=K top (885), 2=A bot (845)
for (const p of ['5', '6', '7', '8']) {
  wb.pin('AUX_DRAIN', U601.byNum[p]);
  wb.seg('AUX_DRAIN', U601.byNum[p].x, 740, U601.byNum[p].x, 820);
}
wb.pin('AUX_DRAIN', T601.byNum['2']);
wb.pin('AUX_DRAIN', D601.byNum['2']);
wb.seg('AUX_DRAIN', 545, 820, 678, 820);
wb.seg('AUX_DRAIN', 560, 820, 560, D601.byNum['2'].y);
wb.label('AUX_DRAIN', 625, 820, 0);

// RCD Clamp: R601 (100k 1206? use C17407) || R602 (100k) || C603 (2.2nF/1kV 1206) between V_PFC_400V (y=1025) and AUX_RCD_CLAMP (y=915)
const Y_RCD_400 = 1025;
const pfAux400 = await placeNetFlag(PAGE_META, 'Power', 'V_PFC_400V', 665, 1050, 0);
wb.flagPt(pfAux400);
wb.seg('V_PFC_400V', 615, Y_RCD_400, 715, Y_RCD_400);
wb.orth('V_PFC_400V', 665, Y_RCD_400, pfAux400.x, pfAux400.y, false);

const R601 = await placeVertical(PAGE_META, 'C325905', 615, 965, '1', { designator: 'R601' }); // 150k 1206 1/4W
const R602 = await placeVertical(PAGE_META, 'C325905', 660, 965, '1', { designator: 'R602' }); // 150k 1206 1/4W
const C603 = await placeVertical(PAGE_META, 'C35220', 705, 965, '1', { designator: 'C603' });

wb.connectPins('V_PFC_400V', R601.byNum['1'], { x: 615, y: Y_RCD_400 }, false);
wb.connectPins('V_PFC_400V', R602.byNum['1'], { x: 660, y: Y_RCD_400 }, false);
wb.connectPins('V_PFC_400V', C603.byNum['1'], { x: 705, y: Y_RCD_400 }, false);

// Tie T601.1 (678, 790) horizontally left to on-grid x=665, down to y=750, left to x=635, and up to Power flag at (635, 770) rot=0!
const pfT601 = await placeNetFlag(PAGE_META, 'Power', 'V_PFC_400V', 635, 770, 0);
wb.flagPt(pfT601);
wb.pin('V_PFC_400V', T601.byNum['1']);
wb.poly('V_PFC_400V', [[678, 790], [665, 790], [665, 750], [635, 750], [pfT601.x, pfT601.y]]);

wb.pin('AUX_RCD_CLAMP', D601.byNum['1']);
wb.pin('AUX_RCD_CLAMP', R601.byNum['2']);
wb.pin('AUX_RCD_CLAMP', R602.byNum['2']);
wb.pin('AUX_RCD_CLAMP', C603.byNum['2']);
wb.poly('AUX_RCD_CLAMP', [[560, D601.byNum['1'].y], [560, 915], [705, 915], [705, C603.byNum['2'].y]]);
wb.seg('AUX_RCD_CLAMP', 615, 915, 615, R601.byNum['2'].y);
wb.seg('AUX_RCD_CLAMP', 660, 915, 660, R602.byNum['2'].y);
wb.label('AUX_RCD_CLAMP', 635, 915, 0);

// T601 Pin 4 (760, 820) = Primary Aux Winding PGND dot! Tie cleanly to PGND flag at (785, 750) without touching Pin 6 (760, 800)!
// Wait: Pin 6 is at (760, 800) going right! If Pin 4 (760, 820) goes right to 780 then down, it crosses y=800! Crossing is orthogonal OK, OR even cleaner: route Pin 6 (760, 800) down to 770 then right to 850, and route Pin 4 (760, 820) right to 790 -> PGND flag at (790, 810)! Zero crossing!
const pgT601p4 = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 790, 810, 0);
wb.flagPt(pgT601p4);
wb.pin('PGND', T601.byNum['4']);
wb.poly('PGND', [[760, 820], [790, 820], [pgT601p4.x, pgT601p4.y]]);

// =========================================================================
// BLOCK 2 (Upper-Right, x=830..1535, y=605..1030):
//   Secondary Isolated 12.2V (AUX_SEC_12V) Rectifier + TL431 (U602) + EL1018 (U603)
// =========================================================================
await addText(PAGE_META, 830, 1035, '次级隔离 AUX_SEC_12V (12.20VDC/0.45A) 肖特基整流与 TL431+EL1018 稳压环');
const Y_SEC_12V = 965;
const Y_SEC_GND = 605;

wb.seg('SGND', 880, Y_SEC_GND, 1340, Y_SEC_GND);
const sgAux12 = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 1050, 575, 0);
wb.flagPt(sgAux12);
wb.orth('SGND', 1050, Y_SEC_GND, sgAux12.x, sgAux12.y, false);

// T601 Pin 10 (760, 850) -> SGND flag at (815, 835)
const sgT601p10 = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 815, 835, 0);
wb.flagPt(sgT601p10);
wb.pin('SGND', T601.byNum['10']);
wb.poly('SGND', [[760, 850], [815, 850], [sgT601p10.x, sgT601p10.y]]);

// T601 Pin 6 (760, 800) -> AUX_SEC_AC -> D603 (SS36: 2=A left, 1=K right -> AUX_SEC_12V) at (865, 965)
const D603 = await placeHoriz(PAGE_META, 'C16015', 865, Y_SEC_12V, '2', { designator: 'D603' });
wb.pin('AUX_SEC_AC', T601.byNum['6']);
wb.pin('AUX_SEC_AC', D603.byNum['2']);
wb.poly('AUX_SEC_AC', [[760, 800], [760, 770], [830, 770], [830, Y_SEC_12V], [D603.byNum['2'].x, Y_SEC_12V]]);
wb.label('AUX_SEC_AC', 830, 880, 90);

wb.seg('AUX_SEC_12V', D603.byNum['1'].x, Y_SEC_12V, 1355, Y_SEC_12V);
const pfSec12 = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 1050, 1000, 0);
wb.flagPt(pfSec12);
wb.orth('AUX_SEC_12V', 1050, Y_SEC_12V, pfSec12.x, pfSec12.y, false);

// Filter caps C602 (470uF/25V), C606 (100nF), C607 (10uF), C609 (100nF) + Preload Bleeder R609 (4.7k)
for (const [des, code, xC] of [
  ['C602', 'C51904464', 905],
  ['C606', 'C49678', 955],
  ['C607', 'C15850', 1000],
  ['C609', 'C49678', 1045],
  ['R609', 'C17673', 1090],
]) {
  const ca = await placeVertical(PAGE_META, code, xC, 785, '1', { designator: des });
  wb.connectPins('AUX_SEC_12V', ca.byNum['1'], { x: xC, y: Y_SEC_12V }, false);
  wb.connectPins('SGND', ca.byNum['2'], { x: xC, y: Y_SEC_GND }, false);
}

// Feedback Divider R604 (39k -> 12.22V with 10k) + R605 (10k) + U602 (TL431) + R608/C608 + R606/R607 + Opto U603
const R604 = await placeVertical(PAGE_META, 'C325788', 1140, 865, '1', { designator: 'R604' });
const R605 = await placeVertical(PAGE_META, 'C84376', 1140, 685, '1', { designator: 'R605' });
const U602 = await placeComp(PAGE_META, 'C23892', 1235, 725, { rot: 0, designator: 'U602' }); // 3=ANODE(1200,715), 2=REF(1235,740), 1=CATHODE(1265,715)
const R608 = await placeHoriz(PAGE_META, 'C84376', 1220, 805, '1', { designator: 'R608' });
const C608 = await placeHoriz(PAGE_META, 'C49678', 1295, 805, '2', { designator: 'C608' });

wb.connectPins('AUX_SEC_12V', R604.byNum['1'], { x: 1140, y: Y_SEC_12V }, false);
wb.connectPins('SGND', R605.byNum['2'], { x: 1140, y: Y_SEC_GND }, false);
wb.pin('SGND', U602.byNum['3']);
wb.poly('SGND', [[1200, 715], [1200, Y_SEC_GND]]);

wb.pin('AUX_12V_FB_REF', R604.byNum['2']);
wb.pin('AUX_12V_FB_REF', R605.byNum['1']);
wb.pin('AUX_12V_FB_REF', U602.byNum['2']);
wb.pin('AUX_12V_FB_REF', R608.byNum['1']);
wb.seg('AUX_12V_FB_REF', 1140, R605.byNum['1'].y, 1140, R604.byNum['2'].y);
wb.poly('AUX_12V_FB_REF', [[1140, 765], [1235, 765], [1235, U602.byNum['2'].y]]);
wb.poly('AUX_12V_FB_REF', [[1180, 765], [1180, 805], [R608.byNum['1'].x, 805]]);
wb.label('AUX_12V_FB_REF', 1160, 765, 0);

wb.connectPins('AUX_12V_COMP_RC', R608.byNum['2'], C608.byNum['2'], true, true);

// Optocoupler #3 U603 (EL1018 — Aux 12V Regulation) at (1450, 865)
const U603 = await placeComp(PAGE_META, 'C79882', 1450, 865, { rot: 0, designator: 'U603' });
const R606 = await placeVertical(PAGE_META, 'C17513', 1355, 920, '1', { designator: 'R606' });
const R607 = await placeVertical(PAGE_META, 'C17513', 1385, 835, '1', { designator: 'R607' });

wb.connectPins('AUX_SEC_12V', R606.byNum['1'], { x: 1355, y: Y_SEC_12V }, false);
wb.pin('AUX_12V_OPTO_A', R606.byNum['2']);
wb.pin('AUX_12V_OPTO_A', R607.byNum['1']);
wb.pin('AUX_12V_OPTO_A', U603.byNum['1']);
wb.poly('AUX_12V_OPTO_A', [[1355, R606.byNum['2'].y], [1355, 875], [1405, 875]]);
wb.seg('AUX_12V_OPTO_A', 1385, R607.byNum['1'].y, 1385, 875);
wb.label('AUX_12V_OPTO_A', 1370, 875, 0);

wb.pin('AUX_12V_OPTO_K', U602.byNum['1']);
wb.pin('AUX_12V_OPTO_K', C608.byNum['1']);
wb.pin('AUX_12V_OPTO_K', R607.byNum['2']);
wb.pin('AUX_12V_OPTO_K', U603.byNum['2']);
wb.poly('AUX_12V_OPTO_K', [[U602.byNum['1'].x, 715], [1335, 715], [1335, 805], [C608.byNum['1'].x, 805]]);
wb.poly('AUX_12V_OPTO_K', [[1335, 790], [1385, 790], [1385, R607.byNum['2'].y]]);
wb.poly('AUX_12V_OPTO_K', [[1385, 790], [1405, 790], [1405, 855]]);
wb.label('AUX_12V_OPTO_K', 1300, 715, 0);

// U603 Primary Side (Isolation Crossing #3!): 4=COL -> VDD_VIPER (isolated rail!), 3=EM -> AUX_FB_PRI (current sourcing into VIPER22A FB)
await wb.tiePinToFlag(PAGE_META, U603.byNum['4'], 'Power', 'VDD_VIPER', 30, 15, 0, true);
await wb.tieOutwardLabel(PAGE_META, U603.byNum['3'], 'AUX_FB_PRI', 55, 'right');

// =========================================================================
// BLOCK 3 (Lower-Left & Center, x=110..1150, y=145..525):
//   High-Side NTC Fan Linear Regulator with Open-Wire 100% Full-Speed Failsafe
// =========================================================================
await addText(PAGE_META, 105, 550, '高边 NTC 温控 12V 风扇闭环线性调压 (25℃静音5.46V -> 72℃满速12.05V；NTC断线归0V强制100%满速)');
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

// 1) High-Side NTC Sensing: RT701 (10k B=3950) from AUX_SEC_12V -> FAN_NTC_NODE -> R701 (1.80k) || R702 (470k) || C701 (100nF) to SGND
const RT701 = await placeVertical(PAGE_META, 'C479760', 120, 420, '1', { designator: 'RT701' });
const R701 = await placeVertical(PAGE_META, 'C137579', 120, 235, '1', { designator: 'R701' }); // 1.80k
const R702 = await placeVertical(PAGE_META, 'C844627', 165, 235, '1', { designator: 'R702' }); // 470k
const C701 = await placeVertical(PAGE_META, 'C49678', 210, 235, '1', { designator: 'C701' });  // 100nF

wb.connectPins('AUX_SEC_12V', RT701.byNum['1'], { x: 120, y: Y_FAN_12V }, false);
wb.connectPins('SGND', R701.byNum['2'], { x: 120, y: Y_FAN_GND }, false);
wb.connectPins('SGND', R702.byNum['2'], { x: 165, y: Y_FAN_GND }, false);
wb.connectPins('SGND', C701.byNum['2'], { x: 210, y: Y_FAN_GND }, false);

// 2) Open-Wire Threshold Divider (0.15V): R703 (100k) + R704 (1.24k) + C702 (100nF) at x=265..310
const R703 = await placeVertical(PAGE_META, 'C17407', 265, 420, '1', { designator: 'R703' });
const R704 = await placeVertical(PAGE_META, 'C17378', 265, 235, '1', { designator: 'R704' }); // 1.24k
const C702 = await placeVertical(PAGE_META, 'C49678', 310, 235, '1', { designator: 'C702' });
wb.connectPins('AUX_SEC_12V', R703.byNum['1'], { x: 265, y: Y_FAN_12V }, false);
wb.connectPins('SGND', R704.byNum['2'], { x: 265, y: Y_FAN_GND }, false);
wb.connectPins('SGND', C702.byNum['2'], { x: 310, y: Y_FAN_GND }, false);

// 3) U701 (LM358DR -> C329455 overridden to C5423) placed with mirror:true so Ch2 (5,6,7,8) is on LEFT and Ch1 (1,2,3,4) is on RIGHT?
// Wait: let's keep rot=0 (no mirror!) so we know exact pin coords 100% without guessing!
// At (660, 355) rot=0:
//   Left (615):  1=1OUT(370), 2=1IN-(360), 3=1IN+(350), 4=GND(340)
//   Right (705): 8=VCC(370),  7=2OUT(360), 6=2IN-(350), 5=2IN+(340)
// WAIT: If we place U701 at (415, 355) with rot=180:
//   Left becomes pins 8,7,6,5? With rot=180 around (415,355):
//   (dx, dy) -> (-dx, -dy)! So:
//   5=2IN+ (+45,-15) -> (-45,+15) = (370, 370) LEFT!
//   6=2IN- (+45, -5) -> (-45, +5) = (370, 360) LEFT!
//   7=2OUT (+45, +5) -> (-45, -5) = (370, 350) LEFT!
//   8=VCC  (+45,+15) -> (-45,-15) = (370, 340) LEFT!
//   1=1OUT (-45,+15) -> (+45,-15) = (460, 340) RIGHT!
//   2=1IN- (-45, +5) -> (+45, -5) = (460, 350) RIGHT!
//   3=1IN+ (-45, -5) -> (+45, +5) = (460, 360) RIGHT!
//   4=GND  (-45,-15) -> (+45,+15) = (460, 370) RIGHT!
// Even better: use U701.byNum['...'].x / .y directly! Let's place U701 at (425, 355) with rot=180 and connect using U701.byNum!
const U701 = await placeComp(PAGE_META, 'PROJ:LM358DR_SINGLE', 425, 355, {
  rot: 180,
  designator: 'U701',
});

// Connect FAN_OPEN_TH (R703.2, R704.1, C702.1) -> U701.5 (380, 370)
wb.pin('FAN_OPEN_TH', R703.byNum['2']);
wb.pin('FAN_OPEN_TH', R704.byNum['1']);
wb.pin('FAN_OPEN_TH', C702.byNum['1']);
wb.pin('FAN_OPEN_TH', U701.byNum['5']);
wb.seg('FAN_OPEN_TH', 265, R704.byNum['1'].y, 265, R703.byNum['2'].y);
wb.poly('FAN_OPEN_TH', [[265, 315], [310, 315], [310, C702.byNum['1'].y]]);
wb.poly('FAN_OPEN_TH', [[310, 315], [340, 315], [340, U701.byNum['5'].y], [U701.byNum['5'].x, U701.byNum['5'].y]]);
wb.label('FAN_OPEN_TH', 290, 315, 0);

// Connect FAN_NTC_NODE (RT701.2, R701.1, R702.1, C701.1) -> U701.6 (380, 360) AND up at x=210 to y=455 -> D702 (B5819W) at (545, 455)!
const D702 = await placeHoriz(PAGE_META, 'C64885', 545, 455, '2', { designator: 'D702' }); // 2=A left, 1=K right -> FAN_CMD_MAX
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

// U701 Pin 7 (2OUT, 380, 350) -> down to y=295 -> right to D703 (B5819W) at (545, 295)!
const D703 = await placeHoriz(PAGE_META, 'C64885', 545, 295, '2', { designator: 'D703' });
wb.pin('FAN_OPEN_CMP', U701.byNum['7']);
wb.pin('FAN_OPEN_CMP', D703.byNum['2']);
wb.poly('FAN_OPEN_CMP', [[U701.byNum['7'].x, U701.byNum['7'].y], [355, U701.byNum['7'].y], [355, 295], [D703.byNum['2'].x, 295]]);
wb.label('FAN_OPEN_CMP', 440, 295, 0);

// U701 Pin 8 (VCC, 380, 340) -> x=370 down to y=250: C704 (100nF to SGND) + AUX_SEC_12V flag at (370, 270)? Wait: y=295 has FAN_OPEN_CMP crossing x=370 orthogonally! Put Power flag at (395, 265) and C704 at (370, 205)!
const C704 = await placeVertical(PAGE_META, 'C49678', 370, 205, '1', { designator: 'C704' });
const pfU701Vcc = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 405, 265, 0);
wb.flagPt(pfU701Vcc);
wb.pin('AUX_SEC_12V', U701.byNum['8']);
wb.pin('AUX_SEC_12V', C704.byNum['1']);
wb.poly('AUX_SEC_12V', [[U701.byNum['8'].x, U701.byNum['8'].y], [370, U701.byNum['8'].y], [370, C704.byNum['1'].y]]);
wb.poly('AUX_SEC_12V', [[370, 245], [405, 245], [pfU701Vcc.x, pfU701Vcc.y]]);
wb.connectPins('SGND', C704.byNum['2'], { x: 370, y: Y_FAN_GND }, false);

// U701 Pin 4 (GND, 470, 370) -> x=480 down to Y_FAN_GND? Wait: 1IN+, 1IN-, 1OUT are at y=360,350,340 on x=470! Instead of crossing them, tie Pin 4 UP to local SGND flag at (485, 395) rot=180 or down at x=475? Let's tie to Ground flag at (490, 390) rot=0 -> pin at (490, 390), wire (470,370)->(490,370)->(490,390)! Zero crossing!
const sgU701g = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 490, 385, 0);
wb.flagPt(sgU701g);
wb.pin('SGND', U701.byNum['4']);
wb.poly('SGND', [[U701.byNum['4'].x, U701.byNum['4'].y], [490, U701.byNum['4'].y], [sgU701g.x, sgU701g.y]]);

// 4) Cold Quiet-Floor Divider (2.86V): R705 (33k) + R706 (10k) at x=615 -> D701 (B5819W) at (665, 420)
// Wait: let's put Floor Divider at x=505? No, D702 is at (545, 455)! Put Floor Divider at x=695? Let's check:
// Put Floor Divider at x=545? No! Put Floor Divider at x=450 (above y=405, completely clear!):
//   R705 (33k) at (450, 465) from AUX_SEC_12V (y=500) -> FAN_FLOOR_REF (y=420) -> R706 (10k) at (450, 395)? Too close to sgU701g (490,385)!
//   Let's put Floor Divider cleanly at x=665: R705 (33k) at (665, 455) from AUX_SEC_12V (y=500), R706 (10k) at (665, 225) to SGND (y=150)? Even simpler: put R705 (455) & R706 (380, tied to local SGND flag at 665, 340), and D701 horizontally at (620, 420) pointing LEFT (`leftPin='1' K` -> `x=585` `FAN_CMD_MAX`)!
//   Look how compact & symmetrical that is: D702 (545,455) & D703 (545,295) point RIGHT into `x=585`, and D701 (625,420) points LEFT into `x=585`! All three Schottky cathodes meet on one vertical bus `x=585` (`FAN_CMD_MAX`)!
const R705 = await placeVertical(PAGE_META, 'C706276', 675, 460, '1', { designator: 'R705' }); // 33k
const R706 = await placeVertical(PAGE_META, 'C84376', 675, 380, '1', { designator: 'R706' });  // 10k
const D701 = await placeHoriz(PAGE_META, 'C64885', 625, 420, '1', { designator: 'D701' });    // 1=K left (585), 2=A right (675)
wb.connectPins('AUX_SEC_12V', R705.byNum['1'], { x: 675, y: Y_FAN_12V }, false);
await wb.tiePinToFlag(PAGE_META, R706.byNum['2'], 'Ground', 'SGND', 0, -20, 0, false);
wb.pin('FAN_FLOOR_REF', R705.byNum['2']);
wb.pin('FAN_FLOOR_REF', R706.byNum['1']);
wb.pin('FAN_FLOOR_REF', D701.byNum['2']);
wb.seg('FAN_FLOOR_REF', 675, R706.byNum['1'].y, 675, R705.byNum['2'].y);
wb.seg('FAN_FLOOR_REF', D701.byNum['2'].x, 420, 675, 420);
wb.label('FAN_FLOOR_REF', 660, 420, 0);

// FAN_CMD_MAX vertical spine at x=585: connects D702.1 (565,455), D701.1 (605,420), D703.1 (565,295), U701.3 (1IN+, 470,360), R707 (20k) & C703 (100nF)
const R707 = await placeVertical(PAGE_META, 'C114566', 585, 225, '1', { designator: 'R707' });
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

// 5) Closed-Loop 2x Linear Regulator Stage: U701.1 (470, 340) -> R708 (2.2k) -> Q702 (MMBT3904) -> R711 (330R) -> Q701 (BCP53-16)
const R708 = await placeHoriz(PAGE_META, 'C17520', 745, 265, '1', { designator: 'R708' });
const Q702 = await placeComp(PAGE_META, 'C5143135', 815, 265, { rot: 0, designator: 'Q702' }); // B=805,265; C=825,285; E=825,245
const R711 = await placeVertical(PAGE_META, 'C17630', 825, 350, '1', { designator: 'R711' });
const R712 = await placeVertical(PAGE_META, 'C84376', 865, 455, '1', { designator: 'R712' }); // B-E pull-up on Q701
// Q701 (BCP53-16 C5378684: rot=180 puts E on TOP! Let's check rot=0 pins: 1=B(-10,0), 3=E(+10,-20), 2=C(+10,+20), 4=C(+20,+20).
// So at (935, 420) with mirror=false, rot=180: B=(945,420), E=(925,440 TOP!), C2=(925,400 BOT!), C4=(915,400 BOT!)
// Wait: with rot=180, B is on RIGHT (945,420)! If we also pass mirror=true with rot=180 (or rot=0 + mirror? Let's just use Q701.byNum['1'],['2'],['3'],['4'] directly after placing at (945, 420) rot=180: B=(955,420) goes right to 970 then down/up? Even simpler: at (945, 420) rot=0: E is at (955, 400) -> tie to AUX_SEC_12V flag or route! Wait: placeComp with rot=180 gives E on top (935,440 -> straight up to Y_FAN_12V=500!), C2=(935,400) & C4=(925,400) on bottom, and B=(955,420) on right!)
const Q701 = await placeComp(PAGE_META, 'C5378684', 945, 420, { rot: 180, designator: 'Q701' });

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

// Output FAN_OUT_PWM_LIN (y=365): Q701.2 & Q701.4 -> 2x Feedback Divider R709 (10k) + R710 (10k) at x=1015, Filter C705 (10uF) at x=1070, Header J701 at (1145, 360)
const R709 = await placeVertical(PAGE_META, 'C84376', 1015, 315, '1', { designator: 'R709' });
const R710 = await placeVertical(PAGE_META, 'C84376', 1015, 215, '1', { designator: 'R710' });
const C705 = await placeVertical(PAGE_META, 'C15850', 1075, 265, '1', { designator: 'C705' });
const J701 = await placeComp(PAGE_META, 'PROJ:J701_HDR_2P', 1150, 360, { rot: 0, designator: 'J701' }); // 1=(1130,365), 2=(1130,355)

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

// FAN_FB_HALF from R709.2/R710.1 (1015, 265) back to U701.2 (1IN-, 470, 350) cleanly via y=180 (above Y_FAN_GND=150, below all bottom resistor pins y>=195? Wait: R707.2/C703.2/C704.2 are at y=185..205! Let's just connect via clean NetLabel 'FAN_FB_HALF' at (1015, 265) and U701.2 (470, 350)!)
wb.pin('FAN_FB_HALF', R709.byNum['2']);
wb.pin('FAN_FB_HALF', R710.byNum['1']);
wb.seg('FAN_FB_HALF', 1015, R710.byNum['1'].y, 1015, R709.byNum['2'].y);
wb.seg('FAN_FB_HALF', 975, 265, 1015, 265);
wb.label('FAN_FB_HALF', 990, 265, 0);

wb.pin('FAN_FB_HALF', U701.byNum['2']);
wb.poly('FAN_FB_HALF', [[U701.byNum['2'].x, 350], [505, 350], [505, 320], [565, 320]]);
wb.label('FAN_FB_HALF', 540, 320, 0);

// =========================================================================
// BLOCK 4 (Lower-Right above title block, x=1225..1545, y=260..525):
//   PWR_OK (Green LED701) + FAULT (Red LED702) + 4P Panel Header J702
// =========================================================================
await addText(PAGE_META, 1220, 550, '双色状态指示灯与外壳面板排针 J702');
const J702 = await placeComp(PAGE_META, 'PROJ:J702_HDR_4P', 1505, 390, { rot: 0, designator: 'J702' });
// J702 pins at x=1485: 1=(1485,405), 2=(1485,395), 3=(1485,385), 4=(1485,375)

// Green PWR_OK LED701 (KT-0805G C2297: 1=A, 2=K) + R713 (4.7k from VOUT_31V5)
const R713 = await placeHoriz(PAGE_META, 'C17673', 1295, 455, '1', { designator: 'R713' });
const LED701 = await placeVertical(PAGE_META, 'C2297', 1365, 395, '1', { designator: 'LED701' }); // 1=A top, 2=K bot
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

// Red FAULT LED702 (EC04-0805QRC C2889166: 2=+, 1=-) + R714 (2.2k from AUX_SEC_12V)
const R714 = await placeHoriz(PAGE_META, 'C17520', 1295, 295, '1', { designator: 'R714' });
const LED702 = await placeHoriz(PAGE_META, 'C2889166', 1390, 295, '2', { designator: 'LED702' }); // 2=+ left, 1=- right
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
