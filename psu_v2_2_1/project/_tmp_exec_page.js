const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const r3 = (v) => Math.round(Number(v) * 1000) / 1000;
const TOL = 0.25;

const DEV_CACHE = {};
const VERT_ROT_CACHE = {};

// Domain regexes strictly matching psu_v2_1/scripts/audit_psu_v2_1_netlist.py
const PRI_RES = [
  /^AC_L/, /^AC_N/, /^L_IN/, /^N_IN/, /^EMI_/, /^MOV_/, /^NTC_INRUSH/,
  /^BR_/, /^RECT_/, /^HV_/, /^PFC_/, /^V_PFC/, /^BUS_400/, /^BUS_390/, /^VBUS_HV/,
  /^LLC_/, /^PRI_/, /^PGND$/, /^HV_GND$/, /^PRI_GND$/, /^GND_PRI$/,
  /^VCC_PRI/, /^VDD_VIPER$/, /^AUX_PRI/, /^AUX_DRAIN/, /^AUX_FB_PRI/, /^AUX_RCD/, /^AUX_VDD/,
  /^HS1_OTP_/, /^LNK_/, /^AC_AUX_/,
  /^RELAY_/, /^OCP_PRI/, /^OVP_PRI/, /^DIS_PRI/, /^NTC_PRI/,
];
const SEC_RES = [
  /^VOUT/, /^OUT_31/, /^BUS_31/, /^SEC_/, /^SGND$/, /^GND_SEC$/, /^OUT_GND$/, /^GND$/,
  /^SR_/, /^AUX_SEC/, /^AUX_12V/, /^VCC_12V/, /^FAN_/, /^NTC_FAN/, /^NTC_SEC/,
  /^FB_/, /^COMP_SEC/, /^SS_RAMP/, /^OVP_/, /^OCP_/, /^VREF/, /^POT_/, /^TRIM_/,
  /^LED_/, /^PWR_OK/, /^FAULT/, /^OTP_SEC/,
];
const PE_RES = [/^PE$/, /^EARTH$/, /^CHASSIS_PE$/, /^GND_PE$/];

function assertValidNetDomain(net) {
  if (!net || net.startsWith('$')) {
    throw new Error(`Invalid or unnamed net '${net}'`);
  }
  const u = net.toUpperCase();
  if (PE_RES.some((re) => re.test(u))) return 'PE';
  if (PRI_RES.some((re) => re.test(u))) return 'PRIMARY';
  if (SEC_RES.some((re) => re.test(u))) return 'SECONDARY';
  throw new Error(`Net '${net}' does not match any PRIMARY/SECONDARY/PE domain pattern in audit_psu_v2_1_netlist.py!`);
}

async function loadDevices(codes) {
  for (const c of codes) {
    if (DEV_CACHE[c]) continue;
    const PROJ_CUSTOM_SPECS = {
      'PROJ:J101_WIRE_AC_3P': {
        devName: 'WIRE_SOLDER_AC_3P_D2_2',
        symCode: 'C601223',
        fpCode: 'C601223',
        m3dCode: null,
        desc: 'AC 220V 直焊导线大孔焊盘 3P Ø2.2/4.8mm (DNP 不贴装端子)',
        meta: {
          name: 'WIRE-SOLDER-AC-3P-D2.2 (DNP)',
          designator: 'J?',
          addIntoBom: false,
          addIntoPcb: true,
          manufacturer: 'PCB_PAD',
          manufacturerId: 'WIRE-SOLDER-AC-3P',
          supplier: '',
          supplierId: '',
          otherProperty: {
            'LCSC Part Name': 'WIRE-SOLDER-AC-3P-D2.2 (DNP)',
            'Supplier Footprint': 'WIRE-SOLDER-AC-3P',
          },
        },
      },
      'PROJ:J401_WIRE_DC_4P': {
        devName: 'WIRE_SOLDER_DC_4P_D3_0',
        symCode: 'C8416',
        fpCode: 'C8416',
        m3dCode: null,
        desc: 'DC 31.5V/27A 直焊导线大孔焊盘 4P Ø3.0/5.6mm (DNP 不贴装端子)',
        meta: {
          name: 'WIRE-SOLDER-DC-4P-D3.0 (DNP)',
          designator: 'J?',
          addIntoBom: false,
          addIntoPcb: true,
          manufacturer: 'PCB_PAD',
          manufacturerId: 'WIRE-SOLDER-DC-4P',
          supplier: '',
          supplierId: '',
          otherProperty: {
            'LCSC Part Name': 'WIRE-SOLDER-DC-4P-D3.0 (DNP)',
            'Supplier Footprint': 'WIRE-SOLDER-DC-4P',
          },
        },
      },
      'PROJ:L201_157125_470UH': {
        devName: 'XGY_157125_470UH_V2_1',
        symCode: 'C5157129',
        fpCode: 'C5157129',
        sysFpUuid: 'dda2b1481b7a4502b210c5b2225288e4',
        m3dCode: null,
        desc: 'PFC 升压铁硅铝磁环电感 兴广域 157125 470uH 17A Ø1.5mm (淘宝现货)',
        meta: {
          name: 'XGY-157125-470uH-17A',
          designator: 'L?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'XGY(兴广域淘宝现货)',
          manufacturerId: 'XGY-157125-470uH-17A',
          supplier: 'Taobao',
          supplierId: 'TAOBAO_XGY_157125',
          otherProperty: {
            'LCSC Part Name': 'XGY-157125-470uH-17A',
            'Supplier Footprint': 'TOROID-157125-44.5x19.4mm',
            Value: '470uH_17A_157125',
          },
        },
      },
      'PROJ:L301_PQ2620_22UH_3P': {
        devName: 'XGY_PQ2620_22UH_3P_V2_1',
        symCode: 'C5157129',
        fpCode: 'C5157129',
        m3dCode: null,
        desc: 'LLC 外置谐振扁铜电感 兴广域 PQ2620 22uH 15A Isat=16A 三脚插件 (淘宝现货)',
        meta: {
          name: 'XGY-PQ2620-22uH-15A-3P',
          designator: 'L?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'XGY(兴广域淘宝现货)',
          manufacturerId: 'XGY-PQ2620-22uH-15A-3P',
          supplier: 'Taobao',
          supplierId: 'TAOBAO_XGY_PQ2620_22UH',
          otherProperty: {
            'LCSC Part Name': 'XGY-PQ2620-22uH-15A-3P',
            'Supplier Footprint': 'PQ2620-22uH-3P',
            Value: '22uH_15A_PQ2620',
          },
        },
      },
      'PROJ:T301_PQ3535': {
        devName: 'PQ3535_140UH_V2_1',
        symCode: 'C55199154',
        fpCode: 'C55199154',
        m3dCode: null,
        desc: 'LLC 主隔离变压器 PQ3535(6+6P) 19:3:3 Lm=140uH (全板唯一定制绕制件)',
        meta: {
          name: 'CUSTOM-PQ3535-19-3-3-140uH',
          designator: 'T?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'Custom Magnetics',
          manufacturerId: 'CUSTOM-PQ3535-19-3-3-140uH',
          supplier: '',
          supplierId: '',
          otherProperty: {
            'LCSC Part Name': 'CUSTOM-PQ3535-19-3-3-140uH',
            'Supplier Footprint': 'PQ3535-6+6P',
            Value: 'PQ3535_19:3:3_Lm140uH',
          },
        },
      },
      'PROJ:J701_HDR_2P': {
        devName: 'HDR_M_2_54_1X2_C124375',
        symCode: 'C54444766',
        fpCode: 'C124375',
        m3dCode: 'C124375',
        desc: '12V 散热风扇无护套 2P 2.54mm 排针 B-2100S02P-A110',
        meta: {
          name: 'B-2100S02P-A110',
          designator: 'J?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'Ckmtw(灿科盟)',
          manufacturerId: 'B-2100S02P-A110',
          supplier: 'LCSC',
          supplierId: 'C124375',
          otherProperty: {
            'LCSC Part Name': '1x2P 间距:2.54mm 方针 直插',
            'Supplier Footprint': '插件,P=2.54mm',
            'JLCPCB Part Class': 'Extended Part',
          },
        },
      },
      'PROJ:J702_HDR_4P': {
        devName: 'HDR_M_2_54_1X4_C124378',
        symCode: 'C41422491',
        fpCode: 'C124378',
        m3dCode: 'C124378',
        desc: '外接状态指示无护套 4P 2.54mm 排针 B-2100S04P-A110',
        meta: {
          name: 'B-2100S04P-A110',
          designator: 'J?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'Ckmtw(灿科盟)',
          manufacturerId: 'B-2100S04P-A110',
          supplier: 'LCSC',
          supplierId: 'C124378',
          otherProperty: {
            'LCSC Part Name': '1x4P 间距:2.54mm 方针 直插',
            'Supplier Footprint': '插件,P=2.54mm',
            'JLCPCB Part Class': 'Extended Part',
          },
        },
      },
      'PROJ:R601_KNP1W_12R': {
        devName: 'R601_KNP3W_12R_C1771885',
        symCode: 'C1771885',
        fpCode: 'C479307', // V2.2.1 立式弯脚 P=5.08mm / PCB 兼容封装
        m3dCode: 'C1771885',
        desc: '12Ω/3W ±5% 绕线电阻 NKN3WSJR-73-12R (C1771885), 立式弯脚 P=5.08mm 安装',
        meta: {
          name: 'NKN3WSJR-73-12R-C1771885',
          designator: 'R?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'YAGEO(国巨)',
          manufacturerId: 'NKN3WSJR-73-12R',
          supplier: 'LCSC',
          supplierId: 'C1771885',
          otherProperty: {
            'LCSC Part Name': '绕线电阻 12Ω ±5% 3W',
            'Supplier Footprint': '插件,D5.3xL15.5mm',
            Value: '12Ω/3W',
            'JLCPCB Part Class': 'Extended Part',
          },
        },
      },
    };
    if (PROJ_CUSTOM_SPECS[c]) {
      const sp = PROJ_CUSTOM_SPECS[c];
      const projLib = await eda.lib_LibrariesList.getProjectLibraryUuid();
      let existing = await eda.lib_Device.search(sp.devName, projLib, undefined, undefined, 5, 1);
      if (!existing || !existing.some((x) => x.name === sp.devName)) {
        const rSym = await eda.lib_Device.getByLcscIds(sp.symCode, undefined, false);
        const dSym = Array.isArray(rSym) ? rSym[0] : rSym;
        const rFp = await eda.lib_Device.getByLcscIds(sp.fpCode, undefined, false);
        const dFp = Array.isArray(rFp) ? rFp[0] : rFp;
        let m3dBind = undefined;
        if (sp.m3dCode) {
          const r3d = await eda.lib_Device.getByLcscIds(sp.m3dCode, undefined, false);
          const d3d = Array.isArray(r3d) ? r3d[0] : r3d;
          if (d3d && d3d.model3DUuid) {
            m3dBind = { uuid: d3d.model3DUuid, libraryUuid: d3d.libraryUuid };
          }
        }
        const bindObj = {
          symbol: { uuid: dSym.symbolUuid, libraryUuid: dSym.libraryUuid },
          footprint: sp.sysFpUuid
            ? { uuid: sp.sysFpUuid, libraryUuid: dSym.libraryUuid }
            : { uuid: dFp.footprintUuid, libraryUuid: dFp.libraryUuid },
        };
        if (m3dBind) bindObj.model3D = m3dBind;
        await eda.lib_Device.create(projLib, sp.devName, [], bindObj, sp.desc, sp.meta);
      }
      DEV_CACHE[c] = { libraryUuid: projLib, name: sp.devName };
      continue;
    }
    if (c === 'PROJ:LM358DR_SINGLE') {
      const projLib = await eda.lib_LibrariesList.getProjectLibraryUuid();
      let existing = await eda.lib_Device.search('LM358DR2G_SINGLE', projLib, undefined, undefined, 5, 1);
      if (!existing || !existing.some((x) => x.name === 'LM358DR2G_SINGLE')) {
        const d329455 = await eda.lib_Device.getByLcscIds('C329455', undefined, false);
        const d7950 = await eda.lib_Device.getByLcscIds('C7950', undefined, false);
        const dev329 = Array.isArray(d329455) ? d329455[0] : d329455;
        const dev7950 = Array.isArray(d7950) ? d7950[0] : d7950;
        await eda.lib_Device.create(
          projLib,
          'LM358DR2G_SINGLE',
          [],
          {
            symbol: { uuid: dev329.symbolUuid, libraryUuid: dev329.libraryUuid },
            footprint: { uuid: dev7950.footprintUuid, libraryUuid: dev7950.libraryUuid },
            model3D: { uuid: dev7950.model3DUuid, libraryUuid: dev7950.libraryUuid },
          },
          '行业标准双路运算放大器 LM358DR2G SOIC-8 (Basic)',
          {
            name: 'LM358DR2G',
            designator: 'U?',
            addIntoBom: true,
            addIntoPcb: true,
            manufacturer: 'onsemi(安森美)',
            manufacturerId: 'LM358DR2G',
            supplier: 'LCSC',
            supplierId: 'C7950',
            otherProperty: {
              'LCSC Part Name': '通用双运放',
              'Supplier Footprint': 'SOIC-8',
              'JLCPCB Part Class': 'Basic Part',
            },
          }
        );
      }
      DEV_CACHE[c] = { libraryUuid: projLib, name: 'LM358DR2G_SINGLE' };
      continue;
    }
    if (c === 'PROJ:RS8652XK_SINGLE') {
      const projLib = await eda.lib_LibrariesList.getProjectLibraryUuid();
      let existing = await eda.lib_Device.search('RS8652XK_SINGLE', projLib, undefined, undefined, 5, 1);
      if (!existing || !existing.some((x) => x.name === 'RS8652XK_SINGLE')) {
        const d139 = await eda.lib_Device.getByLcscIds('C139363', undefined, false);
        const d537 = await eda.lib_Device.getByLcscIds('C5372649', undefined, false);
        const dev139 = Array.isArray(d139) ? d139[0] : d139;
        const dev537 = Array.isArray(d537) ? d537[0] : d537;
        await eda.lib_Device.create(
          projLib,
          'RS8652XK_SINGLE',
          [],
          {
            symbol: { uuid: dev139.symbolUuid, libraryUuid: dev139.libraryUuid },
            footprint: { uuid: dev537.footprintUuid, libraryUuid: dev537.libraryUuid },
            model3D: { uuid: dev537.model3DUuid, libraryUuid: dev537.libraryUuid },
          },
          '润石高压零漂移双运放 RS8652XK SOIC-8 (3.3~32V, Vos<=20uV)',
          {
            name: 'RS8652XK',
            designator: 'U?',
            addIntoBom: true,
            addIntoPcb: true,
            manufacturer: 'RUNIC(润石)',
            manufacturerId: 'RS8652XK',
            supplier: 'LCSC',
            supplierId: 'C5372649',
            otherProperty: {
              'LCSC Part Name': '高压高精度放大器RS8652',
              'Supplier Footprint': 'SOIC-8',
              'JLCPCB Part Class': 'Extended Part',
            },
          }
        );
      }
      DEV_CACHE[c] = { libraryUuid: projLib, name: 'RS8652XK_SINGLE' };
      continue;
    }
    const r = await eda.lib_Device.getByLcscIds(c);
    const dev = Array.isArray(r) ? r[0] : r;
    if (!dev) throw new Error('Missing LCSC device in library: ' + c);
    DEV_CACHE[c] = dev;
  }
  return DEV_CACHE;
}

