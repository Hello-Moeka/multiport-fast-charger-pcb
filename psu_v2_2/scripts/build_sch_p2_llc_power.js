// Sheet 2/4: P2_LLC_Power (Designators 300-399 + HS2, v2.2)
const PAGE_META = {
  projectId: 'b4fd05d91357eb5d720a07645646c126dde457b52ebf38185fad4d8f0be9addd',
  schematicName: 'Schematic2',
  pageName: 'P2_LLC_Power',
  pageUuid: '9423a8f11b5c4342',
};

const CODES_P2 = [
  'C2969779', 'C502881', 'C390163', 'PROJ:L301_PQ2620_22UH_3P', 'PROJ:T301_PQ3535', 'C2974840',
  'C330229', 'C81598', 'C13424', 'C4697',
  'C17927', 'C17418', 'C17448', 'C17530', 'C17604', 'C17394', 'C17526', 'C149504', 'C17414',
  'C17561', 'C17774', 'C17408', 'C42441812', 'C49678', 'C15850', 'C28323',
  'C107116', 'C94121', 'C107191', 'C107146', 'C35220',
];

await loadDevices(CODES_P2);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 90, 1120, 'SHEET 2/4: P2_LLC_Power (v2.2) | 99kHz 半桥 LLC 谐振变换器与 PQ3535 主变隔离级 (850W)');
await addText(PAGE_META, 90, 1090, 'v2.2升级：R316=6.8Ω(C17774)提升180VAC低压ISEN裕量至39%；R318=1.6k(C17394)匹配15.84V 95℃ OTP；T301=PQ3535方案A(三层绝缘线+NC脚Ø1.4mm)；L301=TAOBAO_XGY_PQ2620_22UH。');

// =========================================================================
// 1. U301 (L6599ADTR SO-16N) at (470, 720)
// =========================================================================
const U301 = await placeComp(PAGE_META, 'C2969779', 470, 720, { rot: 0, designator: 'U301' });
await markNoConnect(PAGE_META, U301, ['13']); // Pin 13 strictly NC

// Upper-left PGND rail for CSS, DELAY, CF, RFMIN
const Y_LGND = 510;
wb.seg('PGND', 115, Y_LGND, 325, Y_LGND);
const pgLeft = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 220, 480, 0);
wb.flagPt(pgLeft);
wb.orth('PGND', 220, Y_LGND, pgLeft.x, pgLeft.y, false);

// Pin 1: CSS (390, 760) -> C307 (1uF) to PGND + R307 (2.4k) to LLC_RFMIN
const C307 = await placeVertical(PAGE_META, 'C28323', 120, 620, '1', { designator: 'C307' });
const R307 = await placeVertical(PAGE_META, 'C17526', 175, 790, '1', { designator: 'R307' });
wb.pin('LLC_CSS', U301.byNum['1']);
wb.pin('LLC_CSS', C307.byNum['1']);
wb.pin('LLC_CSS', R307.byNum['1']);
wb.poly('LLC_CSS', [[390, 760], [370, 760], [370, 855], [120, 855], [120, C307.byNum['1'].y]]);
wb.seg('LLC_CSS', 175, 855, 175, R307.byNum['1'].y);
wb.label('LLC_CSS', 250, 855, 0);
wb.connectPins('PGND', C307.byNum['2'], { x: 120, y: Y_LGND }, false);

// Pin 2: DELAY (390, 750) -> C308 (100nF) || R308 (100k) to PGND
const C308 = await placeVertical(PAGE_META, 'C49678', 220, 620, '1', { designator: 'C308' });
const R308 = await placeVertical(PAGE_META, 'C149504', 265, 620, '1', { designator: 'R308' });
wb.pin('LLC_DELAY', U301.byNum['2']);
wb.pin('LLC_DELAY', C308.byNum['1']);
wb.pin('LLC_DELAY', R308.byNum['1']);
wb.poly('LLC_DELAY', [[390, 750], [355, 750], [355, 820], [220, 820], [220, C308.byNum['1'].y]]);
wb.seg('LLC_DELAY', 265, 820, 265, R308.byNum['1'].y);
wb.label('LLC_DELAY', 305, 820, 0);
wb.connectPins('PGND', C308.byNum['2'], { x: 220, y: Y_LGND }, false);
wb.connectPins('PGND', R308.byNum['2'], { x: 265, y: Y_LGND }, false);

