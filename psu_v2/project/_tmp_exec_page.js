const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const r3 = (v) => Math.round(Number(v) * 1000) / 1000;
const TOL = 0.25;

const DEV_CACHE = {};
const VERT_ROT_CACHE = {};

// Domain regexes strictly matching psu_v2/scripts/audit_psu_v2_netlist.py
const PRI_RES = [
  /^AC_L/, /^AC_N/, /^L_IN/, /^N_IN/, /^EMI_/, /^MOV_/, /^NTC_INRUSH/,
  /^BR_/, /^RECT_/, /^HV_/, /^PFC_/, /^V_PFC/, /^BUS_400/, /^BUS_390/, /^VBUS_HV/,
  /^LLC_/, /^PRI_/, /^PGND$/, /^HV_GND$/, /^PRI_GND$/, /^GND_PRI$/,
  /^VCC_PRI/, /^VDD_VIPER$/, /^AUX_PRI/, /^AUX_DRAIN/, /^AUX_FB_PRI/, /^AUX_RCD/, /^AUX_VDD/,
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
  throw new Error(`Net '${net}' does not match any PRIMARY/SECONDARY/PE domain pattern in audit_psu_v2_netlist.py!`);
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
      'PROJ:L201_CS330060': {
        devName: 'CS330060_694UH_V2',
        symCode: 'C5157129',
        fpCode: 'C5157129',
        sysFpUuid: 'dda2b1481b7a4502b210c5b2225288e4',
        m3dCode: null,
        desc: 'PFC 升压铁硅铝磁环电感 CS330060-H15 694uH 78T (定制绕制件)',
        meta: {
          name: 'CUSTOM-CS330060-H15-78T-694uH',
          designator: 'L?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'Custom Magnetics',
          manufacturerId: 'CUSTOM-CS330060-H15-78T-694uH',
          supplier: '',
          supplierId: '',
          otherProperty: {
            'LCSC Part Name': 'CUSTOM-CS330060-H15-78T-694uH',
            'Supplier Footprint': 'TOROID-V-21.0x37.5mm',
            Value: '694uH_CS330060_78T',
          },
        },
      },
      'PROJ:L301_PQ2620': {
        devName: 'PQ2620_21UH_V2',
        symCode: 'C5157129',
        fpCode: 'C5157129',
        m3dCode: null,
        desc: 'LLC 外置谐振电感 PQ2620(6+6P) 21.0uH 利兹线 (定制绕制件)',
        meta: {
          name: 'CUSTOM-PQ2620-21uH',
          designator: 'L?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'Custom Magnetics',
          manufacturerId: 'CUSTOM-PQ2620-21uH',
          supplier: '',
          supplierId: '',
          otherProperty: {
            'LCSC Part Name': 'CUSTOM-PQ2620-21uH',
            'Supplier Footprint': 'PQ2620-6+6P',
            Value: '21.0uH_PQ2620',
          },
        },
      },
      'PROJ:T301_PQ3535': {
        devName: 'PQ3535_140UH_V2',
        symCode: 'C55199154',
        fpCode: 'C55199154',
        m3dCode: null,
        desc: 'LLC 主隔离变压器 PQ3535(6+6P) 19:3:3 Lm=140uH (定制绕制件)',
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
      'PROJ:T601_EE19_TIW': {
        devName: 'EE19_TIW_V2',
        symCode: 'C9900304480',
        fpCode: 'C9900304480',
        m3dCode: null,
        desc: '辅助反激隔离变压器 EE19(5+5P) 112:15:18 TIW (定制绕制件)',
        meta: {
          name: 'CUSTOM-EE19-112-15-18-TIW',
          designator: 'T?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'Custom Magnetics',
          manufacturerId: 'CUSTOM-EE19-112-15-18-TIW',
          supplier: '',
          supplierId: '',
          otherProperty: {
            'LCSC Part Name': 'CUSTOM-EE19-112-15-18-TIW',
            'Supplier Footprint': 'EE19-5+5P-TIW',
            Value: 'EE19_112:15:18_TIW',
          },
        },
      },
      'PROJ:U601_VIPER22A_SO8': {
        devName: 'VIPER22ASTR_E_SO8',
        symCode: 'C5318',
        fpCode: 'C9216',
        m3dCode: 'C9216',
        desc: '辅助反激高压集成开关IC VIPER22ASTR-E SOIC-8',
        meta: {
          name: 'VIPER22ASTR-E',
          designator: 'U?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'ST(意法半导体)',
          manufacturerId: 'VIPER22ASTR-E',
          supplier: 'LCSC',
          supplierId: 'C9216',
          otherProperty: {
            'LCSC Part Name': '730V 8V~38V SOIC-8',
            'Supplier Footprint': 'SO-8',
            'JLCPCB Part Class': 'Extended Part',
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
      let existing = await eda.lib_Device.search('LM358DR_SINGLE', projLib, undefined, undefined, 5, 1);
      if (!existing || existing.length === 0) {
        const d329455 = await eda.lib_Device.getByLcscIds('C329455', undefined, false);
        const d5423 = await eda.lib_Device.getByLcscIds('C5423', undefined, false);
        const dev329 = Array.isArray(d329455) ? d329455[0] : d329455;
        const dev542 = Array.isArray(d5423) ? d5423[0] : d5423;
        await eda.lib_Device.create(
          projLib,
          'LM358DR_SINGLE',
          [],
          {
            symbol: { uuid: dev329.symbolUuid, libraryUuid: dev329.libraryUuid },
            footprint: { uuid: dev542.footprintUuid, libraryUuid: dev542.libraryUuid },
            model3D: { uuid: dev542.model3DUuid, libraryUuid: dev542.libraryUuid },
          },
          '行业标准双路运算放大器 LM358DR SOIC-8',
          {
            name: 'LM358DR',
            designator: 'U?',
            addIntoBom: true,
            addIntoPcb: true,
            manufacturer: 'TI(德州仪器)',
            manufacturerId: 'LM358DR',
            supplier: 'LCSC',
            supplierId: 'C5423',
            otherProperty: {
              'LCSC Part Name': '行业标准双路运算放大器',
              'Supplier Footprint': 'SOIC-8',
              'JLCPCB Part Class': 'Extended Part',
              Datasheet: 'https://www.ti.com/cn/lit/ds/symlink/lm358.pdf',
            },
          }
        );
      }
      DEV_CACHE[c] = { libraryUuid: projLib, name: 'LM358DR_SINGLE' };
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
  const res = await eda.sch_Document.getElementsInRegion({
    projectId: pageMeta.projectId,
    schematicName: pageMeta.schematicName,
    pageName: pageMeta.pageName,
    region: { minX: -2000, minY: -2000, maxX: 4000, maxY: 4000 },
  });
  const items = assertOk(res, 'getElementsInRegion');
  const idBase = {
    projectId: pageMeta.projectId,
    schematicName: pageMeta.schematicName,
    pageName: pageMeta.pageName,
  };

  for (const it of items) {
    if (it.type === 'Wire') {
      await eda.sch_SourcePrimitiveWire.remove({ ...idBase, primitiveId: it.primitiveId });
    } else if (it.type === 'NetLabel') {
      await eda.sch_SourcePrimitiveAttribute.removeNetLabel({ ...idBase, primitiveId: it.primitiveId });
    } else if (it.type === 'Text') {
      await eda.sch_SourcePrimitiveText.remove({ ...idBase, primitiveId: it.primitiveId });
    } else if (it.type === 'NetFlag') {
      await eda.sch_SourcePrimitiveComponent.removeNetFlag({ ...idBase, primitiveId: it.primitiveId });
    } else if (it.type === 'Component') {
      if (!it.designator || String(it.designator).trim() === '') continue;
      await eda.sch_SourcePrimitiveComponent.remove({ ...idBase, primitiveId: it.primitiveId, withWires: true });
    }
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

// Sheet 2/4: P2_LLC_Power (Designators 300-399 + HS2)
const PAGE_META = {
  projectId: '1dd4eced51f5b75cd3015dde1cb26e9cfd2ee47fc8fc3df303e3a11afe4b733d',
  schematicName: 'Schematic2',
  pageName: 'P2_LLC_Power',
  pageUuid: '9423a8f11b5c4342',
};

const CODES_P2 = [
  'C2969779', 'C502881', 'C390163', 'PROJ:L301_PQ2620', 'PROJ:T301_PQ3535', 'C2974840',
  'C330229', 'C2099', 'C13424', 'C81482',
  'C5721486', 'C170050', 'C17448', 'C17530', 'C17604', 'C17526', 'C17407', 'C84376',
  'C17561', 'C17830', 'C17408', 'C137579', 'C42441812', 'C49678', 'C15850', 'C28323',
  'C107116', 'C94121', 'C107191', 'C107146', 'C35220',
];

await loadDevices(CODES_P2);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 90, 1120, 'SHEET 2/4: P2_LLC_Power (v2) | 100kHz 半桥 LLC 谐振变换器与 PQ3535 主变隔离级 (850W)');
await addText(PAGE_META, 90, 1090, 'v2锁定：R305=13.7k(f_min=73.7kHz感性ZVS)；AN3172 STBY(R306A=2.7k/R306B=2.0k/C310=1nF)；ISEN(R316=8.2Ω+R319=100Ω+C312=1nF+ZD301=5.1V)；RT301=100k/R318=1.8k/R315=10k。');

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
const R308 = await placeVertical(PAGE_META, 'C17407', 265, 620, '1', { designator: 'R308' });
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
const R304 = await placeVertical(PAGE_META, 'C170050', 235, 215, '1', { designator: 'R304' });
const C313 = await placeVertical(PAGE_META, 'C49678', 290, 215, '1', { designator: 'C313' });
const R303 = await placeVertical(PAGE_META, 'C5721486', 150, 305, '1', { designator: 'R303' });
const R302 = await placeVertical(PAGE_META, 'C5721486', 150, 370, '1', { designator: 'R302' });
const R301 = await placeVertical(PAGE_META, 'C5721486', 150, 435, '1', { designator: 'R301' });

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
const R316 = await placeVertical(PAGE_META, 'C17830', 535, 240, '1', { designator: 'R316' });     // 8.2R
const D305 = await placeHoriz(PAGE_META, 'C2099', 570, 310, '1', { designator: 'D305' });         // 1=K left (LLC_ISEN_SENSE), 2=A right (LLC_ISEN_RAW)
const D304 = await placeVertical(PAGE_META, 'C2099', 600, 240, '1', { designator: 'D304' });      // 1=K top (LLC_ISEN_RAW), 2=A bot (PGND)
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

// Pin 8: DIS (390, 690) -> LLC_DIS_LAT (R315=10k + C314=2.2nF + P3 U504 OVP) + Diode-OR Primary OTP (RT301 100k + R318 1.8k -> D306)
await addText(PAGE_META, 595, 555, 'Pin8 DIS 锁死(R315=10k + D306隔离95℃ OTP[RT301=100k/R318=1.8k] + U504 OVP)');
const RT301 = await placeVertical(PAGE_META, 'C13424', 705, 405, '1', { designator: 'RT301' });  // 100k B=3950K
const R318 = await placeVertical(PAGE_META, 'C137579', 705, 240, '1', { designator: 'R318' });  // 1.8k
const D306 = await placeHoriz(PAGE_META, 'C2099', 740, 340, '2', { designator: 'D306' });       // 2=A left (PRI_OTP_DIV), 1=K right (LLC_DIS_LAT)
const R315 = await placeVertical(PAGE_META, 'C84376', 770, 240, '1', { designator: 'R315' });   // 10k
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
const R314 = await placeHoriz(PAGE_META, 'C17407', 605, 505, '1', { designator: 'R314' });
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

const HS2 = await placeComp(PAGE_META, 'C81482', 975, 365, { rot: 0, designator: 'HS2' });
wb.pin('PGND', HS2.byNum['1']);
wb.pin('PGND', HS2.byNum['2']);
const xHs2Gnd = Math.min(HS2.byNum['1'].x, HS2.byNum['2'].x) - 15;
wb.poly('PGND', [[HS2.byNum['1'].x, HS2.byNum['1'].y], [xHs2Gnd, HS2.byNum['1'].y], [xHs2Gnd, Y_VGND]]);
wb.poly('PGND', [[HS2.byNum['2'].x, HS2.byNum['2'].y], [xHs2Gnd, HS2.byNum['2'].y]]);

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
const D302 = await placeHoriz(PAGE_META, 'C2099', 690, 905, '1', { designator: 'D302' });
const R311 = await placeVertical(PAGE_META, 'C84376', 835, 800, '1', { designator: 'R311' });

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
const D303 = await placeHoriz(PAGE_META, 'C2099', 690, 655, '1', { designator: 'D303' });
const R313 = await placeVertical(PAGE_META, 'C84376', 835, 545, '1', { designator: 'R313' });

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
// 3. Resonant Tank: L301 (21uH), T301 (PQ3535 19:3:3), Cr Bank C301..C303 (3x33nF)
// =========================================================================
const L301 = await placeHoriz(PAGE_META, 'PROJ:L301_PQ2620', 1060, Y_HB, '1', {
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