function assertOk(res, label) {
  if (!res || !res.ok) {
    throw new Error(`${label} failed: ${JSON.stringify(res)}`);
  }
  return res.value;
}

async function clearPageSource(pageMeta) {
  if (pageMeta.pageUuid && eda.dmt_EditorControl?.closeDocument) {
    try { await eda.dmt_EditorControl.closeDocument(pageMeta.pageUuid); } catch (_) {}
    await sleep(300);
  }
  const idBase = {
    projectId: pageMeta.projectId,
    schematicName: pageMeta.schematicName,
    pageName: pageMeta.pageName,
  };
  for (let pass = 0; pass < 12; pass++) {
    const res = await eda.sch_Document.getElementsInRegion({
      projectId: pageMeta.projectId,
      schematicName: pageMeta.schematicName,
      pageName: pageMeta.pageName,
      region: { minX: -2000, minY: -2000, maxX: 4000, maxY: 4000 },
    });
    const items = assertOk(res, 'getElementsInRegion');
    const removable = items.filter((it) => !(it.type === 'Component' && (!it.designator || String(it.designator).trim() === '')));
    if (removable.length === 0) break;
    for (const it of removable) {
      if (it.type === 'NetLabel') {
        await eda.sch_SourcePrimitiveAttribute.removeNetLabel({ ...idBase, primitiveId: it.primitiveId });
      } else if (it.type === 'Wire') {
        await eda.sch_SourcePrimitiveWire.remove({ ...idBase, primitiveId: it.primitiveId });
      } else if (it.type === 'Text') {
        await eda.sch_SourcePrimitiveText.remove({ ...idBase, primitiveId: it.primitiveId });
      } else if (it.type === 'NetFlag') {
        await eda.sch_SourcePrimitiveComponent.removeNetFlag({ ...idBase, primitiveId: it.primitiveId });
      } else if (it.type === 'Component') {
        await eda.sch_SourcePrimitiveComponent.remove({ ...idBase, primitiveId: it.primitiveId, withWires: false });
      }
    }
    await eda.sch_SourceDocument.waitForPersistReady({ projectId: pageMeta.projectId, timeoutMs: 15000 });
    await sleep(300);
  }
}

async function getCompPins(pageMeta, primitiveId) {
  const res = await eda.sch_SourcePin.getGeometry({
    projectId: pageMeta.projectId,
    schematicName: pageMeta.schematicName,
    pageName: pageMeta.pageName,
    primitiveId,
  });
  const pins = assertOk(res, 'getGeometry:' + primitiveId);
  const byNum = {};
  for (const p of pins) {
    const num = String(p.pinNumber);
    byNum[num] = {
      pinId: p.pinId,
      num,
      name: String(p.pinName),
      x: r3(p.x),
      y: r3(p.y),
      side: p.side,
      length: p.length,
      bodyBBox: p.bodyBBox,
    };
  }
  return { pins, byNum };
}