// Pin 3: CF (390, 740) -> C309 (330pF) to PGND
const C309 = await placeVertical(PAGE_META, 'C107116', 315, 620, '1', { designator: 'C309' });
wb.pin('LLC_CF', U301.byNum['3']);
wb.pin('LLC_CF', C309.byNum['1']);
wb.poly('LLC_CF', [[390, 740], [315, 740], [315, C309.byNum['1'].y]]);
wb.label('LLC_CF', 345, 740, 0);
wb.connectPins('PGND', C309.byNum['2'], { x: 315, y: Y_LGND }, false);

// Pin 4: RFMIN (390, 730) -> R307.2 + R305 (13.7k to PGND, f_min=73.73kHz) + R306A (2.7k -> LLC_STBY)
const R305 = await placeVertical(PAGE_META, 'C17448', 175, 620, '1', { designator: 'R305' });
wb.pin('LLC_RFMIN', U301.byNum['4']);
wb.pin('LLC_RFMIN', R307.byNum['2']);
wb.pin('LLC_RFMIN', R305.byNum['1']);
wb.seg('LLC_RFMIN', 175, 730, 390, 730);
wb.seg('LLC_RFMIN', 175, R305.byNum['1'].y, 175, R307.byNum['2'].y);
wb.label('LLC_RFMIN', 200, 730, 0);
wb.connectPins('PGND', R305.byNum['2'], { x: 175, y: Y_LGND }, false);

// Lower-left PGND rail for LINE, STBY, ISEN, DIS
const Y_BGND = 150;
wb.seg('PGND', 135, Y_BGND, 805, Y_BGND);
const pgBot = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 355, 120, 0);
wb.flagPt(pgBot);
wb.orth('PGND', 355, Y_BGND, pgBot.x, pgBot.y, false);

// Pin 7: LINE (390, 700) -> route at x=340 down to y=275: R304 (11.5k) || C313 (100nF) + 3x1M 1206 (R301..R303) to V_PFC_400V
const R304 = await placeVertical(PAGE_META, 'C17418', 235, 215, '1', { designator: 'R304' });
const C313 = await placeVertical(PAGE_META, 'C49678', 290, 215, '1', { designator: 'C313' });
const R303 = await placeVertical(PAGE_META, 'C17927', 150, 305, '1', { designator: 'R303' });
const R302 = await placeVertical(PAGE_META, 'C17927', 150, 370, '1', { designator: 'R302' });
const R301 = await placeVertical(PAGE_META, 'C17927', 150, 435, '1', { designator: 'R301' });

wb.pin('LLC_LINE', U301.byNum['7']);
wb.pin('LLC_LINE', R304.byNum['1']);
wb.pin('LLC_LINE', C313.byNum['1']);
wb.pin('LLC_LINE', R303.byNum['2']);
wb.poly('LLC_LINE', [[390, 700], [340, 700], [340, 270], [150, 270], [150, R303.byNum['2'].y]]);
wb.seg('LLC_LINE', 235, R304.byNum['1'].y, 235, 270);
wb.seg('LLC_LINE', 290, C313.byNum['1'].y, 290, 270);
wb.label('LLC_LINE', 340, 420, 90);
wb.connectPins('PGND', R304.byNum['2'], { x: 235, y: Y_BGND }, false);
wb.connectPins('PGND', C313.byNum['2'], { x: 290, y: Y_BGND }, false);
wb.connectPins('LLC_LN_M2', R302.byNum['2'], R303.byNum['1'], false, true);
wb.connectPins('LLC_LN_M1', R301.byNum['2'], R302.byNum['1'], false, true);
await wb.tiePinToFlag(PAGE_META, R301.byNum['1'], 'Power', 'V_PFC_400V', 0, 20, 0, false);

