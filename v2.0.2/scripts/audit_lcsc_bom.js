const lcscIds = [
  'C5444674', // SW3566H
  'C406808',  // SW3516H
  'C86513',   // CSD18540Q5B
  'C6358489', // XAL1010-103MED
  'C49261540',// AAPS1010M100F
  'C3911658', // XAL1510-223MED
  'C20415555',// FCH1365-220M
  'C720195',  // 0456040.DR 40A
  'C5183817', // 1032SF40A
  'C142876',  // 0451008.MRL 8A
  'C545399',  // 6125SF 8A
  'C5291559', // USB4145-03-0230-C
  'C22394177',// USB-125-W-CU-5A
  'C428722',  // XT60PW-F
  'C46550451',// PA50V220M10x12
  'C407954',  // EEUFR1J471
  'C77102',   // GRM32ER71H106KA12L
  'C6112656', // CGA6N3X7R2A225K230AB
  'C323766',  // CUM2512-24FR003
  'C323768',  // CUM2512-24FR005
  'C477928',  // LM5164DDAR
  'C22398298',// MSS1246-333MLC
  'C356786',  // SMCJ33A
  'C95970',   // SDNT2012X104F4250FTF
  'C7497160', // QN0805X103F3435FA
  'C492403',  // 4P fan header
  'C17024',   // CL21A106KPFNNNE 10uF 10V 0805
  'C28323',   // CL21B105KBFNNNE 1uF 50V 0805
  'C49678',   // CC0805KRX7R9BB104 100nF 50V 0805
  'C2168048', // TMK325B7226KMHT 22uF 25V 1210
  'C53552511' // GT-USB-7118A03 (for reference comparison)
];

const byCode = {};
for (const code of lcscIds) {
  try {
    const res = await eda.lib_Device.getByLcscIds(code);
    byCode[code] = res || null;
  } catch (e) {
    byCode[code] = { error: String(e) };
  }
}

let searchGroups = [];
let searchError = null;
try {
  searchGroups = await eda.lib_Device.batchSearchDevices({
    uid: 'lcsc',
    queries: [
      { wd: 'SW3566', limit: 6 },
      { wd: 'SW3516H', limit: 6 },
      { wd: '60V PDFN5x6 NMOS', limit: 8 },
      { wd: '10uH 功率电感 10x10', limit: 8 },
      { wd: '22uH 功率电感 15A', limit: 8 },
      { wd: '33uH 屏蔽电感 6x6', limit: 8 },
      { wd: '40A 贴片保险丝', limit: 8 },
      { wd: '8A 2410 保险丝', limit: 8 },
      { wd: 'Type-C 立式 5A 16P', limit: 8 },
      { wd: 'ESD 30V SOT-23', limit: 6 },
      { wd: 'ESD 超低电容 DFN', limit: 6 }
    ]
  });
} catch (e) {
  searchError = String(e);
}

return {
  lcsc_count: lcscIds.length,
  byCode,
  searchError,
  searchGroups
};