async function placeComp(pageMeta, code, x, y, opts = {}) {
  const dev = DEV_CACHE[code];
  if (!dev) throw new Error('Device not preloaded: ' + code);
  const rot = opts.rot || 0;
  const mirror = Boolean(opts.mirror);
  const addPayload = {
    projectId: pageMeta.projectId,
    schematicName: pageMeta.schematicName,
    pageName: pageMeta.pageName,
    libraryUuid: dev.libraryUuid,
    name: dev.name,
    x: r3(x),
    y: r3(y),
    designator: opts.designator,
    rotation: rot,
    mirror,
  };
  if (opts.subPartName !== undefined) addPayload.subPartName = opts.subPartName;
  if (opts.properties !== undefined) addPayload.properties = opts.properties;

  const res = await eda.sch_SourcePrimitiveComponent.add(addPayload);
  const val = assertOk(res, `add:${opts.designator || code}`);
  const id = val.primitiveId;
  const { pins, byNum } = await getCompPins(pageMeta, id);
  return { id, code, designator: val.designator || opts.designator, rot, mirror, pins, byNum };
}

async function placeVertical(pageMeta, code, x, y, topPinNum, opts = {}) {
  const key = `V:${code}:${opts.subPartName || ''}:${topPinNum}:${Boolean(opts.mirror)}`;
  let curRot = VERT_ROT_CACHE[key] !== undefined ? VERT_ROT_CACHE[key] : (opts.rot !== undefined ? opts.rot : 90);
  let obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: curRot });
  const tKey = String(topPinNum);
  let nums = Object.keys(obj.byNum);
  if (nums.length >= 2 && obj.byNum[tKey]) {
    let tPin = obj.byNum[tKey];
    let other = nums.map((k) => obj.byNum[k]).find((p) => p.num !== tKey);
    if (other && Math.abs(tPin.y - other.y) < 1) {
      curRot = (curRot + 90) % 360;
      await eda.sch_SourcePrimitiveComponent.remove({
        projectId: pageMeta.projectId, schematicName: pageMeta.schematicName, pageName: pageMeta.pageName,
        primitiveId: obj.id, withWires: false,
      });
      obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: curRot });
      tPin = obj.byNum[tKey];
      other = Object.keys(obj.byNum).map((k) => obj.byNum[k]).find((p) => p.num !== tKey);
    }
    if (other && tPin.y < other.y - 1e-3) {
      curRot = (curRot + 180) % 360;
      await eda.sch_SourcePrimitiveComponent.remove({
        projectId: pageMeta.projectId, schematicName: pageMeta.schematicName, pageName: pageMeta.pageName,
        primitiveId: obj.id, withWires: false,
      });
      obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: curRot });
    }
    VERT_ROT_CACHE[key] = curRot;
  }
  return obj;
}

async function placeHoriz(pageMeta, code, x, y, leftPinNum, opts = {}) {
  const key = `H:${code}:${opts.subPartName || ''}:${leftPinNum}:${Boolean(opts.mirror)}`;
  let curRot = VERT_ROT_CACHE[key] !== undefined ? VERT_ROT_CACHE[key] : (opts.rot !== undefined ? opts.rot : 0);
  let obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: curRot });
  const lKey = String(leftPinNum);
  let nums = Object.keys(obj.byNum);
  if (nums.length >= 2 && obj.byNum[lKey]) {
    let lPin = obj.byNum[lKey];
    let other = nums.map((k) => obj.byNum[k]).find((p) => p.num !== lKey);
    if (other && Math.abs(lPin.x - other.x) < 1) {
      curRot = (curRot + 90) % 360;
      await eda.sch_SourcePrimitiveComponent.remove({
        projectId: pageMeta.projectId, schematicName: pageMeta.schematicName, pageName: pageMeta.pageName,
        primitiveId: obj.id, withWires: false,
      });
      obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: curRot });
      lPin = obj.byNum[lKey];
      other = Object.keys(obj.byNum).map((k) => obj.byNum[k]).find((p) => p.num !== lKey);
    }
    if (other && lPin.x > other.x + 1e-3) {
      curRot = (curRot + 180) % 360;
      await eda.sch_SourcePrimitiveComponent.remove({
        projectId: pageMeta.projectId, schematicName: pageMeta.schematicName, pageName: pageMeta.pageName,
        primitiveId: obj.id, withWires: false,
      });
      obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: curRot });
    }
    VERT_ROT_CACHE[key] = curRot;
  }
  return obj;
}

async function placeNetFlag(pageMeta, type, net, x, y, rot = 0) {
  assertValidNetDomain(net);
  const res = await eda.sch_SourcePrimitiveComponent.addNetFlag({
    projectId: pageMeta.projectId,
    schematicName: pageMeta.schematicName,
    pageName: pageMeta.pageName,
    type,
    net,
    x: r3(x),
    y: r3(y),
    rotation: rot,
    mirror: false,
  });
  const val = assertOk(res, `addNetFlag:${net}`);
  let px = r3(x);
  let py = r3(y);
  try {
    const pg = await eda.sch_SourcePin.getGeometry({
      projectId: pageMeta.projectId,
      schematicName: pageMeta.schematicName,
      pageName: pageMeta.pageName,
      primitiveId: val.primitiveId,
    });
    if (pg && pg.ok && pg.value && pg.value.length > 0) {
      px = r3(pg.value[0].x);
      py = r3(pg.value[0].y);
    }
  } catch (_) {}
  return { id: val.primitiveId, net, x: px, y: py };
}

async function markNoConnect(pageMeta, compObj, pinNumbers) {
  for (const num of pinNumbers) {
    const p = compObj.byNum[String(num)];
    if (!p) throw new Error(`Pin ${num} not found on ${compObj.designator}`);
    const res = await eda.sch_SourcePin.setNoConnect({
      projectId: pageMeta.projectId,
      schematicName: pageMeta.schematicName,
      pageName: pageMeta.pageName,
      primitiveId: compObj.id,
      pinId: p.pinId,
      noConnect: true,
    });
    assertOk(res, `setNoConnect:${compObj.designator}.${num}`);
  }
}

async function addNetLabel(pageMeta, x, y, net, rotation = 0) {
  assertValidNetDomain(net);
  const res = await eda.sch_SourcePrimitiveAttribute.addNetLabel({
    projectId: pageMeta.projectId,
    schematicName: pageMeta.schematicName,
    pageName: pageMeta.pageName,
    net,
    x: r3(x),
    y: r3(y),
    rotation,
    mirror: false,
  });
  return assertOk(res, `addNetLabel:${net}`);
}

async function addText(pageMeta, x, y, text, rotation = 0) {
  const res = await eda.sch_SourcePrimitiveText.add({
    projectId: pageMeta.projectId,
    schematicName: pageMeta.schematicName,
    pageName: pageMeta.pageName,
    text,
    x: r3(x),
    y: r3(y),
    rotation,
  });
  return assertOk(res, 'addText');
}

class WireBuilder {
  constructor() {
    this.segs = [];   // { net, horiz, fixed, a, b }
    this.pts = [];    // { net, x, y }
    this.flags = [];  // { net, x, y }
    this.labels = []; // { net, x, y, rot }
  }

  label(net, x, y, rot = 0) {
    assertValidNetDomain(net);
    this.labels.push({ net, x: r3(x), y: r3(y), rot });
  }

  pt(net, x, y) {
    assertValidNetDomain(net);
    this.pts.push({ net, x: r3(x), y: r3(y) });
  }

  pin(net, pinObj) {
    this.pt(net, pinObj.x, pinObj.y);
  }

  flagPt(fl) {
    this.flags.push({ net: fl.net, x: r3(fl.x), y: r3(fl.y) });
    this.pt(fl.net, fl.x, fl.y);
  }

  seg(net, x1, y1, x2, y2) {
    assertValidNetDomain(net);
    const ax = r3(x1), ay = r3(y1), bx = r3(x2), by = r3(y2);
    if (Math.abs(ax - bx) < 1e-3 && Math.abs(ay - by) < 1e-3) return;
    if (Math.abs(ay - by) < 1e-3) {
      this.segs.push({ net, horiz: true, fixed: r3((ay + by) / 2), a: Math.min(ax, bx), b: Math.max(ax, bx) });
    } else if (Math.abs(ax - bx) < 1e-3) {
      this.segs.push({ net, horiz: false, fixed: r3((ax + bx) / 2), a: Math.min(ay, by), b: Math.max(ay, by) });
    } else {
      throw new Error(`Non-orthogonal seg on net ${net}: (${ax},${ay})->(${bx},${by})`);
    }
  }

  orth(net, x1, y1, x2, y2, horizontalFirst = true) {
    assertValidNetDomain(net);
    const ax = r3(x1), ay = r3(y1), bx = r3(x2), by = r3(y2);
    if (Math.abs(ax - bx) < 1e-3 || Math.abs(ay - by) < 1e-3) {
      this.seg(net, ax, ay, bx, by);
      return;
    }
    if (horizontalFirst) {
      this.seg(net, ax, ay, bx, ay);
      this.seg(net, bx, ay, bx, by);
    } else {
      this.seg(net, ax, ay, ax, by);
      this.seg(net, ax, by, bx, by);
    }
  }