// Pin 5: STBY (390, 720) -> ST AN3172 Burst Mode divider: LLC_RFMIN -> R306A (2.7k) -> LLC_STBY (|| C310=1nF to PGND) -> R306B (2.0k) -> LLC_FB_OPTO (R317/R309 deleted)
const R306A = await placeVertical(PAGE_META, 'C17530', 395, 385, '1', { designator: 'R306A' });
const R306B = await placeVertical(PAGE_META, 'C17604', 355, 265, '1', { designator: 'R306B' });
const C310 = await placeVertical(PAGE_META, 'C94121', 395, 240, '1', { designator: 'C310' });
await wb.tieOutwardLabel(PAGE_META, R306A.byNum['1'], 'LLC_RFMIN', 35, 'top');
await wb.tieOutwardLabel(PAGE_META, R306B.byNum['2'], 'LLC_FB_OPTO', 35, 'bottom');
wb.pin('LLC_STBY', U301.byNum['5']);
wb.pin('LLC_STBY', R306A.byNum['2']);
wb.pin('LLC_STBY', R306B.byNum['1']);
wb.pin('LLC_STBY', C310.byNum['1']);
wb.poly('LLC_STBY', [[390, 720], [355, 720], [355, R306B.byNum['1'].y]]);
wb.poly('LLC_STBY', [[355, 325], [395, 325], [395, C310.byNum['1'].y]]);
wb.seg('LLC_STBY', 395, 325, 395, R306A.byNum['2'].y);
wb.label('LLC_STBY', 355, 420, 90);
wb.connectPins('PGND', C310.byNum['2'], { x: 395, y: Y_BGND }, false);

// Pin 6: ISEN (390, 710) -> ZD301 (5.1V BZT52C5V1: 2=K->LLC_ISEN, 1=A->PGND) || C312 (1nF) <- R319 (100R) <- LLC_ISEN_SENSE (R316=8.2R || D305.K) <- D305/D304/C311
const ZD301 = await placeVertical(PAGE_META, 'C42441812', 435, 240, '2', { designator: 'ZD301' }); // 2=K top (LLC_ISEN), 1=A bot (PGND)
const C312 = await placeVertical(PAGE_META, 'C94121', 470, 240, '1', { designator: 'C312' });     // 1nF
const R319 = await placeHoriz(PAGE_META, 'C17408', 505, 310, '2', { designator: 'R319' });        // 100R: 2 left (LLC_ISEN), 1 right (LLC_ISEN_SENSE)
const R316 = await placeVertical(PAGE_META, 'C17774', 535, 240, '1', { designator: 'R316' });     // 6.8R (v2.2 low-line ISEN margin)
const D305 = await placeHoriz(PAGE_META, 'C81598', 570, 310, '1', { designator: 'D305' });         // 1=K left (LLC_ISEN_SENSE), 2=A right (LLC_ISEN_RAW)
const D304 = await placeVertical(PAGE_META, 'C81598', 600, 240, '1', { designator: 'D304' });      // 1=K top (LLC_ISEN_RAW), 2=A bot (PGND)
const C311 = await placeHoriz(PAGE_META, 'C107191', 635, 310, '1', { designator: 'C311' });       // 1nF/1kV

wb.pin('LLC_ISEN', U301.byNum['6']);
wb.pin('LLC_ISEN', ZD301.byNum['2']);
wb.pin('LLC_ISEN', C312.byNum['1']);
wb.pin('LLC_ISEN', R319.byNum['2']);
wb.poly('LLC_ISEN', [[390, 710], [370, 710], [370, 650], [435, 650], [435, ZD301.byNum['2'].y]]);
wb.seg('LLC_ISEN', 435, 310, R319.byNum['2'].x, 310);
wb.seg('LLC_ISEN', 470, C312.byNum['1'].y, 470, 310);
wb.label('LLC_ISEN', 435, 480, 90);
wb.connectPins('PGND', ZD301.byNum['1'], { x: 435, y: Y_BGND }, false);
wb.connectPins('PGND', C312.byNum['2'], { x: 470, y: Y_BGND }, false);

wb.pin('LLC_ISEN_SENSE', R319.byNum['1']);
wb.pin('LLC_ISEN_SENSE', R316.byNum['1']);
wb.pin('LLC_ISEN_SENSE', D305.byNum['1']);
wb.seg('LLC_ISEN_SENSE', R319.byNum['1'].x, 310, D305.byNum['1'].x, 310);
wb.seg('LLC_ISEN_SENSE', 535, R316.byNum['1'].y, 535, 310);
wb.label('LLC_ISEN_SENSE', 535, 310, 0);
wb.connectPins('PGND', R316.byNum['2'], { x: 535, y: Y_BGND }, false);

