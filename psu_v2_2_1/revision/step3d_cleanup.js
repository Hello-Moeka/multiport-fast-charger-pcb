// Batch 3D Cleanup: remove Batch 3B AC_L_IN/AC_N_FILT pours & 18 stitch vias, fix LLC_BOOT L2 route,
// remove colliding L6 FILL, route R505.1 AUX_SEC_12V north corridor (118.0, 27..47), remove redundant U702.1 via,
// rebuild all 4 copper layers, check DRC & ratlines, save & close.
const MM_TO_MIL = 39.37007874015748;
const m = (v) => Math.round(v * MM_TO_MIL * 1000) / 1000;

await eda.dmt_EditorControl.openDocument('075f3ef0b3d65f91');
await new Promise((r) => setTimeout(r, 1600));

const log = {
  poursDeleted: [],
  viasDeleted: [],
  linesDeleted: [],
  fillsDeleted: [],
  linesCreated: 0,
  rebuiltGroups: 0,
  drcDetailed: null,
  ratlines: null,
  saved: false,
  closed: false,
};

// 1. Delete ALL POUR_V221_AC_* pours (CBC0da9ac79d1ece, ace8c1bff5937510, plus any leftovers)
const allPours = await eda.pcb_PrimitivePour.getAll();
const pourIdsToDel = [];
for (const p of allPours || []) {
  const pid = p.getState_PrimitiveId ? p.getState_PrimitiveId() : p.primitiveId;
  const pname = p.getState_PourName ? String(p.getState_PourName() || '') : '';
  if (pname.startsWith('POUR_V221_AC_') || pid === 'cbc0da9ac79d1ece' || pid === 'ace8c1bff5937510') {
    pourIdsToDel.push(pid);
  }
}
if (pourIdsToDel.length) {
  await eda.pcb_PrimitivePour.delete(pourIdsToDel);
  log.poursDeleted = pourIdsToDel;
}

// 2. Delete colliding L6 Fill (bounds [118.05, 41.76, 122.48, 44.81], overlaps GBO silk @ [121.14, 42.81])
//    Keep the clean [121.22, 46.85, 123.83, 49.46] opening intact!
const allFills = await eda.pcb_PrimitiveFill.getAll(6);
const fillIdsToDel = [];
for (const f of allFills || []) {
  const fid = f.getState_PrimitiveId ? f.getState_PrimitiveId() : f.primitiveId;
  const poly = f.getState_Polygon ? f.getState_Polygon() : null;
  const raw = JSON.stringify(poly || '');
  // 4647.597 mil = 118.05mm, 1644.814 mil = 41.76mm -> match polygon coords cleanly
  if (raw.includes('4647.597') || raw.includes('1644.814') || fid === '577fad35662fd366') {
    // Double check by bounds in mm
    const pts = poly && poly.polygon ? poly.polygon : poly;
    let minY = 9999;
    if (Array.isArray(pts)) {
      for (let i = 0; i < pts.length; i++) {
        if (typeof pts[i] === 'number' && typeof pts[i + 1] === 'number') {
          const ymm = pts[i + 1] / MM_TO_MIL;
          if (ymm < minY) minY = ymm;
          i++;
        }
      }
    }
    if (minY < 45.0) fillIdsToDel.push(fid);
  }
}
// Fallback check explicitly if minY matching didn't trigger on wrapper structure
if (fillIdsToDel.length === 0) {
  for (const f of allFills || []) {
    const fid = f.getState_PrimitiveId ? f.getState_PrimitiveId() : f.primitiveId;
    if (fid === '577fad35662fd366' || fid === 'a6cbe8726ff035dd') {
      const s = JSON.stringify(f);
      if (s.includes('4647') || s.includes('4768.476')) fillIdsToDel.push(fid);
    }
  }
}
if (fillIdsToDel.length) {
  await eda.pcb_PrimitiveFill.delete(fillIdsToDel);
  log.fillsDeleted = fillIdsToDel;
}