  poly(net, pts) {
    for (let i = 0; i < pts.length - 1; i++) {
      this.orth(net, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], true);
    }
  }

  connectPins(net, pinA, pinB, horizFirst = true, addMidLabel = false) {
    this.pin(net, pinA);
    this.pin(net, pinB);
    this.orth(net, pinA.x, pinA.y, pinB.x, pinB.y, horizFirst);
    if (addMidLabel) {
      const snap5 = (v) => Math.round(v / 5) * 5;
      if (Math.abs(pinA.y - pinB.y) < 1e-3) {
        this.label(net, snap5((pinA.x + pinB.x) / 2), pinA.y, 0);
      } else if (Math.abs(pinA.x - pinB.x) < 1e-3) {
        this.label(net, pinA.x, snap5((pinA.y + pinB.y) / 2), 0);
      } else if (horizFirst) {
        this.label(net, snap5((pinA.x + pinB.x) / 2), pinA.y, 0);
      } else {
        this.label(net, pinA.x, snap5((pinA.y + pinB.y) / 2), 0);
      }
    }
  }

  async tiePinToFlag(pageMeta, pinObj, type, net, dx, dy, rot = 0, horizFirst = true) {
    const fl = await placeNetFlag(pageMeta, type, net, pinObj.x + dx, pinObj.y + dy, rot);
    this.pin(net, pinObj);
    this.flagPt(fl);
    this.orth(net, pinObj.x, pinObj.y, fl.x, fl.y, horizFirst);
    return fl;
  }

  async tieOutwardLabel(pageMeta, pinObj, net, stubLen = 45, forceSide = null) {
    const side = forceSide || pinObj.side;
    let ex = pinObj.x;
    let ey = pinObj.y;
    if (side === 'left') ex -= stubLen;
    else if (side === 'right') ex += stubLen;
    else if (side === 'top' || side === 'up') ey += stubLen;
    else if (side === 'bottom' || side === 'down') ey -= stubLen;
    else throw new Error(`Unknown pin side '${side}' on pin ${pinObj.num}`);
    this.pin(net, pinObj);
    this.pt(net, ex, ey);
    this.seg(net, pinObj.x, pinObj.y, ex, ey);
    const snap5 = (v) => Math.round(v / 5) * 5;
    const lx = Math.abs(pinObj.x - ex) > 1 ? snap5((pinObj.x + ex) / 2) : pinObj.x;
    const ly = Math.abs(pinObj.y - ey) > 1 ? snap5((pinObj.y + ey) / 2) : pinObj.y;
    this.label(net, r3(lx), r3(ly), 0);
  }

  _mergePerNet() {
    const byNet = new Map();
    for (const s of this.segs) {
      if (!byNet.has(s.net)) byNet.set(s.net, []);
      byNet.get(s.net).push({ ...s });
    }
    const merged = [];
    for (const [net, list] of byNet.entries()) {
      for (const horiz of [true, false]) {
        const group = list.filter((s) => s.horiz === horiz).sort((u, v) => u.fixed - v.fixed || u.a - v.a);
        const lines = [];
        for (const s of group) {
          let matched = false;
          for (const L of lines) {
            if (Math.abs(L.fixed - s.fixed) < TOL) {
              L.intervals.push([s.a, s.b]);
              matched = true;
              break;
            }
          }
          if (!matched) lines.push({ fixed: s.fixed, intervals: [[s.a, s.b]] });
        }
        for (const L of lines) {
          L.intervals.sort((u, v) => u[0] - v[0]);
          const out = [];
          for (const [a, b] of L.intervals) {
            if (out.length === 0 || a > out[out.length - 1][1] + TOL) {
              out.push([a, b]);
            } else {
              out[out.length - 1][1] = Math.max(out[out.length - 1][1], b);
            }
          }
          for (const [a, b] of out) {
            if (b - a >= 1e-3) merged.push({ net, horiz, fixed: L.fixed, a, b });
          }
        }
      }
    }
    return merged;
  }

  _validateNoCrossNetTouches(merged) {
    for (let i = 0; i < merged.length; i++) {
      const s1 = merged[i];
      for (let j = i + 1; j < merged.length; j++) {
        const s2 = merged[j];
        if (s1.net === s2.net) continue;
        if (s1.horiz === s2.horiz) {
          if (Math.abs(s1.fixed - s2.fixed) < TOL && Math.max(s1.a, s2.a) <= Math.min(s1.b, s2.b) + TOL) {
            throw new Error(`Cross-net collinear touch: ${s1.net} & ${s2.net} @ fixed=${s1.fixed} [${Math.max(s1.a, s2.a)},${Math.min(s1.b, s2.b)}]`);
          }
        } else {
          const H = s1.horiz ? s1 : s2;
          const V = s1.horiz ? s2 : s1;
          const ix = V.fixed;
          const iy = H.fixed;
          const onH = ix >= H.a - TOL && ix <= H.b + TOL;
          const onV = iy >= V.a - TOL && iy <= V.b + TOL;
          if (onH && onV) {
            const isHEnd = Math.abs(ix - H.a) < TOL || Math.abs(ix - H.b) < TOL;
            const isVEnd = Math.abs(iy - V.a) < TOL || Math.abs(iy - V.b) < TOL;
            if (isHEnd || isVEnd) {
              throw new Error(`Cross-net T/endpoint touch: ${H.net} & ${V.net} @ (${ix},${iy})`);
            }
          }
        }
      }
    }
    for (const p of this.pts) {
      for (const s of merged) {
        if (s.net === p.net) continue;
        const hit = s.horiz
          ? Math.abs(p.y - s.fixed) < TOL && p.x >= s.a - TOL && p.x <= s.b + TOL
          : Math.abs(p.x - s.fixed) < TOL && p.y >= s.a - TOL && p.y <= s.b + TOL;
        if (hit) {
          throw new Error(`Cross-net pin/pt hit segment: pt(${p.net}) @ (${p.x},${p.y}) hits seg(${s.net})`);
        }
      }
    }
  }

  _buildSplitSegmentsWithNet(merged) {
    const ptsByNet = new Map();
    const addSplitPt = (net, x, y) => {
      if (!ptsByNet.has(net)) ptsByNet.set(net, []);
      ptsByNet.get(net).push({ x, y });
    };
    for (const s of merged) {
      if (s.horiz) {
        addSplitPt(s.net, s.a, s.fixed);
        addSplitPt(s.net, s.b, s.fixed);
      } else {
        addSplitPt(s.net, s.fixed, s.a);
        addSplitPt(s.net, s.fixed, s.b);
      }
    }
    for (const p of this.pts) addSplitPt(p.net, p.x, p.y);
    for (let i = 0; i < merged.length; i++) {
      const s1 = merged[i];
      for (let j = i + 1; j < merged.length; j++) {
        const s2 = merged[j];
        if (s1.net !== s2.net || s1.horiz === s2.horiz) continue;
        const H = s1.horiz ? s1 : s2;
        const V = s1.horiz ? s2 : s1;
        if (V.fixed >= H.a - TOL && V.fixed <= H.b + TOL && H.fixed >= V.a - TOL && H.fixed <= V.b + TOL) {
          addSplitPt(s1.net, V.fixed, H.fixed);
        }
      }
    }

    const outLines = [];
    for (const s of merged) {
      const cuts = [s.a, s.b];
      for (const pt of ptsByNet.get(s.net) || []) {
        if (s.horiz) {
          if (Math.abs(pt.y - s.fixed) < TOL && pt.x > s.a + TOL && pt.x < s.b - TOL) {
            cuts.push(pt.x);
          }
        } else {
          if (Math.abs(pt.x - s.fixed) < TOL && pt.y > s.a + TOL && pt.y < s.b - TOL) {
            cuts.push(pt.y);
          }
        }
      }
      cuts.sort((u, v) => u - v);
      const uniq = [cuts[0]];
      for (let k = 1; k < cuts.length; k++) {
        if (cuts[k] - uniq[uniq.length - 1] >= TOL) uniq.push(cuts[k]);
        else uniq[uniq.length - 1] = cuts[k];
      }
      if (uniq[uniq.length - 1] < s.b - 1e-3) uniq.push(s.b);
      for (let k = 0; k < uniq.length - 1; k++) {
        const u = r3(uniq[k]), v = r3(uniq[k + 1]);
        if (v - u < 1e-3) continue;
        if (s.horiz) outLines.push({ net: s.net, seg: [u, s.fixed, v, s.fixed] });
        else outLines.push({ net: s.net, seg: [s.fixed, u, s.fixed, v] });
      }
    }
    return outLines;
  }

  _buildConnectedPolylines(linesWithNet) {
    const keyPt = (net, x, y) => `${net}::${r3(x)},${r3(y)}`;
    const adj = new Map();
    const edges = [];
    const addAdj = (k, eIdx) => {
      if (!adj.has(k)) adj.set(k, []);
      adj.get(k).push(eIdx);
    };
    for (let i = 0; i < linesWithNet.length; i++) {
      const { net, seg: [x1, y1, x2, y2] } = linesWithNet[i];
      const k1 = keyPt(net, x1, y1);
      const k2 = keyPt(net, x2, y2);
      edges.push({ net, seg: [r3(x1), r3(y1), r3(x2), r3(y2)], k1, k2 });
      addAdj(k1, i);
      addAdj(k2, i);
    }

    const edgeVisited = new Array(edges.length).fill(false);
    const islands = [];

    for (let i = 0; i < edges.length; i++) {
      if (edgeVisited[i]) continue;
      const net = edges[i].net;
      const compEdgeIdxs = [];
      const compVerts = new Set();
      const q = [edges[i].k1, edges[i].k2];
      const seenVerts = new Set(q);
      while (q.length > 0) {
        const vk = q.shift();
        compVerts.add(vk);
        for (const ei of adj.get(vk) || []) {
          if (!edgeVisited[ei]) {
            edgeVisited[ei] = true;
            compEdgeIdxs.push(ei);
            const e = edges[ei];
            if (!seenVerts.has(e.k1)) { seenVerts.add(e.k1); q.push(e.k1); }
            if (!seenVerts.has(e.k2)) { seenVerts.add(e.k2); q.push(e.k2); }
          }
        }
      }

      const deg = new Map();
      const compSet = new Set(compEdgeIdxs);
      for (const vk of compVerts) {
        deg.set(vk, (adj.get(vk) || []).filter((ei) => compSet.has(ei)).length);
      }
      let startKey = edges[i].k1;
      for (const vk of compVerts) {
        if (deg.get(vk) === 1) { startKey = vk; break; }
      }

      const ptOfKey = (k) => {
        const raw = k.split('::')[1];
        const [xs, ys] = raw.split(',');
        return [Number(xs), Number(ys)];
      };

      const walk = [ptOfKey(startKey)];
      const localEdgeUsed = new Set();

      const dfs = (uk) => {
        const inc = (adj.get(uk) || []).filter((ei) => compSet.has(ei) && !localEdgeUsed.has(ei));
        for (let idx = 0; idx < inc.length; idx++) {
          const ei = inc[idx];
          if (localEdgeUsed.has(ei)) continue;
          localEdgeUsed.add(ei);
          const e = edges[ei];
          const vk = e.k1 === uk ? e.k2 : e.k1;
          walk.push(ptOfKey(vk));
          dfs(vk);
          const last = walk[walk.length - 1];
          const uPt = ptOfKey(uk);
          if (last[0] !== uPt[0] || last[1] !== uPt[1]) {
            walk.push(uPt);
          }
        }
      };

      dfs(startKey);
      const isSimpleChain = Array.from(deg.values()).every((d) => d <= 2) && Array.from(deg.values()).some((d) => d === 1);
      let poly = walk;
      if (isSimpleChain) {
        const chain = [ptOfKey(startKey)];
        const used2 = new Set();
        let cur = startKey;
        while (true) {
          const nextEi = (adj.get(cur) || []).find((ei) => compSet.has(ei) && !used2.has(ei));
          if (nextEi === undefined) break;
          used2.add(nextEi);
          const e = edges[nextEi];
          cur = e.k1 === cur ? e.k2 : e.k1;
          chain.push(ptOfKey(cur));
        }
        poly = chain;
      }

      islands.push({
        net,
        poly,
        segs: compEdgeIdxs.map((ei) => edges[ei].seg),
      });
    }
    return islands;
  }

  _ptHitsSegs(px, py, segs) {
    for (const [x1, y1, x2, y2] of segs) {
      if (Math.abs(y1 - y2) < TOL) {
        if (Math.abs(py - y1) < TOL + 0.5 && px >= Math.min(x1, x2) - TOL && px <= Math.max(x1, x2) + TOL) return true;
      } else {
        if (Math.abs(px - x1) < TOL + 0.5 && py >= Math.min(y1, y2) - TOL && py <= Math.max(y1, y2) + TOL) return true;
      }
    }
    return false;
  }

  async flush(pageMeta) {
    const merged = this._mergePerNet();
    this._validateNoCrossNetTouches(merged);
    const linesWithNet = this._buildSplitSegmentsWithNet(merged);
    const islands = this._buildConnectedPolylines(linesWithNet);

    // Ensure every wire island has at least one NetFlag or NetLabel so 0 '$' unnamed nets ever appear!
    let autoLabelsAdded = 0;
    for (const isl of islands) {
      const hasFlag = this.flags.some((f) => f.net === isl.net && this._ptHitsSegs(f.x, f.y, isl.segs));
      const hasLabel = this.labels.some((lb) => lb.net === isl.net && this._ptHitsSegs(lb.x, lb.y, isl.segs));
      if (!hasFlag && !hasLabel) {
        // Pick the longest segment (preferring horizontal) and place a NetLabel at its midpoint
        let best = isl.segs[0];
        let bestScore = -1;
        for (const sg of isl.segs) {
          const len = Math.hypot(sg[2] - sg[0], sg[3] - sg[1]);
          const horizBonus = Math.abs(sg[1] - sg[3]) < TOL ? 10 : 0;
          if (len + horizBonus > bestScore) {
            bestScore = len + horizBonus;
            best = sg;
          }
        }
        const snap5 = (v) => Math.round(v / 5) * 5;
        const isHoriz = Math.abs(best[1] - best[3]) < TOL;
        const mx = isHoriz ? snap5((best[0] + best[2]) / 2) : r3(best[0]);
        const my = isHoriz ? r3(best[1]) : snap5((best[1] + best[3]) / 2);
        const rot = isHoriz ? 0 : 90;
        this.labels.push({ net: isl.net, x: mx, y: my, rot });
        autoLabelsAdded++;
      }
    }

    for (const isl of islands) {
      const res = await eda.sch_SourcePrimitiveWire.add({
        projectId: pageMeta.projectId,
        schematicName: pageMeta.schematicName,
        pageName: pageMeta.pageName,
        line: isl.poly,
      });
      assertOk(res, `wire.add:${isl.net}:pts=${isl.poly.length}`);
    }
    for (const lb of this.labels) {
      await addNetLabel(pageMeta, lb.x, lb.y, lb.net, lb.rot);
    }
    return {
      mergedCount: merged.length,
      splitSegments: linesWithNet.length,
      wireIslands: islands.length,
      labels: this.labels.length,
      autoLabelsAdded,
    };
  }
}