wb.pin('LLC_ISEN_RAW', D305.byNum['2']);
wb.pin('LLC_ISEN_RAW', D304.byNum['1']);
wb.pin('LLC_ISEN_RAW', C311.byNum['1']);
wb.seg('LLC_ISEN_RAW', D305.byNum['2'].x, 310, C311.byNum['1'].x, 310);
wb.seg('LLC_ISEN_RAW', 600, D304.byNum['1'].y, 600, 310);
wb.label('LLC_ISEN_RAW', 605, 310, 0);
wb.connectPins('PGND', D304.byNum['2'], { x: 600, y: Y_BGND }, false);
await wb.tieOutwardLabel(PAGE_META, C311.byNum['2'], 'LLC_CR_RET', 25, 'right');

// Pin 8: DIS (390, 690) -> LLC_DIS_LAT (R315=10k + C314=2.2nF + P3 U504 OVP + P1 HS1 OTP) + Diode-OR Primary OTP (RT301 100k + R318 1.6k -> D306)
await addText(PAGE_META, 595, 555, 'Pin8 DIS 锁死(R315=10k + D306隔离95℃ OTP[RT301=100k/R318=1.6k] + U504 OVP)');
const RT301 = await placeVertical(PAGE_META, 'C13424', 705, 405, '1', { designator: 'RT301' });  // 100k B=3950K
const R318 = await placeVertical(PAGE_META, 'C17394', 705, 240, '1', { designator: 'R318' });   // 1.6k (v2.2 calibrated for 15.84V)
const D306 = await placeHoriz(PAGE_META, 'C81598', 740, 340, '2', { designator: 'D306' });       // 2=A left (PRI_OTP_DIV), 1=K right (LLC_DIS_LAT)
const R315 = await placeVertical(PAGE_META, 'C17414', 770, 240, '1', { designator: 'R315' });   // 10k
const C314 = await placeVertical(PAGE_META, 'C107146', 805, 240, '1', { designator: 'C314' });  // 2.2nF

await wb.tiePinToFlag(PAGE_META, RT301.byNum['1'], 'Power', 'VCC_PRI_15V', 0, 20, 0, false);
wb.connectPins('PGND', R318.byNum['2'], { x: 705, y: Y_BGND }, false);
wb.pin('PRI_OTP_DIV', RT301.byNum['2']);
wb.pin('PRI_OTP_DIV', R318.byNum['1']);
wb.pin('PRI_OTP_DIV', D306.byNum['2']);
wb.seg('PRI_OTP_DIV', 705, R318.byNum['1'].y, 705, RT301.byNum['2'].y);
wb.seg('PRI_OTP_DIV', 705, 340, D306.byNum['2'].x, 340);
wb.label('PRI_OTP_DIV', 705, 300, 90);

wb.pin('LLC_DIS_LAT', U301.byNum['8']);
wb.pin('LLC_DIS_LAT', D306.byNum['1']);
wb.pin('LLC_DIS_LAT', R315.byNum['1']);
wb.pin('LLC_DIS_LAT', C314.byNum['1']);
wb.poly('LLC_DIS_LAT', [[390, 690], [380, 690], [380, 635], [505, 635], [505, 475], [770, 475], [770, R315.byNum['1'].y]]);
wb.seg('LLC_DIS_LAT', D306.byNum['1'].x, 340, 815, 340);
wb.seg('LLC_DIS_LAT', 805, C314.byNum['1'].y, 805, 340);
wb.label('LLC_DIS_LAT', 790, 340, 0);
wb.connectPins('PGND', R315.byNum['2'], { x: 770, y: Y_BGND }, false);
wb.connectPins('PGND', C314.byNum['2'], { x: 805, y: Y_BGND }, false);

