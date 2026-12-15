const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const r3 = (v) => Math.round(Number(v) * 1000) / 1000;
const TOL = 0.25;

const DEV_CACHE = {};
const VERT_ROT_CACHE = {};

// Domain regexes strictly matching psu_v1/scripts/audit_psu_v1_netlist.py
const PRI_RES = [
  /^AC_L/, /^AC_N/, /^L_IN/, /^N_IN/, /^EMI_/, /^MOV_/, /^NTC_INRUSH/,
  /^BR_/, /^RECT_/, /^HV_/, /^PFC_/, /^V_PFC/, /^BUS_400/, /^BUS_390/, /^VBUS_HV/,
  /^LLC_/, /^PRI_/, /^PGND$/, /^HV_GND$/, /^PRI_GND$/, /^GND_PRI$/,
  /^VCC_PRI/, /^AUX_PRI/, /^AUX_DRAIN/, /^AUX_FB_PRI/, /^AUX_RCD/, /^AUX_VDD/,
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
  throw new Error(`Net '${net}' does not match any PRIMARY/SECONDARY/PE domain pattern in audit_psu_v1_netlist.py!`);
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
        devName: 'CS330060_694UH_TOROID_NATIVE',
        symCode: 'C5157129',
        fpCode: 'C5157129',
        sysFpUuid: 'dda2b1481b7a4502b210c5b2225288e4',
        m3dCode: null,
        desc: 'PFC 升压铁硅铝磁环电感 CS330060 694uH 78T',
        meta: {
          name: 'CS330060-694uH',
          designator: 'L?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'Custom Magnetics',
          manufacturerId: 'CS330060-694uH',
          supplier: '',
          supplierId: '',
          otherProperty: {
            'LCSC Part Name': 'CS330060-694uH',
            'Supplier Footprint': 'TOROID-V-33.0x15.2mm',
            Value: '694uH_CS330060_78T',
          },
        },
      },
      'PROJ:L301_PQ2620': {
        devName: 'PQ2620_21UH_INDUCTOR',
        symCode: 'C5157129',
        fpCode: 'C5157129',
        m3dCode: null,
        desc: 'LLC 外置谐振电感 PQ2620 21.0uH 利兹线',
        meta: {
          name: 'PQ2620-21uH',
          designator: 'L?',
          addIntoBom: true,
          addIntoPcb: true,
          manufacturer: 'Custom Magnetics',
          manufacturerId: 'PQ2620-21uH',
          supplier: '',
          supplierId: '',
          otherProperty: {
            'LCSC Part Name': 'PQ2620-21uH',
            'Supplier Footprint': 'PQ2620-V-25.5x18.2mm',
            Value: '21.0uH_PQ2620',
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

// Sheet 1/4: P1_EMI_PFC (Designators 100-299 + HS1)
const PAGE_META = {
  projectId: 'e796f06f39089b044d0ca4dcd0f0339acfad304db3582f6f2ef18613a9b5282c',
  schematicName: 'Schematic2',
  pageName: 'P1_EMI_PFC',
  pageUuid: '98aa56cb72331ffc',
};

const CODES_P1 = [
  'PROJ:J101_WIRE_AC_3P', 'C3131', 'C78352', 'C72690', 'C2976783', 'C2981467', 'C269588',
  'C5142780', 'C2974840', 'C2984755', 'C3148147', 'C88567', 'C502878',
  'C464168', 'C5204901', 'PROJ:L201_CS330060', 'C150385', 'C5375437', 'C2099',
  'C5721486', 'C4553220', 'C17630', 'C114566', 'C17421', 'C84376',
  'C17024', 'C49678', 'C107116', 'C107146', 'C28323', 'C62768', 'C81482',
];

await loadDevices(CODES_P1);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

// Page Header & Engineering Notes
await addText(PAGE_META, 90, 1120, 'SHEET 1/4: P1_EMI_PFC | 220VAC 单压输入 EMI 浪涌抑制与 85kHz CCM Boost PFC (400VDC)');
await addText(PAGE_META, 90, 1090, '安规与工艺要点：F101 强制配 T10AH250V 慢断高分断(1500A)陶瓷管；X2=0.94uF 配 2S2P 330kΩ 泄放(τ=0.31s, 1s残压14.8V)；Top=THT / Bottom=SMD。');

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

// 2. Ceramic Fuse Holder F101 (C3131 + T10AH250V Ceramic)
const F101 = await placeHoriz(PAGE_META, 'C3131', 270, Y_ACL, '1', {
  designator: 'F101',
  properties: { 'Supplier Part': '', Name: '5x20 BLX-A型 保险丝支架 XC-7' },
});
await addText(PAGE_META, 230, 965, 'T10AH250V 陶瓷管');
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

// 3. MOV RV101, X2 Cap CX101, and 2S2P Bleeder R101..R104 between AC_L_FUSED & AC_N_IN
const RV101 = await placeVertical(PAGE_META, 'C78352', 355, 830, '1', { designator: 'RV101' });
wb.connectPins('AC_L_FUSED', RV101.byNum['1'], { x: RV101.byNum['1'].x, y: Y_ACL }, false);
wb.connectPins('AC_N_IN', RV101.byNum['2'], { x: RV101.byNum['2'].x, y: Y_ACN }, false);

const CX101 = await placeVertical(PAGE_META, 'C2981467', 415, 830, '1', { designator: 'CX101' });
wb.connectPins('AC_L_FUSED', CX101.byNum['1'], { x: CX101.byNum['1'].x, y: Y_ACL }, false);
wb.connectPins('AC_N_IN', CX101.byNum['2'], { x: CX101.byNum['2'].x, y: Y_ACN }, false);

for (const [rTopDes, rBotDes, midNet, xCol] of [
  ['R101', 'R102', 'EMI_BLEED_M1', 475],
  ['R103', 'R104', 'EMI_BLEED_M2', 535],
]) {
  const rT = await placeVertical(PAGE_META, 'C269588', xCol, 885, '1', { designator: rTopDes });
  const rB = await placeVertical(PAGE_META, 'C269588', xCol, 775, '1', { designator: rBotDes });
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

// Primary Heatsink HS1 (BD101 + Q201 + D201)
const HS1 = await placeComp(PAGE_META, 'C81482', 475, 360, { rot: 0, designator: 'HS1' });
wb.pin('PGND', HS1.byNum['1']);
wb.pin('PGND', HS1.byNum['2']);
const xHs1Gnd = Math.min(HS1.byNum['1'].x, HS1.byNum['2'].x) - 15;
const yHs1Bot = Math.min(HS1.byNum['1'].y, HS1.byNum['2'].y);
wb.poly('PGND', [
  [HS1.byNum['1'].x, HS1.byNum['1'].y],
  [xHs1Gnd, HS1.byNum['1'].y],
  [xHs1Gnd, HS1.byNum['2'].y],
  [HS1.byNum['2'].x, HS1.byNum['2'].y],
]);
const pgHs1 = await placeNetFlag(PAGE_META, 'Ground', 'PGND', xHs1Gnd, 315, 0);
wb.flagPt(pgHs1);
wb.orth('PGND', xHs1Gnd, yHs1Bot, pgHs1.x, pgHs1.y, false);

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

// 8. Bridge HF Film Cap C101 (1uF/450V CBB21 P=10mm C3148147) & 3x 0.10R 2512 Shunts R210..R212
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
  const rs = await placeVertical(PAGE_META, 'C5375437', xSh, 615, '1', { designator: des });
  wb.connectPins('HV_RECT_RET', rs.byNum['1'], { x: xSh, y: Y_HVN }, false);
  wb.connectPins('PGND', rs.byNum['2'], { x: xSh, y: Y_PGND }, false);
}

// 9. Boost PFC Stage: L201, D202 (S3M bypass), Q201 (NCE65TF099T), D201 (FFSP1065A SiC), C201..C203
const L201 = await placeHoriz(PAGE_META, 'PROJ:L201_CS330060', 1205, Y_HVP, '1', {
  designator: 'L201',
});
wb.pin('HV_RECT_POS', L201.byNum['1']);
wb.pin('PFC_SW', L201.byNum['2']);
wb.orth('HV_RECT_POS', 1160, Y_HVP, L201.byNum['1'].x, L201.byNum['1'].y, true);
wb.orth('PFC_SW', L201.byNum['2'].x, L201.byNum['2'].y, 1305, Y_HVP, true);
wb.label('PFC_SW', 1265, Y_HVP, 0);

// Surge bypass diode D202 (S3M: 2=A -> HV_RECT_POS, 1=C -> V_PFC_400V)
const D202 = await placeHoriz(PAGE_META, 'C5204901', 1270, 1035, '2', { designator: 'D202' });
wb.pin('HV_RECT_POS', D202.byNum['2']);
wb.pin('V_PFC_400V', D202.byNum['1']);
wb.poly('HV_RECT_POS', [[1160, Y_HVP], [1160, 1035], [D202.byNum['2'].x, D202.byNum['2'].y]]);

// SiC Boost Diode D201 (FFSP1065A: 2=A -> PFC_SW, 1=C -> V_PFC_400V)
const D201 = await placeHoriz(PAGE_META, 'C464168', 1325, Y_HVP, '2', { designator: 'D201' });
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

// Bulk Capacitors C201, C202 (2x 220uF/450V D25.4x40mm, Pin 1 = +, Pin 2 = -) + HF Decoupling C211
for (const [des, xCap] of [['C201', 1415], ['C202', 1495]]) {
  const cb = await placeVertical(PAGE_META, 'C150385', xCap, 755, '1', { designator: des });
  wb.connectPins('V_PFC_400V', cb.byNum['1'], { x: xCap, y: Y_HVP }, false);
  wb.connectPins('PGND', cb.byNum['2'], { x: xCap, y: Y_PGND }, false);
}
const C211 = await placeVertical(PAGE_META, 'C49678', 1565, 755, '1', { designator: 'C211' });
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
const R206 = await placeVertical(PAGE_META, 'C114566', 540, 235, '1', { designator: 'R206' });
wb.pin('PFC_FREQ', U201.byNum['4']);
wb.pin('PFC_FREQ', R206.byNum['1']);
wb.poly('PFC_FREQ', [[U201.byNum['4'].x, U201.byNum['4'].y], [695, 310], [695, 285], [540, 285], [540, R206.byNum['1'].y]]);
wb.label('PFC_FREQ', 580, 285, 0);
wb.connectPins('PGND', R206.byNum['2'], { x: 540, y: Y_UGND }, false);

// Pin 8: GATE (870, 340) -> PFC_GATE -> R208 (11.8R) || D203 (1N4148W) -> PFC_GATE_DRV (+ R209 10k pull-down)
const R208 = await placeHoriz(PAGE_META, 'C17421', 960, 415, '1', { designator: 'R208' });
const D203 = await placeHoriz(PAGE_META, 'C2099', 960, 460, '1', { designator: 'D203' }); // 1=K left (PFC_GATE), 2=A right (PFC_GATE_DRV)
const R209 = await placeVertical(PAGE_META, 'C84376', 1035, 345, '1', { designator: 'R209' });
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
const C204 = await placeVertical(PAGE_META, 'C17024', 995, 235, '1', { designator: 'C204' });
wb.connectPins('VCC_PRI_15V', C205.byNum['1'], { x: 940, y: 330 }, false);
wb.connectPins('PGND', C205.byNum['2'], { x: 940, y: Y_UGND }, false);
wb.connectPins('VCC_PRI_15V', C204.byNum['1'], { x: 995, y: 330 }, false);
wb.connectPins('PGND', C204.byNum['2'], { x: 995, y: Y_UGND }, false);

// Pin 5: VCOMP (870, 310) -> C209 (100nF) to PGND + R207 (20k) -> C208 (1uF) to PGND
const C209 = await placeVertical(PAGE_META, 'C49678', 885, 235, '1', { designator: 'C209' });
const R207 = await placeVertical(PAGE_META, 'C114566', 830, 255, '1', { designator: 'R207' });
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

// Pin 6: VSENSE (870, 320) -> route cleanly to x=1110: R204 (38.0k) || C210 (100pF) to PGND, and 3x1M 1206 (R201..R203) to V_PFC_400V
const R204 = await placeVertical(PAGE_META, 'C4553220', 1055, 235, '1', { designator: 'R204' });
const C210 = await placeVertical(PAGE_META, 'C62768', 1110, 235, '1', { designator: 'C210' });
wb.pin('PFC_VSENSE', U201.byNum['6']);
wb.pin('PFC_VSENSE', R204.byNum['1']);
wb.pin('PFC_VSENSE', C210.byNum['1']);
wb.poly('PFC_VSENSE', [[U201.byNum['6'].x, 320], [920, 320], [920, 280], [1110, 280], [1110, C210.byNum['1'].y]]);
wb.seg('PFC_VSENSE', 1055, 280, 1055, R204.byNum['1'].y);
wb.label('PFC_VSENSE', 1080, 280, 0);
wb.connectPins('PGND', R204.byNum['2'], { x: 1055, y: Y_UGND }, false);
wb.connectPins('PGND', C210.byNum['2'], { x: 1110, y: Y_UGND }, false);

const R203 = await placeVertical(PAGE_META, 'C5721486', 1110, 330, '1', { designator: 'R203' });
const R202 = await placeVertical(PAGE_META, 'C5721486', 1110, 400, '1', { designator: 'R202' });
const R201 = await placeVertical(PAGE_META, 'C5721486', 1110, 470, '1', { designator: 'R201' });
wb.connectPins('PFC_VSENSE', R203.byNum['2'], { x: 1110, y: 280 }, false);
wb.connectPins('PFC_VS_M2', R202.byNum['2'], R203.byNum['1'], false, true);
wb.connectPins('PFC_VS_M1', R201.byNum['2'], R202.byNum['1'], false, true);
await wb.tiePinToFlag(PAGE_META, R201.byNum['1'], 'Power', 'V_PFC_400V', 0, 20, 0, false);

const flushP1 = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 15000 });
return { page: 'P1_EMI_PFC', flushP1 };
