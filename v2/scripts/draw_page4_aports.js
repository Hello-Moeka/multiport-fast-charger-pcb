const PAGE_META = {
  projectId: '099b35b41b11c63c3bf0769109bce07031c7da3442f615eecf2baf4883ecb4a0',
  schematicName: 'Schematic2',
  pageName: 'P4',
  pageUuid: '19a517f34505176e',
};

const t0 = Date.now();
const CODES = [
  'C406808', 'C86513', 'C51908845', 'C20415555', 'C500617',
  'C46550451', 'C50767259', 'C49678', 'C28323',
  'C107146', 'C62768', 'C114566', 'C114572',
  'C7497160', 'C22394177', 'C2687116',
  'C17561', 'C17557', 'C106244',
];

await loadDevices(CODES);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 70, 1110, 'SHEET 4/5: 04_Port_A1_A2_SW3516H | A1 & A2 独立 Type-A 快充通道 (62 器件, V2.1)');
await addText(PAGE_META, 70, 1075, '【SW3516H 40V保护】Pin26=GND；USBLC6 Pin5=NC；新增 SW-GND RC吸收(2.2R+1nF/100V)、BST串联2.2R(Rk06)、VBUSA串联220R(Rk07)。');

async function drawTypeAChannel(portName, k, yB) {
  const N = (s) => `${portName}_${s}`;
  const D = (suffix) => `${k}${suffix}`;

  await addText(PAGE_META, 190, yB + 145, `--- PORT ${portName} (SW3516H + 22uH FCH1365-220M + 5mOhm + BSC0702LS-MS + 板载 10k B3435 NTC + 2k 串联) ---`);

  const yVin = yB + 115;
  const yVout = yB + 115;
  const ySw = yB + 25;
  const yGnd = yB - 65;
  const ySub = yB - 125;

  // 1. Input Capacitors (1x 220uF + 2x 10uF + 1x 100nF)
  const pfVin = await placeNetFlag(PAGE_META, 'Power', N('VIN'), 120, yVin + 30, 0);
  wb.pt(N('VIN'), pfVin.x, pfVin.y);
  wb.orth(N('VIN'), pfVin.x, yVin, pfVin.x, pfVin.y, false);

  const inCaps = [
    [`C${D('01')}`, 'C46550451', 120],
    [`C${D('03')}`, 'C50767259', 200],
    [`C${D('04')}`, 'C50767259', 260],
    [`C${D('05')}`, 'C49678',    320],
  ];
  for (const [des, code, cx] of inCaps) {
    const cap = await placeVertical(PAGE_META, code, cx, yB + 30, '1', { designator: des });
    wb.pin(N('VIN'), cap.byNum['1']);
    wb.pin('GND', cap.byNum['2']);
    wb.orth(N('VIN'), cap.byNum['1'].x, cap.byNum['1'].y, cap.byNum['1'].x, yVin, false);
    wb.orth('GND', cap.byNum['2'].x, cap.byNum['2'].y, cap.byNum['2'].x, yGnd, false);
  }

  // 2. Buck HS / LS MOSFETs (CSD18540Q5B)
  const Qk01 = await placeVertical(PAGE_META, 'C86513', 420, yB + 80, '5', { rot: 90, designator: `Q${D('01')}` });
  for (const pNum of ['5', '6', '7', '8']) {
    wb.pin(N('VIN'), Qk01.byNum[pNum]);
    wb.orth(N('VIN'), Qk01.byNum[pNum].x, Qk01.byNum[pNum].y, Qk01.byNum[pNum].x, yVin, false);
  }
  wb.seg(N('VIN'), 120, yVin, Math.max(...['5','6','7','8'].map(n => Qk01.byNum[n].x)), yVin);
  for (const pNum of ['1', '2', '3']) {
    wb.pin(N('SW'), Qk01.byNum[pNum]);
    wb.orth(N('SW'), Qk01.byNum[pNum].x, Qk01.byNum[pNum].y, Qk01.byNum[pNum].x, ySw, false);
  }
  {
    const g1 = Qk01.byNum['4'];
    wb.pin(N('HG'), g1);
    wb.poly(N('HG'), [[g1.x, g1.y], [g1.x, g1.y - 10], [g1.x + 40, g1.y - 10]]);
    wb.label(N('HG'), g1.x + 20, g1.y - 10, 0);
  }

  const Qk02 = await placeVertical(PAGE_META, 'C86513', 420, yB - 15, '5', { rot: 90, designator: `Q${D('02')}` });
  for (const pNum of ['5', '6', '7', '8']) {
    wb.pin(N('SW'), Qk02.byNum[pNum]);
    wb.orth(N('SW'), Qk02.byNum[pNum].x, Qk02.byNum[pNum].y, Qk02.byNum[pNum].x, ySw, false);
  }
  for (const pNum of ['1', '2', '3']) {
    wb.pin('GND', Qk02.byNum[pNum]);
    wb.orth('GND', Qk02.byNum[pNum].x, Qk02.byNum[pNum].y, Qk02.byNum[pNum].x, yGnd, false);
  }
  {
    const g2 = Qk02.byNum['4'];
    wb.pin(N('LG'), g2);
    wb.poly(N('LG'), [[g2.x, g2.y], [g2.x, g2.y - 10], [g2.x + 40, g2.y - 10]]);
    wb.label(N('LG'), g2.x + 20, g2.y - 10, 0);
  }

  // Inductor Lk01 (22uH FCH1365-220M) at x=520, y=ySw
  const Lk01 = await placeComp(PAGE_META, 'C20415555', 520, ySw, { rot: 0, designator: `L${D('01')}` });
  const lIn = Lk01.byNum['1'].x <= Lk01.byNum['2'].x ? Lk01.byNum['1'] : Lk01.byNum['2'];
  const lOut = lIn.num === '1' ? Lk01.byNum['2'] : Lk01.byNum['1'];
  wb.pin(N('SW'), lIn);
  const swMinX = Math.min(...['1','2','3'].map(n => Qk01.byNum[n].x), ...['5','6','7','8'].map(n => Qk02.byNum[n].x));
  wb.seg(N('SW'), swMinX, ySw, lIn.x, ySw);
  wb.label(N('SW'), 475, ySw, 0);

  wb.pin(N('VOUT'), lOut);
  wb.orth(N('VOUT'), lOut.x, lOut.y, 565, yVout, true);
  wb.label(N('VOUT'), 610, yVout, 0);

  // 3. Output Capacitors (1x 220uF + 2x 10uF + 1x 100nF)
  const outCaps = [
    [`C${D('06')}`, 'C46550451', 590],
    [`C${D('07')}`, 'C50767259', 645],
    [`C${D('08')}`, 'C50767259', 690],
    [`C${D('09')}`, 'C49678',    735],
  ];
  for (const [des, code, cx] of outCaps) {
    const cap = await placeVertical(PAGE_META, code, cx, yB + 30, '1', { designator: des });
    wb.pin(N('VOUT'), cap.byNum['1']);
    wb.pin('GND', cap.byNum['2']);
    wb.orth(N('VOUT'), cap.byNum['1'].x, cap.byNum['1'].y, cap.byNum['1'].x, yVout, false);
    wb.orth('GND', cap.byNum['2'].x, cap.byNum['2'].y, cap.byNum['2'].x, yGnd, false);
  }

  // GND spine across power stage
  const gfPower = await placeNetFlag(PAGE_META, 'Ground', 'GND', 95, yGnd - 30, 0);
  wb.pt('GND', gfPower.x, gfPower.y);
  wb.orth('GND', 95, yGnd, gfPower.x, gfPower.y, false);
  wb.seg('GND', 95, yGnd, 735, yGnd);

  // 4. Shunt Rk01 (5mOhm) + Static Output Switch Qk04 (BSC0702LS-MS) + Ck19 (10uF on VBUS)
  const Rk01 = await placeHoriz(PAGE_META, 'C500617', 780, yVout, '1', { designator: `R${D('01')}` });
  wb.pin(N('VOUT'), Rk01.byNum['1']);
  wb.seg(N('VOUT'), 565, yVout, Rk01.byNum['1'].x, yVout);

  const Qk04 = await placeHoriz(PAGE_META, 'C51908845', 855, yVout, '5', { rot: 270, designator: `Q${D('04')}` });
  wb.pin(N('CSNA'), Rk01.byNum['2']);
  wb.pin(N('CSNA'), Qk04.byNum['5']);
  wb.orth(N('CSNA'), Rk01.byNum['2'].x, Rk01.byNum['2'].y, Qk04.byNum['5'].x, Qk04.byNum['5'].y, true);
  wb.label(N('CSNA'), r3((Rk01.byNum['2'].x + Qk04.byNum['5'].x) / 2), yVout, 0);
  await wb.tieOutwardLabel(PAGE_META, Qk04.byNum['4'], N('GATE'), 40);

  const sX = Math.max(Qk04.byNum['1'].x, Qk04.byNum['2'].x, Qk04.byNum['3'].x);
  const vbusTapX = sX + 35;
  for (const pNum of ['1', '2', '3']) {
    wb.pin(N('VBUS'), Qk04.byNum[pNum]);
    wb.orth(N('VBUS'), Qk04.byNum[pNum].x, Qk04.byNum[pNum].y, vbusTapX, yVout, true);
  }
  const Ck19 = await placeVertical(PAGE_META, 'C50767259', vbusTapX, yB + 45, '1', { designator: `C${D('19')}` });
  wb.pin(N('VBUS'), Ck19.byNum['1']);
  wb.orth(N('VBUS'), vbusTapX, yVout, Ck19.byNum['1'].x, Ck19.byNum['1'].y, false);
  wb.label(N('VBUS'), vbusTapX, yB + 85, 0);
  await wb.tiePinToFlag(PAGE_META, Ck19.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // 5. Controller Support Sub-Row (ySub = yB - 125)
  const Ck10 = await placeVertical(PAGE_META, 'C28323', 145, ySub, '1', { designator: `C${D('10')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck10.byNum['1'], N('VDD'), 35, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck10.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  const Ck11 = await placeVertical(PAGE_META, 'C28323', 200, ySub, '1', { designator: `C${D('11')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck11.byNum['1'], N('VDRV'), 35, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck11.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // BST 2.2R series resistor Rk06 + BST Cap Ck12
  const Rk06 = await placeHoriz(PAGE_META, 'C17561', 265, ySub, '1', { designator: `R${D('06')}` });
  await wb.tieOutwardLabel(PAGE_META, Rk06.byNum['1'], N('BST'), 30, 'left');
  const Ck12 = await placeHoriz(PAGE_META, 'C49678', 335, ySub, '1', { designator: `C${D('12')}` });
  wb.pin(N('BST_CAP'), Rk06.byNum['2']);
  wb.pin(N('BST_CAP'), Ck12.byNum['1']);
  wb.orth(N('BST_CAP'), Rk06.byNum['2'].x, Rk06.byNum['2'].y, Ck12.byNum['1'].x, Ck12.byNum['1'].y, true);
  wb.label(N('BST_CAP'), r3((Rk06.byNum['2'].x + Ck12.byNum['1'].x) / 2), ySub, 0);
  await wb.tieOutwardLabel(PAGE_META, Ck12.byNum['2'], N('SW'), 35, 'right');

  // Ck13 (100nF across CSPA/CSNA) & Ck22 (10uF/50V CSNA to GND)
  const Ck13 = await placeVertical(PAGE_META, 'C49678', 420, ySub, '1', { designator: `C${D('13')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck13.byNum['1'], N('VOUT'), 35, 'up');
  await wb.tieOutwardLabel(PAGE_META, Ck13.byNum['2'], N('CSNA'), 35, 'down');

  const Ck22 = await placeVertical(PAGE_META, 'C50767259', 490, ySub, '1', { designator: `C${D('22')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck22.byNum['1'], N('CSNA'), 35, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck22.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // COMP RC: Ck15 (2.2nF) + Rk03 (20k) + Ck16 (100pF)
  const Ck15 = await placeHoriz(PAGE_META, 'C107146', 590, ySub + 15, '1', { designator: `C${D('15')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck15.byNum['1'], N('COMP'), 35, 'left');
  const Rk03 = await placeHoriz(PAGE_META, 'C114566', 665, ySub + 15, '1', { designator: `R${D('03')}` });
  wb.pin(N('COMP_RC'), Ck15.byNum['2']);
  wb.pin(N('COMP_RC'), Rk03.byNum['1']);
  wb.orth(N('COMP_RC'), Ck15.byNum['2'].x, Ck15.byNum['2'].y, Rk03.byNum['1'].x, Rk03.byNum['1'].y, true);
  wb.label(N('COMP_RC'), r3((Ck15.byNum['2'].x + Rk03.byNum['1'].x) / 2), ySub + 15, 0);
  await wb.tiePinToFlag(PAGE_META, Rk03.byNum['2'], 'Ground', 'GND', 15, -25, 0, true);

  const Ck16 = await placeVertical(PAGE_META, 'C62768', 575, ySub - 30, '1', { designator: `C${D('16')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck16.byNum['1'], N('COMP'), 30, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck16.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // Onboard NTC + 2k series: Ap_NTC -> Rk04 (2k) -> Ap_NTC_SERIES -> RTk01 (10k) -> GND
  const Rk04 = await placeVertical(PAGE_META, 'C114572', 775, ySub + 25, '1', { designator: `R${D('04')}` });
  const RTk01 = await placeVertical(PAGE_META, 'C7497160', 775, ySub - 35, '1', { designator: `RT${D('01')}` });
  await wb.tieOutwardLabel(PAGE_META, Rk04.byNum['1'], N('NTC'), 30, 'up');
  wb.pin(N('NTC_SERIES'), Rk04.byNum['2']);
  wb.pin(N('NTC_SERIES'), RTk01.byNum['1']);
  wb.orth(N('NTC_SERIES'), Rk04.byNum['2'].x, Rk04.byNum['2'].y, RTk01.byNum['1'].x, RTk01.byNum['1'].y, false);
  const midNtcY = Math.round(((Rk04.byNum['2'].y + RTk01.byNum['1'].y) / 2) / 5) * 5;
  wb.label(N('NTC_SERIES'), 775, midNtcY, 0);
  await wb.tiePinToFlag(PAGE_META, RTk01.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // VBUSA 220R series protection resistor Rk07
  const Rk07 = await placeHoriz(PAGE_META, 'C17557', 890, ySub + 25, '1', { designator: `R${D('07')}` });
  await wb.tieOutwardLabel(PAGE_META, Rk07.byNum['1'], N('VBUS'), 30, 'left');
  await wb.tieOutwardLabel(PAGE_META, Rk07.byNum['2'], N('VBUS_SENSE'), 30, 'right');

  // SW-GND RC Snubber: Rk05 (2.2R 0805) + Ck23 (1nF 100V X7R 0805)
  const Rk05 = await placeHoriz(PAGE_META, 'C17561', 890, ySub - 35, '1', { designator: `R${D('05')}` });
  await wb.tieOutwardLabel(PAGE_META, Rk05.byNum['1'], N('SW'), 30, 'left');
  const Ck23 = await placeVertical(PAGE_META, 'C106244', 965, ySub - 45, '1', { designator: `C${D('23')}` });
  wb.pin(N('SNUB'), Rk05.byNum['2']);
  wb.pin(N('SNUB'), Ck23.byNum['1']);
  wb.orth(N('SNUB'), Rk05.byNum['2'].x, Rk05.byNum['2'].y, Ck23.byNum['1'].x, Ck23.byNum['1'].y, true);
  wb.label(N('SNUB'), Ck23.byNum['1'].x, Rk05.byNum['2'].y, 0);
  await wb.tiePinToFlag(PAGE_META, Ck23.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // 6. Controller Uk01 (SW3516H) at x=1095, y=yB+5
  const Uk01 = await placeComp(PAGE_META, 'C406808', 1095, yB + 5, { rot: 0, designator: `U${D('01')}` });
  await markNoConnect(PAGE_META, Uk01, ['1', '2', '3', '4', '5', '10', '20', '21', '22']);

  // Wire active pins strictly outward along pin.side using staggered lengths (40, 85, 125)
  const pinMap = [
    ['6',  N('VOUT'),  40],
    ['7',  N('VOUT'),  85],
    ['8',  N('CSNA'),  40],
    ['9',  N('VOUT'),  125],
    ['11', N('VBUS_SENSE'), 40],
    ['12', N('VDD'),   85],
    ['14', N('VDRV'),  40],
    ['15', N('BST'),   85],
    ['16', N('LG'),    40],
    ['17', N('HG'),    85],
    ['18', N('SW'),    40],
    ['23', N('GATE'),  85],
    ['24', N('NTC'),   40],
    ['25', N('COMP'),  85],
    ['27', N('DP'),    40],
    ['28', N('DM'),    85],
  ];
  for (const [pNum, netName, len] of pinMap) {
    await wb.tieOutwardLabel(PAGE_META, Uk01.byNum[pNum], netName, len);
  }
  // Power & Ground pins on Uk01 (including CRITICAL Pin 26 = GND!)
  const pushFlagOut = async (pinObj, type, net, dist) => {
    const dx = pinObj.side === 'left' ? -dist : (pinObj.side === 'right' ? dist : 0);
    const dy = pinObj.side === 'bottom' ? -dist : (pinObj.side === 'top' ? dist : 0);
    await wb.tiePinToFlag(PAGE_META, pinObj, type, net, dx, dy, 0, true);
  };
  await pushFlagOut(Uk01.byNum['19'], 'Power',  N('VIN'), 125);
  await pushFlagOut(Uk01.byNum['13'], 'Ground', 'GND',    125);
  await pushFlagOut(Uk01.byNum['26'], 'Ground', 'GND',    125); // H-rev erratum: Pin 26 is GND!
  await pushFlagOut(Uk01.byNum['29'], 'Ground', 'GND',    40);

  // 7. ESD Protection Dk01 (USBLC6-2SC6, Pin5 = NC!) at x=1335, y=yB+45
  const Dk01 = await placeComp(PAGE_META, 'C2687116', 1335, yB + 45, { rot: 0, designator: `D${D('01')}` });
  await markNoConnect(PAGE_META, Dk01, ['5']); // CRITICAL: Never connect Pin 5 VBUS!
  await wb.tieOutwardLabel(PAGE_META, Dk01.byNum['1'], N('DP'), 30, 'left');
  await wb.tieOutwardLabel(PAGE_META, Dk01.byNum['6'], N('DP'), 30, 'right');
  await wb.tiePinToFlag(PAGE_META,    Dk01.byNum['2'], 'Ground', 'GND', -65, 0, 0, true);
  await wb.tieOutwardLabel(PAGE_META, Dk01.byNum['3'], N('DM'), 30, 'left');
  await wb.tieOutwardLabel(PAGE_META, Dk01.byNum['4'], N('DM'), 30, 'right');

  // 8. USB-A Receptacle Jk01 (USB-125-W-CU-5A) at x=1495, y=yB+5
  const Jk01 = await placeComp(PAGE_META, 'C22394177', 1495, yB + 5, { rot: 0, designator: `J${D('01')}` });
  await wb.tieOutwardLabel(PAGE_META, Jk01.byNum['1'], N('VBUS'), 40);
  await wb.tieOutwardLabel(PAGE_META, Jk01.byNum['2'], N('DM'),   85);
  await wb.tieOutwardLabel(PAGE_META, Jk01.byNum['3'], N('DP'),   40);
  await pushFlagOut(Jk01.byNum['4'], 'Ground', 'GND', 115);
  await pushFlagOut(Jk01.byNum['5'], 'Ground', 'GND', 20);
  await pushFlagOut(Jk01.byNum['6'], 'Ground', 'GND', 20);
}

await drawTypeAChannel('A1', 5, 860);
await drawTypeAChannel('A2', 6, 430);

const flushRes = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 25000 });
await sleep(1500);

return {
  page: 'P4',
  elapsedMs: Date.now() - t0,
  flushRes,
};