// =========================================================================
// 2. U301 Right-Side (9..16), Bootstrap, and Half-Bridge Q301 / Q302
// =========================================================================
// Pin 9: PFC_STOP (550, 690) -> down at x=560 to y=505 -> R314 (100k) -> VCC_PRI_15V
const R314 = await placeHoriz(PAGE_META, 'C149504', 605, 505, '1', { designator: 'R314' });
wb.pin('LLC_PFC_STOP', U301.byNum['9']);
wb.pin('LLC_PFC_STOP', R314.byNum['1']);
wb.poly('LLC_PFC_STOP', [[550, 690], [560, 690], [560, 505], [R314.byNum['1'].x, 505]]);
wb.label('LLC_PFC_STOP', 560, 590, 90);
await wb.tiePinToFlag(PAGE_META, R314.byNum['2'], 'Power', 'VCC_PRI_15V', 25, 15, 0, true);

// Pin 10: GND (550, 700) -> down at x=575 to PGND flag at (575, 565)
const pgU301 = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 575, 565, 0);
wb.flagPt(pgU301);
wb.pin('PGND', U301.byNum['10']);
wb.poly('PGND', [[550, 700], [575, 700], [pgU301.x, pgU301.y]]);

// Pin 12: VCC (550, 720) -> down at x=695? Wait: x=610 is used by LVG at y<=710!
// Let's check: Pin 11 LVG is at y=710 ( goes right to 610 then down to 615).
// So Pin 12 VCC at y=720 goes right to x=675 (above y=710, below y=740!), then down at x=675 (wait: LVG goes right from 610 to 880 at y=615! So x=675 would cross y=615!).
// Even cleaner! Put U301 VCC decoupling C305 & C306 ABOVE y=720? No, y=740..760 are above!
// Just put C305 & C306 in the spacious pocket x=605..670, y=670..725? Too tight!
// Or route LVG from (550, 710) -> (595, 710) -> (595, 615) -> (700, 615), AND route VCC from (550, 720) -> (650, 720) -> label 'VCC_PRI_15V' + PowerFlag right at (650, 728)? Wait: PowerFlag height ~15 might touch y=740!
// Better: give U301 VCC its own clean stub + label 'VCC_PRI_15V' at (630, 720), AND place the VCC decoupling bank (PowerFlag VCC_PRI_15V + C305 100nF + C306 10uF) cleanly at (835, 360) next to HS2!
// Let's verify: (550, 720) -> (640, 720) with NetLabel 'VCC_PRI_15V' at (605, 720) touches NOTHING (y=740 above, y=710 below)! And C305 + C306 on 'VCC_PRI_15V' <-> 'PGND' at (835..885, 360) has abundant space! Zero crossings!
await wb.tieOutwardLabel(PAGE_META, U301.byNum['12'], 'VCC_PRI_15V', 85, 'right');

const Y_VGND = 280;
wb.seg('PGND', 835, Y_VGND, 985, Y_VGND);
const pgVcc = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 885, 250, 0);
wb.flagPt(pgVcc);
wb.orth('PGND', 885, Y_VGND, pgVcc.x, pgVcc.y, false);

const pfVcc2 = await placeNetFlag(PAGE_META, 'Power', 'VCC_PRI_15V', 860, 435, 0);
wb.flagPt(pfVcc2);
wb.seg('VCC_PRI_15V', 835, 410, 885, 410);
wb.orth('VCC_PRI_15V', 860, 410, pfVcc2.x, pfVcc2.y, false);
const C305 = await placeVertical(PAGE_META, 'C49678', 835, 345, '1', { designator: 'C305' });
const C306 = await placeVertical(PAGE_META, 'C15850', 885, 345, '1', { designator: 'C306' });
wb.connectPins('VCC_PRI_15V', C305.byNum['1'], { x: 835, y: 410 }, false);
wb.connectPins('PGND', C305.byNum['2'], { x: 835, y: Y_VGND }, false);
wb.connectPins('VCC_PRI_15V', C306.byNum['1'], { x: 885, y: 410 }, false);
wb.connectPins('PGND', C306.byNum['2'], { x: 885, y: Y_VGND }, false);