// Sheet 4/4: P4_Aux_Fan_Ctrl (Designators 600-799, v2.2.1)
//   - Primary 15.84V Non-Isolated Buck: U601 (LNK305DN-TL C567590) + L601 (CDRH127 1mH Isat=860mA C2998766) + R602=18k + R603=2.2k + R604=4.7k(C17673)
//   - Secondary Isolated 12V Module: PS601 (LD05-23B12R2 C911412) + F601 (C178772, 1A/300VAC) + R601 (C1771885, 12Ω/3W) + TVS601 (SMBJ15A C357961)
//   - K101 Relay Delay: C610=10uF/25V(C15850), R612/R613=2x220R 1206(C17957 -> 12.13V coil)
//   - v2.2.1 Buck Fan Controller (VIN=VOUT_31V5): U702=XL1509-ADJE1(C74192) + C704=10uF/50V(C13585) + L701=47uH(C36414) + D701=SS36(C16015) + C705=100uF/25V(C2858382)
//     + R709=68k(C17801)/R710=10k(C17414)/R715=47k(C17713)/R716=5.1k(C27834) Hard-Clamped <=12.0V + R713=10k(C17414)
const PAGE_META = {
  projectId: 'ac5ac2ddc95f7acb55cd30bc8da5ff1c73b3dad4c5d051d6f4fd869897336ed2',
  schematicName: 'Schematic2',
  pageName: 'P4_Aux_Fan_Ctrl',
  pageUuid: '09f9e997a75aec3f',
};

const CODES_P4 = [
  'C567590', 'C2998766', 'C911412', 'C178772', 'PROJ:R601_KNP1W_12R', 'C357961', 'C7428234',
  'C81598', 'C19077414', 'C20526', 'C8545', 'C44589', 'C51904464', 'PROJ:LM358DR_SINGLE',
  'C74192', 'C36414', 'C16015', 'C13585', 'C2858382', 'C8598', 'C479760', 'C2297', 'C84256',
  'PROJ:J701_HDR_2P', 'PROJ:J702_HDR_4P',
  'C149504', 'C49678', 'C15850', 'C107146', 'C17414', 'C17673', 'C17394', 'C27834',
  'C17957', 'C17506', 'C17633', 'C17713', 'C17801', 'C17560', 'C17621', 'C17629',
  'C17520', 'C17604',
];

await loadDevices(CODES_P4);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 90, 1120, 'SHEET 4/4: P4_Aux_Fan_Ctrl (v2.2.1) | LNK305DN 15.84V初级源 + LD05-23B12R2次级12V + XL1509 Buck风扇(VIN=VOUT_31V5)');
await addText(PAGE_META, 90, 1090, 'v2.2.1终审修订：U702/C704/C708改由VOUT_31V5供电彻底卸荷PS601；C704=10uF/50V+D701=SS36(60V)；R709=68k/R710=10k/R715=47k/R716=5.1k全工况<=12.0V；R713=10k,R604=4.7k。');

// =========================================================================
// BLOCK 1 (Upper-Left, x=105..805, y=585..1030):
//   Relay Delay Driver (Q601=2N7002) + Primary 15.84V Buck (U601=LNK305DN + L601=1mH 860mA)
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

// --- Sub-block 1A (x=115..345): ~150ms Relay Delay Driver (R610=33k, C610=10uF/25V, R612||R613=2x220R) ---
await addText(PAGE_META, 105, 1035, '初级继电器延时(2N7002+33k/10uF, R612||R613=2x220R->12.13V) + LNK305DN 15.84V Buck(Isat=860mA)');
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

// 2x 220R 1206 (R612 || R613 = 110R) dropping 15.84V -> 12.13V K101 Coil + C611 + Freewheeling D604
const R612 = await placeVertical(PAGE_META, 'C17957', 180, 930, '1', { designator: 'R612' }); // 220R 1206
const R613 = await placeVertical(PAGE_META, 'C17957', 225, 930, '1', { designator: 'R613' }); // 220R 1206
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

