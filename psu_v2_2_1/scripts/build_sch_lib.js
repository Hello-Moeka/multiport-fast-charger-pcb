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