const HS2A = await placeComp(PAGE_META, 'C4697', 965, 365, { rot: 0, designator: 'HS2A' });
const HS2B = await placeComp(PAGE_META, 'C4697', 1020, 365, { rot: 0, designator: 'HS2B' });
wb.pin('PGND', HS2A.byNum['1']);
wb.pin('PGND', HS2B.byNum['1']);
const xHs2Gnd = HS2A.byNum['1'].x - 15;
wb.poly('PGND', [[HS2A.byNum['1'].x, HS2A.byNum['1'].y], [xHs2Gnd, HS2A.byNum['1'].y], [xHs2Gnd, Y_VGND]]);
wb.poly('PGND', [[HS2B.byNum['1'].x, HS2B.byNum['1'].y], [HS2B.byNum['1'].x - 15, HS2B.byNum['1'].y], [HS2B.byNum['1'].x - 15, Y_VGND]]);

// Pin 16: VBOOT (550, 760) -> D301 (US1M: 2=A -> VCC_PRI_15V, 1=K -> LLC_BOOT) + C304 (100nF to LLC_HB_SW)
const D301 = await placeHoriz(PAGE_META, 'C330229', 525, 955, '2', { designator: 'D301' });
await wb.tiePinToFlag(PAGE_META, D301.byNum['2'], 'Power', 'VCC_PRI_15V', -35, 15, 0, true);
const C304 = await placeVertical(PAGE_META, 'C49678', 595, 850, '1', { designator: 'C304' });
wb.pin('LLC_BOOT', U301.byNum['16']);
wb.pin('LLC_BOOT', D301.byNum['1']);
wb.pin('LLC_BOOT', C304.byNum['1']);
wb.poly('LLC_BOOT', [[D301.byNum['1'].x, 955], [595, 955], [595, C304.byNum['1'].y]]);
wb.poly('LLC_BOOT', [[550, 760], [575, 760], [575, 955]]);
wb.label('LLC_BOOT', 565, 955, 0);

// Half-Bridge MOSFETs Q301 (910, 865) & Q302 (910, 615)
const Y_400 = 995;
const Y_HB = 740;
const Y_PGND_HB = 480;
const Q301 = await placeComp(PAGE_META, 'C502881', 910, 865, { rot: 0, designator: 'Q301' });
const Q302 = await placeComp(PAGE_META, 'C502881', 910, 615, { rot: 0, designator: 'Q302' });

// V_PFC_400V top rail + HF decoupling C315 (2.2nF/1kV 1206)
const pfBus400 = await placeNetFlag(PAGE_META, 'Power', 'V_PFC_400V', 910, 1025, 0);
wb.flagPt(pfBus400);
wb.seg('V_PFC_400V', 910, Y_400, 980, Y_400);
wb.orth('V_PFC_400V', 910, Y_400, pfBus400.x, pfBus400.y, false);
wb.connectPins('V_PFC_400V', Q301.byNum['2'], { x: 910, y: Y_400 }, false);

const C315 = await placeVertical(PAGE_META, 'C35220', 980, 910, '1', { designator: 'C315' });
wb.connectPins('V_PFC_400V', C315.byNum['1'], { x: 980, y: Y_400 }, false);
await wb.tiePinToFlag(PAGE_META, C315.byNum['2'], 'Ground', 'PGND', 0, -20, 0, false);

// Pin 15: HVG (550, 750) -> R310 (22R) || D302 (1N4148W) -> LLC_HVG_DRV (+ R311 10k G-S pull-down to LLC_HB_SW)
const R310 = await placeHoriz(PAGE_META, 'C17561', 690, 865, '1', { designator: 'R310' });
const D302 = await placeHoriz(PAGE_META, 'C81598', 690, 905, '1', { designator: 'D302' });
const R311 = await placeVertical(PAGE_META, 'C17414', 835, 800, '1', { designator: 'R311' });

wb.pin('LLC_HVG', U301.byNum['15']);
wb.pin('LLC_HVG', R310.byNum['1']);
wb.pin('LLC_HVG', D302.byNum['1']);
wb.poly('LLC_HVG', [[550, 750], [620, 750], [620, 905], [D302.byNum['1'].x, 905]]);
wb.seg('LLC_HVG', 620, 865, R310.byNum['1'].x, 865);
wb.label('LLC_HVG', 620, 810, 90);