// --- Sub-block 1B (x=370..500): VCC_PRI_15V Output Filter C601 (100uF/25V), C604 (100nF), ZD601 (18V), Preload R604 (4.7k C17673 -> 53mW) ---
const C601 = await placeVertical(PAGE_META, 'C44589', 370, 865, '1', { designator: 'C601' });
const C604 = await placeVertical(PAGE_META, 'C49678', 410, 865, '1', { designator: 'C604' });
const ZD601 = await placeVertical(PAGE_META, 'C19077414', 450, 865, '1', { designator: 'ZD601' });
const R604 = await placeVertical(PAGE_META, 'C17673', 490, 865, '1', { designator: 'R604' });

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

// --- Sub-block 1C (x=520..785): PI LNK305DN-TL (U601) High-Side Buck -> 15.84V VCC_PRI_15V ---
const U601 = await placeComp(PAGE_META, 'C567590', 685, 685, { rot: 0, designator: 'U601' });
await wb.tiePinToFlag(PAGE_META, U601.byNum['4'], 'Power', 'V_PFC_400V', -55, 0, 0, true);

// Freewheeling Diode D601 (ES1J: 1=K top -> LNK_SW_NODE, 2=A bot -> PGND) at (745, 645)
const D601 = await placeVertical(PAGE_META, 'C7428234', 745, 645, '1', { designator: 'D601' });
wb.connectPins('PGND', D601.byNum['2'], { x: 745, y: Y_PRI_GND }, false);

// Buck Inductor L601 (Sumida CDRH127/LDNP-102MC C2998766: 1mH, Isat=860mA) at (765, 815)
const L601 = await placeHoriz(PAGE_META, 'C2998766', 765, 815, '1', { designator: 'L601' });
wb.pin('VCC_PRI_15V', L601.byNum['2']);
wb.poly('VCC_PRI_15V', [[L601.byNum['2'].x, L601.byNum['2'].y], [785, L601.byNum['2'].y], [785, Y_PRI_15V]]);

// Feedback Diode D602 (ES1J: 2=A right -> VCC_PRI_15V, 1=K left -> LNK_FB_SUP) at (665, 920)
const D602 = await placeHoriz(PAGE_META, 'C7428234', 665, 920, '1', { designator: 'D602' });
wb.pin('VCC_PRI_15V', D602.byNum['2']);
wb.poly('VCC_PRI_15V', [[D602.byNum['2'].x, 920], [725, 920], [725, Y_PRI_15V]]);

// Sample Cap C605 (10uF/25V), Upper FB R602 (18k C17506 -> 15.84V), Lower FB R603 (2.2k), BP Cap C603 (100nF)
const C605 = await placeVertical(PAGE_META, 'C15850', 610, 845, '1', { designator: 'C605' });
const R602 = await placeVertical(PAGE_META, 'C17506', 565, 880, '1', { designator: 'R602' }); // 18k
const R603 = await placeVertical(PAGE_META, 'C17520', 565, 800, '1', { designator: 'R603' }); // 2.2k
const C603 = await placeVertical(PAGE_META, 'C49678', 525, 795, '1', { designator: 'C603' });

wb.pin('LNK_FB_SUP', D602.byNum['1']);
wb.pin('LNK_FB_SUP', C605.byNum['1']);
wb.pin('LNK_FB_SUP', R602.byNum['1']);
wb.poly('LNK_FB_SUP', [[D602.byNum['1'].x, 920], [565, 920], [565, R602.byNum['1'].y]]);
wb.seg('LNK_FB_SUP', 610, C605.byNum['1'].y, 610, 920);
wb.label('LNK_FB_SUP', 590, 920, 0);

wb.pin('LNK_FB_PRI', R602.byNum['2']);
wb.pin('LNK_FB_PRI', R603.byNum['1']);
wb.pin('LNK_FB_PRI', U601.byNum['2']);
wb.seg('LNK_FB_PRI', 565, R603.byNum['1'].y, 565, R602.byNum['2'].y);
wb.poly('LNK_FB_PRI', [[565, 840], [590, 840], [590, U601.byNum['2'].y], [U601.byNum['2'].x, U601.byNum['2'].y]]);
wb.label('LNK_FB_PRI', 590, 805, 90);

wb.pin('LNK_BP', C603.byNum['1']);
wb.pin('LNK_BP', U601.byNum['1']);
wb.poly('LNK_BP', [[525, C603.byNum['1'].y], [505, C603.byNum['1'].y], [505, U601.byNum['1'].y], [U601.byNum['1'].x, U601.byNum['1'].y]]);
wb.label('LNK_BP', 505, 750, 90);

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
//   Secondary Isolated 12.0V Module PS601 (LD05-23B12R2 C911412) + F601 (C178772) + R601 (C1771885) + TVS601 (SMBJ15A)
// =========================================================================
await addText(PAGE_META, 830, 1035, '次级隔离 AUX_SEC_12V: 金升阳 LD05-23B12R2 (4000VAC) + F601(C178772 1A/300V) + R601(C1771885 12Ω/3W) + TVS601(SMBJ15A C357961)');
const Y_SEC_12V = 965;
const Y_SEC_GND = 590;

wb.seg('SGND', 1050, Y_SEC_GND, 1445, Y_SEC_GND);
const sgAux12 = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 1200, 560, 0);
wb.flagPt(sgAux12);
wb.orth('SGND', 1200, Y_SEC_GND, sgAux12.x, sgAux12.y, false);

const PS601 = await placeComp(PAGE_META, 'C911412', 1000, 835, { rot: 0, designator: 'PS601' });

const F601 = await placeHoriz(PAGE_META, 'C178772', 870, 780, '1', { designator: 'F601' });
const R601 = await placeHoriz(PAGE_META, 'PROJ:R601_KNP1W_12R', 935, 780, '1', { designator: 'R601' });
await wb.tieOutwardLabel(PAGE_META, F601.byNum['1'], 'AC_L_FUSED', 40, 'left');
wb.connectPins('AC_AUX_FUSED', F601.byNum['2'], R601.byNum['1'], true, true);
wb.pin('AC_AUX_LIM', R601.byNum['2']);
wb.pin('AC_AUX_LIM', PS601.byNum['2']);
wb.poly('AC_AUX_LIM', [[R601.byNum['2'].x, R601.byNum['2'].y], [960, R601.byNum['2'].y], [960, PS601.byNum['2'].y], [PS601.byNum['2'].x, PS601.byNum['2'].y]]);
wb.label('AC_AUX_LIM', 960, 800, 90);
await wb.tieOutwardLabel(PAGE_META, PS601.byNum['1'], 'AC_N_IN', 55, 'left');

wb.pin('AUX_SEC_12V', PS601.byNum['5']);
wb.poly('AUX_SEC_12V', [[PS601.byNum['5'].x, PS601.byNum['5'].y], [1060, PS601.byNum['5'].y], [1060, Y_SEC_12V], [1445, Y_SEC_12V]]);
const pfSec12 = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 1200, 1000, 0);
wb.flagPt(pfSec12);
wb.orth('AUX_SEC_12V', 1200, Y_SEC_12V, pfSec12.x, pfSec12.y, false);

wb.pin('SGND', PS601.byNum['4']);
wb.poly('SGND', [[PS601.byNum['4'].x, PS601.byNum['4'].y], [1050, PS601.byNum['4'].y], [1050, Y_SEC_GND]]);