// 3. Delete 18 AC vias + LLC_BOOT via (563d0f78bcea5ab9) + R505.1 south via (49dbe2bf44da7794) + redundant U702.1 via (9e0c4190cb6e79e3)
const DEL_VIA_IDS = [
  // 9x AC_L_IN vias
  'ffdbf2adaaaa034e', 'd55b375ca5f29677', 'c0ede6181efddba2', '583b606bc6dcbceb',
  'ff3440e53635aa31', '95b165982c45fe2f', 'f077ccb4bf19a09f', 'a9436ce7cbde7674', 'b7272e8ee68d2a88',
  // 9x AC_N_FILT vias
  'c6bb7fe23a9d3712', 'ed652c7450d30c77', 'bcc1c82107b0f0af', '6bdbed61e45b234a',
  '4323122c44d74017', 'c53481f25421f7fd', 'd9cfcc78fa9da50f', '42a48bfdc8d48d1e', '0730f4dcc1505989',
  // LLC_BOOT L15 via @ (65.40, 23.50)
  '563d0f78bcea5ab9',
  // AUX_SEC_12V south via @ (114.75, 8.50)
  '49dbe2bf44da7794',
  // VOUT_31V5 redundant via @ (122.59, 63.18)
  '9e0c4190cb6e79e3',
];
await eda.pcb_PrimitiveVia.delete(DEL_VIA_IDS);
log.viasDeleted = DEL_VIA_IDS;

// 4. Delete superseded lines:
//   - LLC_BOOT L15 tracks (1979201b8d2ca595, 5d3d5d93f42fea39) + L2 tail (1f09d4f6bd03c22f, e4d584c28139f5e4)
//   - AUX_SEC_12V L1 south cut (bd69adab9c0c50b2) + L2 south stub (40a15bd67f3986e7, 51bec35be4f17bd5)
//   - VOUT_31V5 short stub between (123.34, 63.18) and (122.59, 63.18) (73710d9a39bf5d5c)
const DEL_LINE_IDS = [
  '1979201b8d2ca595', '5d3d5d93f42fea39', '1f09d4f6bd03c22f', 'e4d584c28139f5e4',
  'bd69adab9c0c50b2', '40a15bd67f3986e7', '51bec35be4f17bd5',
  '73710d9a39bf5d5c',
];
await eda.pcb_PrimitiveLine.delete(DEL_LINE_IDS);
log.linesDeleted = DEL_LINE_IDS;

// 5. Create clean pure-L2 LLC_BOOT tail & clean north-corridor L1 AUX_SEC_12V route for R505.1
const NEW_LINES = [
  // LLC_BOOT pure-L2 route from (62.01, 25.00) -> U301.16 (67.01, 23.20) (0 new vias, L15 PGND clr >= 2.38mm)
  { net: 'LLC_BOOT', lay: 2, x1: 62.01, y1: 25.00, x2: 64.20, y2: 25.00, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 64.20, y1: 25.00, x2: 65.60, y2: 23.60, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 65.60, y1: 23.60, x2: 66.00, y2: 23.20, w: 0.17 },
  { net: 'LLC_BOOT', lay: 2, x1: 66.00, y1: 23.20, x2: 67.01, y2: 23.20, w: 0.17 },
  // AUX_SEC_12V L1 north corridor from (114.75, 24.00) -> existing via (119.82, 49.02)
  { net: 'AUX_SEC_12V', lay: 1, x1: 114.75, y1: 24.00, x2: 116.75, y2: 26.00, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 1, x1: 116.75, y1: 26.00, x2: 118.00, y2: 27.25, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 1, x1: 118.00, y1: 27.25, x2: 118.00, y2: 47.20, w: 0.25 },
  { net: 'AUX_SEC_12V', lay: 1, x1: 118.00, y1: 47.20, x2: 119.82, y2: 49.02, w: 0.25 },
];
for (const tr of NEW_LINES) {
  await eda.pcb_PrimitiveLine.create(tr.net, tr.lay, m(tr.x1), m(tr.y1), m(tr.x2), m(tr.y2), m(tr.w));
  log.linesCreated += 1;
}

// 6. Rebuild all 4 copper layers, check DRC & Ratlines, save & close PCB2 tab
const rebuilt = await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer([1, 15, 16, 2]);
log.rebuiltGroups = Array.isArray(rebuilt) ? rebuilt.length : 0;
log.drcDetailed = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
log.ratlines = await eda.pcb_Document.getRatlines({ limit: 200 });
log.saved = await eda.pcb_Document.save();
try {
  await eda.dmt_EditorControl.closeDocument('075f3ef0b3d65f91');
  log.closed = true;
} catch (e) {
  log.closed = String(e);
}
return log;