wb.pin('LLC_HVG_DRV', R310.byNum['2']);
wb.pin('LLC_HVG_DRV', D302.byNum['2']);
wb.pin('LLC_HVG_DRV', R311.byNum['1']);
wb.pin('LLC_HVG_DRV', Q301.byNum['1']);
wb.seg('LLC_HVG_DRV', R310.byNum['2'].x, 865, Q301.byNum['1'].x, 865);
wb.poly('LLC_HVG_DRV', [[D302.byNum['2'].x, 905], [740, 905], [740, 865]]);
wb.seg('LLC_HVG_DRV', 835, R311.byNum['1'].y, 835, 865);
wb.label('LLC_HVG_DRV', 810, 865, 0);

// Pin 11: LVG (550, 710) -> R312 (22R) || D303 (1N4148W) -> LLC_LVG_DRV (+ R313 10k G-S pull-down to PGND)
const R312 = await placeHoriz(PAGE_META, 'C17561', 690, 615, '1', { designator: 'R312' });
const D303 = await placeHoriz(PAGE_META, 'C81598', 690, 655, '1', { designator: 'D303' });
const R313 = await placeVertical(PAGE_META, 'C17414', 835, 545, '1', { designator: 'R313' });

wb.pin('LLC_LVG', U301.byNum['11']);
wb.pin('LLC_LVG', R312.byNum['1']);
wb.pin('LLC_LVG', D303.byNum['1']);
wb.poly('LLC_LVG', [[550, 710], [620, 710], [620, 615], [R312.byNum['1'].x, 615]]);
wb.seg('LLC_LVG', 620, 655, D303.byNum['1'].x, 655);
wb.label('LLC_LVG', 620, 680, 90);

wb.pin('LLC_LVG_DRV', R312.byNum['2']);
wb.pin('LLC_LVG_DRV', D303.byNum['2']);
wb.pin('LLC_LVG_DRV', R313.byNum['1']);
wb.pin('LLC_LVG_DRV', Q302.byNum['1']);
wb.seg('LLC_LVG_DRV', R312.byNum['2'].x, 615, Q302.byNum['1'].x, 615);
wb.poly('LLC_LVG_DRV', [[D303.byNum['2'].x, 655], [740, 655], [740, 615]]);
wb.seg('LLC_LVG_DRV', 835, R313.byNum['1'].y, 835, 615);
wb.label('LLC_LVG_DRV', 800, 615, 0);

// =========================================================================
// 3. Resonant Tank: L301 (PQ2620 22uH 3P), T301 (PQ3535 19:3:3), Cr Bank C301..C303 (3x33nF)
// =========================================================================
const L301 = await placeHoriz(PAGE_META, 'PROJ:L301_PQ2620_22UH_3P', 1060, Y_HB, '1', {
  designator: 'L301',
});
const T301 = await placeComp(PAGE_META, 'PROJ:T301_PQ3535', 1220, 715, {
  rot: 0,
  designator: 'T301',
});
await markNoConnect(PAGE_META, T301, ['2', '3', '4', '8', '11']);

// LLC_HB_SW horizontal spine y=740: U301.14 -> C304.2 -> R311.2 -> Q301.3 & Q302.2 -> L301.1
wb.pin('LLC_HB_SW', U301.byNum['14']);
wb.pin('LLC_HB_SW', C304.byNum['2']);
wb.pin('LLC_HB_SW', R311.byNum['2']);
wb.pin('LLC_HB_SW', Q301.byNum['3']);
wb.pin('LLC_HB_SW', Q302.byNum['2']);
wb.pin('LLC_HB_SW', L301.byNum['1']);
wb.seg('LLC_HB_SW', 550, Y_HB, L301.byNum['1'].x, Y_HB);
wb.seg('LLC_HB_SW', 595, Y_HB, 595, C304.byNum['2'].y);
wb.seg('LLC_HB_SW', 835, Y_HB, 835, R311.byNum['2'].y);
wb.seg('LLC_HB_SW', 910, Q302.byNum['2'].y, 910, Q301.byNum['3'].y);
wb.label('LLC_HB_SW', 975, Y_HB, 0);

// LLC_RES_NODE: L301.2 -> T301.1
wb.connectPins('LLC_RES_NODE', L301.byNum['2'], T301.byNum['1'], true, true);