// Protection TVS601 (SMBJ15A C357961: Vc=24.4V << 32V!) + Filter Caps + Bleeder R609
for (const [des, code, xC] of [
  ['TVS601', 'C357961', 1105],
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
// BLOCK 3 (Lower-Left & Center, x=110..1175, y=145..525):
//   v2.2 150kHz Buck Fan Controller (XL1509-ADJE1) + Zero-RPM Schmitt (U701A) + Decoupled NTC Open-Wire Failsafe (U701B+Q703+D702/D703)
// =========================================================================
await addText(PAGE_META, 105, 550, 'v2.2.1 XL1509-ADJE1 150kHz Buck 静音风扇调速 (VIN=VOUT_31V5, 46℃ 6.57V->95℃ 10.30V; NTC断线11.26V/短路11.62V; 卸荷PS601)');
const Y_FAN_12V = 505;
const Y_FAN_GND = 150;

wb.seg('AUX_SEC_12V', 120, Y_FAN_12V, 500, Y_FAN_12V);
const pfFan12 = await placeNetFlag(PAGE_META, 'Power', 'AUX_SEC_12V', 350, 530, 0);
wb.flagPt(pfFan12);
wb.orth('AUX_SEC_12V', 350, Y_FAN_12V, pfFan12.x, pfFan12.y, false);

wb.seg('VOUT_31V5', 775, Y_FAN_12V, 855, Y_FAN_12V);
const pfFan31 = await placeNetFlag(PAGE_META, 'Power', 'VOUT_31V5', 815, 530, 0);
wb.flagPt(pfFan31);
wb.orth('VOUT_31V5', 815, Y_FAN_12V, pfFan31.x, pfFan31.y, false);

wb.seg('SGND', 120, Y_FAN_GND, 1130, Y_FAN_GND);
const sgFan = await placeNetFlag(PAGE_META, 'Ground', 'SGND', 560, 120, 0);
wb.flagPt(sgFan);
wb.orth('SGND', 560, Y_FAN_GND, sgFan.x, sgFan.y, false);

// 1) Low-Side NTC Sensing: R701 (10k) from AUX_SEC_12V -> FAN_NTC_NODE -> RT701 (10k B=3950) || C701 (100nF) to SGND
const R701 = await placeVertical(PAGE_META, 'C17414', 120, 425, '1', { designator: 'R701' });   // 10k
const RT701 = await placeVertical(PAGE_META, 'C479760', 120, 235, '1', { designator: 'RT701' }); // 10k NTC
const C701 = await placeVertical(PAGE_META, 'C49678', 165, 235, '1', { designator: 'C701' });    // 100nF

wb.connectPins('AUX_SEC_12V', R701.byNum['1'], { x: 120, y: Y_FAN_12V }, false);
wb.connectPins('SGND', RT701.byNum['2'], { x: 120, y: Y_FAN_GND }, false);
wb.connectPins('SGND', C701.byNum['2'], { x: 165, y: Y_FAN_GND }, false);

wb.pin('FAN_NTC_NODE', R701.byNum['2']);
wb.pin('FAN_NTC_NODE', RT701.byNum['1']);
wb.pin('FAN_NTC_NODE', C701.byNum['1']);
wb.seg('FAN_NTC_NODE', 120, RT701.byNum['1'].y, 120, R701.byNum['2'].y);
wb.poly('FAN_NTC_NODE', [[120, 340], [165, 340], [165, C701.byNum['1'].y]]);
wb.seg('FAN_NTC_NODE', 165, 340, 200, 340);
wb.label('FAN_NTC_NODE', 185, 340, 0);

// 2) Schmitt Trigger Reference (3.75V): R703 (22k) + R704 (10k) at x=225
const R703 = await placeVertical(PAGE_META, 'C17560', 225, 425, '1', { designator: 'R703' }); // 22k
const R704 = await placeVertical(PAGE_META, 'C17414', 225, 235, '1', { designator: 'R704' }); // 10k
wb.connectPins('AUX_SEC_12V', R703.byNum['1'], { x: 225, y: Y_FAN_12V }, false);
wb.connectPins('SGND', R704.byNum['2'], { x: 225, y: Y_FAN_GND }, false);
wb.pin('FAN_SCH_TH', R703.byNum['2']);
wb.pin('FAN_SCH_TH', R704.byNum['1']);
wb.seg('FAN_SCH_TH', 225, R704.byNum['1'].y, 225, R703.byNum['2'].y);
wb.label('FAN_SCH_TH', 225, 330, 90);

// 3) Open-Wire Reference (8.16V): R702 (4.7k) + R717 (10k) at x=275
const R702 = await placeVertical(PAGE_META, 'C17673', 275, 425, '1', { designator: 'R702' }); // 4.7k
const R717 = await placeVertical(PAGE_META, 'C17414', 275, 235, '1', { designator: 'R717' }); // 10k
wb.connectPins('AUX_SEC_12V', R702.byNum['1'], { x: 275, y: Y_FAN_12V }, false);
wb.connectPins('SGND', R717.byNum['2'], { x: 275, y: Y_FAN_GND }, false);
wb.pin('FAN_OPEN_TH', R702.byNum['2']);
wb.pin('FAN_OPEN_TH', R717.byNum['1']);
wb.seg('FAN_OPEN_TH', 275, R717.byNum['1'].y, 275, R702.byNum['2'].y);
wb.label('FAN_OPEN_TH', 275, 330, 90);

// 4) U701 (LM358DR2G single symbol wrapper) at (425, 355) rot=0
//    rot=0: Left = 1(1OUT), 2(1IN-), 3(1IN+), 4(GND); Right = 5(2IN+), 6(2IN-), 7(2OUT), 8(VCC)
const U701 = await placeComp(PAGE_META, 'PROJ:LM358DR_SINGLE', 425, 355, {
  rot: 0,
  designator: 'U701',
});

// U701 power & decoupling C702 (100nF)
const C702 = await placeVertical(PAGE_META, 'C49678', 500, 210, '1', { designator: 'C702' });
wb.pin('AUX_SEC_12V', U701.byNum['8']);
wb.pin('AUX_SEC_12V', C702.byNum['1']);
wb.poly('AUX_SEC_12V', [[U701.byNum['8'].x, U701.byNum['8'].y], [500, U701.byNum['8'].y], [500, Y_FAN_12V]]);
wb.seg('AUX_SEC_12V', 500, C702.byNum['1'].y, 500, U701.byNum['8'].y);
wb.connectPins('SGND', C702.byNum['2'], { x: 500, y: Y_FAN_GND }, false);
wb.pin('SGND', U701.byNum['4']);
wb.poly('SGND', [[U701.byNum['4'].x, U701.byNum['4'].y], [340, U701.byNum['4'].y], [340, Y_FAN_GND]]);

// U701A (Zero-RPM Schmitt): Pin 2(-) <- FAN_SCH_TH; Pin 3(+) <- FAN_SCH_POS (R705=10k from FAN_NTC_NODE + R706=330k from FAN_SCH_OUT)
await wb.tieOutwardLabel(PAGE_META, U701.byNum['2'], 'FAN_SCH_TH', 35, 'left');

const R705 = await placeHoriz(PAGE_META, 'C17414', 355, 455, '1', { designator: 'R705' }); // 10k
const R706 = await placeHoriz(PAGE_META, 'C17629', 430, 455, '1', { designator: 'R706' }); // 330k
await wb.tieOutwardLabel(PAGE_META, R705.byNum['1'], 'FAN_NTC_NODE', 30, 'left');
wb.pin('FAN_SCH_POS', R705.byNum['2']);
wb.pin('FAN_SCH_POS', R706.byNum['1']);
wb.pin('FAN_SCH_POS', U701.byNum['3']);
wb.seg('FAN_SCH_POS', R705.byNum['2'].x, 455, R706.byNum['1'].x, 455);
wb.poly('FAN_SCH_POS', [[U701.byNum['3'].x, U701.byNum['3'].y], [325, U701.byNum['3'].y], [325, 420], [390, 420], [390, 455]]);
wb.label('FAN_SCH_POS', 360, 420, 0);

// U701.1 (FAN_SCH_OUT) -> R706.2 & R711 (10k) -> FAN_BUCK_EN
const R711 = await placeHoriz(PAGE_META, 'C17414', 560, 455, '1', { designator: 'R711' }); // 10k
wb.pin('FAN_SCH_OUT', U701.byNum['1']);
wb.pin('FAN_SCH_OUT', R706.byNum['2']);
wb.pin('FAN_SCH_OUT', R711.byNum['1']);
wb.poly('FAN_SCH_OUT', [[U701.byNum['1'].x, U701.byNum['1'].y], [355, U701.byNum['1'].y], [355, 295], [475, 295], [475, 455], [R711.byNum['1'].x, 455]]);
wb.seg('FAN_SCH_OUT', R706.byNum['2'].x, 455, 475, 455);
wb.label('FAN_SCH_OUT', 415, 295, 0);
await wb.tieOutwardLabel(PAGE_META, R711.byNum['2'], 'FAN_BUCK_EN', 35, 'right');

// U701B (NTC Open-Wire Failsafe): Pin 5(+) <- FAN_NTC_NODE, Pin 6(-) <- FAN_OPEN_TH, Pin 7(OUT) -> R708(10k) -> Q703(MMBT3904)
await wb.tieOutwardLabel(PAGE_META, U701.byNum['5'], 'FAN_NTC_NODE', 35, 'right');
await wb.tieOutwardLabel(PAGE_META, U701.byNum['6'], 'FAN_OPEN_TH', 35, 'right');

const R708 = await placeHoriz(PAGE_META, 'C17414', 550, 265, '1', { designator: 'R708' }); // 10k
const Q703 = await placeComp(PAGE_META, 'C20526', 615, 265, { rot: 0, designator: 'Q703' }); // MMBT3904: 1=B, 2=E, 3=C
wb.pin('FAN_OPEN_OUT', U701.byNum['7']);
wb.pin('FAN_OPEN_OUT', R708.byNum['1']);
wb.poly('FAN_OPEN_OUT', [[U701.byNum['7'].x, U701.byNum['7'].y], [520, U701.byNum['7'].y], [520, 265], [R708.byNum['1'].x, 265]]);
wb.label('FAN_OPEN_OUT', 520, 310, 90);
wb.connectPins('FAN_Q703_B', R708.byNum['2'], Q703.byNum['1'], true, true);
wb.connectPins('SGND', Q703.byNum['2'], { x: Q703.byNum['2'].x, y: Y_FAN_GND }, false);

// Dual-Schottky Decoupled Failsafe Pull-Down: D702 (EN -> Q703.C) + D703 & R716=5.1k (C27834: FB -> Q703.C, hard-clamped <= 11.62V)
const D702 = await placeHoriz(PAGE_META, 'C8598', 680, 330, '1', { designator: 'D702' }); // 1=K left (FAN_FAILSAFE_PULL), 2=A right (FAN_BUCK_EN)
const D703 = await placeHoriz(PAGE_META, 'C8598', 680, 380, '1', { designator: 'D703' }); // 1=K left (FAN_FAILSAFE_PULL), 2=A right (FAN_FB_PULL)
const R716 = await placeHoriz(PAGE_META, 'C27834', 745, 380, '1', { designator: 'R716' }); // 5.1k: 1=FAN_FB_PULL, 2=FAN_BUCK_FB

wb.pin('FAN_FAILSAFE_PULL', Q703.byNum['3']);
wb.pin('FAN_FAILSAFE_PULL', D702.byNum['1']);
wb.pin('FAN_FAILSAFE_PULL', D703.byNum['1']);
wb.poly('FAN_FAILSAFE_PULL', [[Q703.byNum['3'].x, Q703.byNum['3'].y], [Q703.byNum['3'].x, 380], [D703.byNum['1'].x, 380]]);
wb.seg('FAN_FAILSAFE_PULL', Q703.byNum['3'].x, 330, D702.byNum['1'].x, 330);
wb.label('FAN_FAILSAFE_PULL', Q703.byNum['3'].x, 355, 90);

await wb.tieOutwardLabel(PAGE_META, D702.byNum['2'], 'FAN_BUCK_EN', 30, 'right');
wb.connectPins('FAN_FB_PULL', D703.byNum['2'], R716.byNum['1'], true, true);
await wb.tieOutwardLabel(PAGE_META, R716.byNum['2'], 'FAN_BUCK_FB', 25, 'right');

// Direct NTC-to-FB analog slope resistors: R715 (47k C17713 FAN_NTC_NODE->FAN_BUCK_FB) & R710 (10k C17414 FAN_BUCK_FB->SGND)
const R715 = await placeHoriz(PAGE_META, 'C17713', 680, 225, '1', { designator: 'R715' }); // 47k
const R710 = await placeVertical(PAGE_META, 'C17414', 740, 210, '1', { designator: 'R710' }); // 10k
await wb.tieOutwardLabel(PAGE_META, R715.byNum['1'], 'FAN_NTC_NODE', 30, 'left');
wb.pin('FAN_BUCK_FB', R715.byNum['2']);
wb.pin('FAN_BUCK_FB', R710.byNum['1']);
wb.poly('FAN_BUCK_FB', [[R715.byNum['2'].x, 225], [740, 225], [740, R710.byNum['1'].y]]);
wb.label('FAN_BUCK_FB', 725, 225, 0);
wb.connectPins('SGND', R710.byNum['2'], { x: 740, y: Y_FAN_GND }, false);

// 5) XL1509-ADJE1 150kHz Buck Power Stage (U702 at 875, 345 rot=0)
//    Left(825): 1=VIN(360), 2=OUT(350), 3=FB(340), 4=ON/OFF(330); Right(925): 5..8=GND
const U702 = await placeComp(PAGE_META, 'C74192', 875, 345, { rot: 0, designator: 'U702' });

// Input decoupling C704 (10uF/50V 1206 C13585) + C708 (100nF/50V C49678) powered from VOUT_31V5
const C704 = await placeVertical(PAGE_META, 'C13585', 775, 460, '1', { designator: 'C704' });
const C708 = await placeVertical(PAGE_META, 'C49678', 820, 460, '1', { designator: 'C708' });
wb.connectPins('VOUT_31V5', C704.byNum['1'], { x: 775, y: Y_FAN_12V }, false);
wb.connectPins('VOUT_31V5', C708.byNum['1'], { x: 820, y: Y_FAN_12V }, false);
await wb.tiePinToFlag(PAGE_META, C704.byNum['2'], 'Ground', 'SGND', 0, -15, 0, false);
await wb.tiePinToFlag(PAGE_META, C708.byNum['2'], 'Ground', 'SGND', 0, -15, 0, false);

// U702.1 VIN -> VOUT_31V5
wb.pin('VOUT_31V5', U702.byNum['1']);
wb.poly('VOUT_31V5', [[U702.byNum['1'].x, U702.byNum['1'].y], [810, U702.byNum['1'].y], [810, 385], [855, 385], [855, Y_FAN_12V], [820, Y_FAN_12V]]);

// U702.3 FB & U702.4 ON/OFF
await wb.tieOutwardLabel(PAGE_META, U702.byNum['3'], 'FAN_BUCK_FB', 30, 'left');
await wb.tieOutwardLabel(PAGE_META, U702.byNum['4'], 'FAN_BUCK_EN', 30, 'left');

// U702.5..8 GND -> SGND
for (const p of ['5', '6', '7', '8']) {
  wb.pin('SGND', U702.byNum[p]);
  wb.seg('SGND', U702.byNum[p].x, U702.byNum[p].y, 940, U702.byNum[p].y);
}
wb.seg('SGND', 940, Y_FAN_GND, 940, U702.byNum['8'].y);

// Freewheeling Schottky D701 (SS36 C16015 60V/3A: 1=K top -> FAN_BUCK_SW, 2=A bot -> SGND) + Buck Inductor L701 (47uH C36414)
const D701 = await placeVertical(PAGE_META, 'C16015', 970, 260, '1', { designator: 'D701' });
const L701 = await placeHoriz(PAGE_META, 'C36414', 1005, 445, '1', { designator: 'L701' });
wb.connectPins('SGND', D701.byNum['2'], { x: 970, y: Y_FAN_GND }, false);

wb.pin('FAN_BUCK_SW', U702.byNum['2']);
wb.pin('FAN_BUCK_SW', D701.byNum['1']);
wb.pin('FAN_BUCK_SW', L701.byNum['1']);
wb.poly('FAN_BUCK_SW', [[U702.byNum['2'].x, U702.byNum['2'].y], [795, U702.byNum['2'].y], [795, 400], [970, 400], [970, D701.byNum['1'].y]]);
wb.poly('FAN_BUCK_SW', [[970, 400], [970, 445], [L701.byNum['1'].x, 445]]);
wb.label('FAN_BUCK_SW', 880, 400, 0);

// Output Caps C705 (100uF/25V 30mR C2858382) + C706 (10uF/25V C15850) + Feed-Forward R709 (68k C17801) || C707 (2.2nF) + J701 (Fan 2P)
const C705 = await placeVertical(PAGE_META, 'C2858382', 1045, 255, '1', { designator: 'C705' });
const C706 = await placeVertical(PAGE_META, 'C15850', 1090, 255, '1', { designator: 'C706' });
const R709 = await placeHoriz(PAGE_META, 'C17801', 1040, 395, '1', { designator: 'R709' }); // 68k
const C707 = await placeHoriz(PAGE_META, 'C107146', 1040, 355, '1', { designator: 'C707' }); // 2.2nF
const J701 = await placeComp(PAGE_META, 'PROJ:J701_HDR_2P', 1150, 360, { rot: 0, designator: 'J701' });

wb.pin('FAN_OUT_PWM_LIN', L701.byNum['2']);
wb.pin('FAN_OUT_PWM_LIN', C705.byNum['1']);
wb.pin('FAN_OUT_PWM_LIN', C706.byNum['1']);
wb.pin('FAN_OUT_PWM_LIN', R709.byNum['2']);
wb.pin('FAN_OUT_PWM_LIN', C707.byNum['2']);
wb.pin('FAN_OUT_PWM_LIN', J701.byNum['1']);
wb.poly('FAN_OUT_PWM_LIN', [[L701.byNum['2'].x, 445], [1090, 445], [1090, C706.byNum['1'].y]]);
wb.seg('FAN_OUT_PWM_LIN', 1045, C705.byNum['1'].y, 1045, 315);
wb.seg('FAN_OUT_PWM_LIN', 1045, 315, 1090, 315);
wb.seg('FAN_OUT_PWM_LIN', R709.byNum['2'].x, 395, 1090, 395);
wb.seg('FAN_OUT_PWM_LIN', C707.byNum['2'].x, 355, 1090, 355);
wb.poly('FAN_OUT_PWM_LIN', [[1090, 365], [J701.byNum['1'].x, J701.byNum['1'].y]]);
wb.label('FAN_OUT_PWM_LIN', 1055, 445, 0);

// R709.1 & C707.1 -> FAN_BUCK_FB
wb.pin('FAN_BUCK_FB', R709.byNum['1']);
wb.pin('FAN_BUCK_FB', C707.byNum['1']);
wb.poly('FAN_BUCK_FB', [[R709.byNum['1'].x, 395], [1005, 395], [1005, 355], [C707.byNum['1'].x, 355]]);
wb.label('FAN_BUCK_FB', 1005, 375, 90);

wb.connectPins('SGND', C705.byNum['2'], { x: 1045, y: Y_FAN_GND }, false);
wb.connectPins('SGND', C706.byNum['2'], { x: 1090, y: Y_FAN_GND }, false);
wb.pin('SGND', J701.byNum['2']);
wb.poly('SGND', [[J701.byNum['2'].x, J701.byNum['2'].y], [1120, J701.byNum['2'].y], [1120, Y_FAN_GND]]);

// =========================================================================
// BLOCK 4 (Lower-Right above title block, x=1225..1545, y=260..525):
//   PWR_OK (Green LED701) + FAULT (Red LED702) + 4P Panel Header J702
// =========================================================================
await addText(PAGE_META, 1220, 550, '双色状态指示灯与外壳面板排针 J702');
const J702 = await placeComp(PAGE_META, 'PROJ:J702_HDR_4P', 1505, 390, { rot: 0, designator: 'J702' });

const R713 = await placeHoriz(PAGE_META, 'C17414', 1295, 455, '1', { designator: 'R713' }); // 10k (87mW < 125mW)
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