// PGND power rail for Half-Bridge & Cr bank (x=835..1170, y=480)
wb.seg('PGND', 835, Y_PGND_HB, 1170, Y_PGND_HB);
const pgHb = await placeNetFlag(PAGE_META, 'Ground', 'PGND', 1055, 450, 0);
wb.flagPt(pgHb);
wb.orth('PGND', 1055, Y_PGND_HB, pgHb.x, pgHb.y, false);
wb.connectPins('PGND', R313.byNum['2'], { x: 835, y: Y_PGND_HB }, false);
wb.connectPins('PGND', Q302.byNum['3'], { x: 910, y: Y_PGND_HB }, false);

// T301 Pin 6 (EMI copper shield) -> PGND at x=1170
wb.pin('PGND', T301.byNum['6']);
wb.poly('PGND', [[T301.byNum['6'].x, T301.byNum['6'].y], [1170, T301.byNum['6'].y], [1170, Y_PGND_HB]]);

// T301 Pin 5 -> LLC_CR_RET spine (x=1000..1145, y=625) -> C301, C302, C303 (3x33nF/1kV) to PGND
wb.pin('LLC_CR_RET', T301.byNum['5']);
wb.poly('LLC_CR_RET', [[T301.byNum['5'].x, T301.byNum['5'].y], [1145, T301.byNum['5'].y], [1145, 625], [1000, 625]]);
wb.label('LLC_CR_RET', 1075, 625, 0);

for (const [des, xCr] of [['C301', 1000], ['C302', 1055], ['C303', 1110]]) {
  const cr = await placeVertical(PAGE_META, 'C390163', xCr, 550, '2', { designator: des });
  wb.connectPins('LLC_CR_RET', cr.byNum['2'], { x: xCr, y: 625 }, false);
  wb.connectPins('PGND', cr.byNum['1'], { x: xCr, y: Y_PGND_HB }, false);
}

// =========================================================================
// 4. T301 Secondary Outputs (12=SR_DRAIN_A, 9&10=VOUT_31V5, 7=SR_DRAIN_B) & Cross-Barrier CY301
// =========================================================================
await addText(PAGE_META, 1200, 815, '‖ IEC 62368-1 3750VAC 加强绝缘边界 (≥8.5mm + 2mm 铣槽) ‖');

// Pin 12 -> SR_DRAIN_A
wb.pin('SR_DRAIN_A', T301.byNum['12']);
wb.seg('SR_DRAIN_A', T301.byNum['12'].x, 740, 1420, 740);
wb.label('SR_DRAIN_A', 1340, 740, 0);

// Pin 9 & Pin 10 -> Center Tap VOUT_31V5
wb.pin('VOUT_31V5', T301.byNum['10']);
wb.pin('VOUT_31V5', T301.byNum['9']);
wb.poly('VOUT_31V5', [[T301.byNum['10'].x, 720], [1285, 720], [1285, 710], [T301.byNum['9'].x, 710]]);
wb.seg('VOUT_31V5', 1285, 715, 1420, 715);
const pfVoP2 = await placeNetFlag(PAGE_META, 'Power', 'VOUT_31V5', 1420, 730, 0);
wb.flagPt(pfVoP2);
wb.orth('VOUT_31V5', 1420, 715, pfVoP2.x, pfVoP2.y, false);
wb.label('VOUT_31V5', 1340, 715, 0);

// Pin 7 -> SR_DRAIN_B
wb.pin('SR_DRAIN_B', T301.byNum['7']);
wb.seg('SR_DRAIN_B', T301.byNum['7'].x, 690, 1420, 690);
wb.label('SR_DRAIN_B', 1340, 690, 0);

// Safety Y1 Capacitor CY301 (2200pF/400VAC) bridging PGND <-> SGND across isolation slot
await addText(PAGE_META, 1120, 415, '跨初次级加强绝缘安规电容 CY301 (Y1 2200pF/400VAC)');
const CY301 = await placeHoriz(PAGE_META, 'C2974840', 1220, 355, '1', { designator: 'CY301' });
await wb.tiePinToFlag(PAGE_META, CY301.byNum['1'], 'Ground', 'PGND', -40, -25, 0, true);
await wb.tiePinToFlag(PAGE_META, CY301.byNum['2'], 'Ground', 'SGND', 40, -25, 0, true);

const flushP2 = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 15000 });
return { page: 'P2_LLC_Power', flushP2 };
