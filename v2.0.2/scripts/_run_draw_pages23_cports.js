const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const r3 = (v) => Math.round(Number(v) * 1000) / 1000;
const TOL = 0.25;

const DEV_CACHE = {};
const VERT_ROT_CACHE = {}; // cache { code -> { topPinNum -> rot } }

async function loadDevices(codes) {
  for (const c of codes) {
    if (DEV_CACHE[c]) continue;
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
      // Preserve drawing frame (no designator)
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
  const res = await eda.sch_SourcePrimitiveComponent.add({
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
  });
  const val = assertOk(res, `add:${opts.designator || code}`);
  const id = val.primitiveId;
  const { pins, byNum } = await getCompPins(pageMeta, id);
  return { id, code, designator: val.designator || opts.designator, rot, mirror, pins, byNum };
}

async function placeVertical(pageMeta, code, x, y, topPinNum, opts = {}) {
  const key = `${code}:${topPinNum}`;
  const initRot = VERT_ROT_CACHE[key] !== undefined ? VERT_ROT_CACHE[key] : (opts.rot !== undefined ? opts.rot : 90);
  let obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: initRot });
  const tKey = String(topPinNum);
  const nums = Object.keys(obj.byNum);
  if (nums.length >= 2 && obj.byNum[tKey]) {
    const tPin = obj.byNum[tKey];
    const other = nums.map((k) => obj.byNum[k]).find((p) => p.num !== tKey);
    if (other && tPin.y < other.y - 1e-3) {
      const nextRot = (initRot + 180) % 360;
      await eda.sch_SourcePrimitiveComponent.remove({
        projectId: pageMeta.projectId,
        schematicName: pageMeta.schematicName,
        pageName: pageMeta.pageName,
        primitiveId: obj.id,
        withWires: false,
      });
      obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: nextRot });
      VERT_ROT_CACHE[key] = nextRot;
    } else {
      VERT_ROT_CACHE[key] = initRot;
    }
  }
  return obj;
}

async function placeHoriz(pageMeta, code, x, y, leftPinNum, opts = {}) {
  const key = `H:${code}:${leftPinNum}`;
  const initRot = VERT_ROT_CACHE[key] !== undefined ? VERT_ROT_CACHE[key] : (opts.rot !== undefined ? opts.rot : 0);
  let obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: initRot });
  const lKey = String(leftPinNum);
  const nums = Object.keys(obj.byNum);
  if (nums.length >= 2 && obj.byNum[lKey]) {
    const lPin = obj.byNum[lKey];
    const other = nums.map((k) => obj.byNum[k]).find((p) => p.num !== lKey && Math.abs(p.x - lPin.x) > 1);
    if (other && lPin.x > other.x + 1e-3) {
      const nextRot = (initRot + 180) % 360;
      await eda.sch_SourcePrimitiveComponent.remove({
        projectId: pageMeta.projectId,
        schematicName: pageMeta.schematicName,
        pageName: pageMeta.pageName,
        primitiveId: obj.id,
        withWires: false,
      });
      obj = await placeComp(pageMeta, code, x, y, { ...opts, rot: nextRot });
      VERT_ROT_CACHE[key] = nextRot;
    } else {
      VERT_ROT_CACHE[key] = initRot;
    }
  }
  return obj;
}

async function placeNetFlag(pageMeta, type, net, x, y, rot = 0) {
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
    this.labels = []; // { net, x, y, rot }
  }

  label(net, x, y, rot = 0) {
    this.labels.push({ net, x: r3(x), y: r3(y), rot });
  }

  pt(net, x, y) {
    this.pts.push({ net, x: r3(x), y: r3(y) });
  }

  pin(net, pinObj) {
    this.pt(net, pinObj.x, pinObj.y);
  }

  seg(net, x1, y1, x2, y2) {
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

  async tiePinToFlag(pageMeta, pinObj, type, net, dx, dy, rot = 0, horizFirst = true) {
    const fl = await placeNetFlag(pageMeta, type, net, pinObj.x + dx, pinObj.y + dy, rot);
    this.pin(net, pinObj);
    this.pt(net, fl.x, fl.y);
    this.orth(net, pinObj.x, pinObj.y, fl.x, fl.y, horizFirst);
    return fl;
  }

  async tieOutwardLabel(pageMeta, pinObj, net, stubLen = 50, forceSide = null) {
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
              // merge into L intervals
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
            throw new Error(`Cross-net collinear touch: ${s1.net} & ${s2.net} @ fixed=${s1.fixed}`);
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
    // Check point-to-segment touches across different nets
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

  _buildSplitSegments(merged) {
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
    // Split same-net horizontal x vertical crossings so every junction vertex exists in the graph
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
        if (s.horiz) outLines.push([u, s.fixed, v, s.fixed]);
        else outLines.push([s.fixed, u, s.fixed, v]);
      }
    }
    return outLines;
  }

  _buildConnectedPolylines(lines) {
    // lines: array of [x1, y1, x2, y2] already split at all junctions & pins.
    // Group touching lines into connected components (wire islands), then walk each component as ONE polyline.
    const keyPt = (x, y) => `${r3(x)},${r3(y)}`;
    const adj = new Map();
    const edges = [];
    const addAdj = (k, eIdx) => {
      if (!adj.has(k)) adj.set(k, []);
      adj.get(k).push(eIdx);
    };
    for (let i = 0; i < lines.length; i++) {
      const [x1, y1, x2, y2] = lines[i];
      const k1 = keyPt(x1, y1);
      const k2 = keyPt(x2, y2);
      edges.push({ p1: [r3(x1), r3(y1)], p2: [r3(x2), r3(y2)], k1, k2, used: false });
      addAdj(k1, i);
      addAdj(k2, i);
    }

    const edgeVisited = new Array(edges.length).fill(false);
    const polylines = [];

    for (let i = 0; i < edges.length; i++) {
      if (edgeVisited[i]) continue;
      // BFS to collect all edges & vertices in this connected component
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

      // Build local degree map; pick degree-1 start vertex if available for clean start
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
        const [xs, ys] = k.split(',');
        return [Number(xs), Number(ys)];
      };

      // DFS walk over all edges in component; backtrack only when branch has remaining siblings or returns from branch
      const walk = [ptOfKey(startKey)];
      const localEdgeUsed = new Set();

      const dfs = (uk) => {
        const inc = (adj.get(uk) || []).filter((ei) => compSet.has(ei) && !localEdgeUsed.has(ei));
        // Prefer going down leaves/shorter branches before continuing spine? Simple DFS is fine;
        // check if there is more than one unused edge -> backtrack after visiting each child EXCEPT optionally if whole component is simple path
        for (let idx = 0; idx < inc.length; idx++) {
          const ei = inc[idx];
          if (localEdgeUsed.has(ei)) continue;
          localEdgeUsed.add(ei);
          const e = edges[ei];
          const vk = e.k1 === uk ? e.k2 : e.k1;
          walk.push(ptOfKey(vk));
          dfs(vk);
          // Return to uk so any remaining branches at uk or ancestors stay connected
          const last = walk[walk.length - 1];
          const uPt = ptOfKey(uk);
          if (last[0] !== uPt[0] || last[1] !== uPt[1]) {
            walk.push(uPt);
          }
        }
      };

      dfs(startKey);
      // Trim trailing backtrack if path already covered everything? No harm keeping Euler walk, or trim final return to start if comp is a pure chain!
      // For a pure chain starting at degree-1, dfs had inc.length === 1 at every step, wait: it pushed uPt on unwind!
      // Let's check: if component has ALL degrees <= 2 and >=1 degree-1 vertex (pure chain), just emit direct forward chain without unwind!
      const isSimpleChain = Array.from(deg.values()).every((d) => d <= 2) && Array.from(deg.values()).some((d) => d === 1);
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
        polylines.push(chain);
      } else {
        polylines.push(walk);
      }
    }
    return polylines;
  }

  async flush(pageMeta) {
    const merged = this._mergePerNet();
    this._validateNoCrossNetTouches(merged);
    const lines = this._buildSplitSegments(merged);
    const polylines = this._buildConnectedPolylines(lines);
    for (const poly of polylines) {
      const res = await eda.sch_SourcePrimitiveWire.add({
        projectId: pageMeta.projectId,
        schematicName: pageMeta.schematicName,
        pageName: pageMeta.pageName,
        line: poly,
      });
      assertOk(res, `wire.add:pts=${poly.length}`);
    }
    for (const lb of this.labels) {
      await addNetLabel(pageMeta, lb.x, lb.y, lb.net, lb.rot);
    }
    return { mergedCount: merged.length, splitSegments: lines.length, wireGroups: polylines.length, labels: this.labels.length };
  }
}


// === draw_pages23_cports.js ===
const PAGE_NUM = (typeof __CLI__ !== 'undefined' && __CLI__?.args?.page) ? Number(__CLI__.args.page) : 2;
const PAGE_META = PAGE_NUM === 3
  ? {
      projectId: '099b35b41b11c63c3bf0769109bce07031c7da3442f615eecf2baf4883ecb4a0',
      schematicName: 'Schematic2',
      pageName: 'P3',
      pageUuid: '2a7d9b1c7c84efd6',
      channels: [3, 4],
      title: 'SHEET 3/5: 03_Port_C3_C4_SW3566H | C3 & C4 独立 140W Type-C 通道 (76 器件/含TP, V2.1)',
    }
  : {
      projectId: '099b35b41b11c63c3bf0769109bce07031c7da3442f615eecf2baf4883ecb4a0',
      schematicName: 'Schematic2',
      pageName: 'P2',
      pageUuid: '85db77160de580c5',
      channels: [1, 2],
      title: 'SHEET 2/5: 02_Port_C1_C2_SW3566H | C1 & C2 独立 140W Type-C 通道 (76 器件/含TP, V2.1)',
    };

const t0 = Date.now();
const CODES = [
  'C5444674', 'C86513', 'C51908845', 'C49261540', 'C323766',
  'C46550451', 'C50767259', 'C49678', 'C28323', 'C408142',
  'C107146', 'C62768', 'C107116', 'C114566', 'C114563',
  'C95970', 'C5815189', 'C2687116', 'C85381',
  'C17561', 'C106244', 'C213443',
];

await loadDevices(CODES);
await clearPageSource(PAGE_META);
const wb = new WireBuilder();

await addText(PAGE_META, 70, 1110, PAGE_META.title);
await addText(PAGE_META, 70, 1075, '【重要规范】USBLC6-2SC6 Pin5(VBUS)严禁接VBUS已标NC；Ck11/Ck13升级10uF/16V X7R(C408142)；新增SW-GND RC吸收(2.2R+1nF/100V)；每颗SW3566H引出GPIO2/3/6/7及GND 2.54mm排针调试孔(DNP)。');

async function drawTypeCChannel(k, yB) {
  const N = (s) => `C${k}_${s}`;
  const D = (suffix) => `${k}${suffix}`;

  await addText(PAGE_META, 190, yB + 145, `--- PORT C${k} (140W Type-C, SW3566H + 10uH AAPS1010M100F + 3mOhm + BSC0702LS-MS) ---`);

  const yVin = yB + 115;
  const yVout = yB + 115;
  const ySw = yB + 25;
  const yGnd = yB - 65;
  const ySub = yB - 125;

  // 1. Input Capacitors (C_VIN -> GND)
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
  // Place Qk01 (HS) vertical with D(5..8) TOP, S(1..3) BOTTOM, G(4) right-most bottom pin -> short down + bend right!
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

  // Place Qk02 (LS) vertical with D(5..8) TOP -> ySw, S(1..3) BOTTOM -> yGnd, G(4) -> short down + bend right!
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

  // Inductor Lk01 (10uH) at x=520, y=ySw
  const Lk01 = await placeComp(PAGE_META, 'C49261540', 520, ySw, { rot: 0, designator: `L${D('01')}` });
  const lIn = Lk01.byNum['1'].x <= Lk01.byNum['2'].x ? Lk01.byNum['1'] : Lk01.byNum['2'];
  const lOut = lIn.num === '1' ? Lk01.byNum['2'] : Lk01.byNum['1'];
  wb.pin(N('SW'), lIn);
  const swMinX = Math.min(...['1','2','3'].map(n => Qk01.byNum[n].x), ...['5','6','7','8'].map(n => Qk02.byNum[n].x));
  wb.seg(N('SW'), swMinX, ySw, lIn.x, ySw);
  wb.label(N('SW'), 475, ySw, 0);

  // Inductor out -> Ck_VOUT rail (yVout = yB + 115) starting at x=560
  wb.pin(N('VOUT'), lOut);
  wb.orth(N('VOUT'), lOut.x, lOut.y, 565, yVout, true);
  wb.label(N('VOUT'), 610, yVout, 0);

  // 3. Output Capacitors (Ck06..Ck09)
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

  // GND spine across power stage + 1 ground flag
  const gfPower = await placeNetFlag(PAGE_META, 'Ground', 'GND', 120, yGnd - 30, 0);
  wb.pt('GND', gfPower.x, gfPower.y);
  wb.orth('GND', 120, yGnd, gfPower.x, gfPower.y, false);
  wb.seg('GND', 120, yGnd, 735, yGnd);

  // 4. Shunt Rk01 (3mOhm) + Static Output Switch Qk03 (BSC0702LS-MS) + VBUS cap/510R
  const Rk01 = await placeHoriz(PAGE_META, 'C323766', 780, yVout, '1', { designator: `R${D('01')}` });
  wb.pin(N('VOUT'), Rk01.byNum['1']);
  wb.seg(N('VOUT'), 565, yVout, Rk01.byNum['1'].x, yVout);

  // Qk03 (BSC0702LS-MS, 5 pins: 5=D, 4=G, 1/2/3=S). Put D(5) LEFT -> Ck_CSN, S(1..3) RIGHT -> Ck_VBUS
  const Qk03 = await placeHoriz(PAGE_META, 'C51908845', 855, yVout, '5', { rot: 270, designator: `Q${D('03')}` });
  wb.pin(N('CSN'), Rk01.byNum['2']);
  wb.pin(N('CSN'), Qk03.byNum['5']);
  wb.orth(N('CSN'), Rk01.byNum['2'].x, Rk01.byNum['2'].y, Qk03.byNum['5'].x, Qk03.byNum['5'].y, true);
  wb.label(N('CSN'), r3((Rk01.byNum['2'].x + Qk03.byNum['5'].x) / 2), yVout, 0);
  await wb.tieOutwardLabel(PAGE_META, Qk03.byNum['4'], N('GATE'), 40);

  // Qk03.S (1,2,3) -> Ck_VBUS bus bar at x=905 -> down to Ck21 (1uF) and right stub
  const sX = Math.max(Qk03.byNum['1'].x, Qk03.byNum['2'].x, Qk03.byNum['3'].x);
  const vbusTapX = sX + 35;
  for (const pNum of ['1', '2', '3']) {
    wb.pin(N('VBUS'), Qk03.byNum[pNum]);
    wb.orth(N('VBUS'), Qk03.byNum[pNum].x, Qk03.byNum[pNum].y, vbusTapX, yVout, true);
  }
  const Ck21 = await placeVertical(PAGE_META, 'C28323', vbusTapX, yB + 45, '1', { designator: `C${D('21')}` });
  wb.pin(N('VBUS'), Ck21.byNum['1']);
  wb.orth(N('VBUS'), vbusTapX, yVout, Ck21.byNum['1'].x, Ck21.byNum['1'].y, false);
  wb.label(N('VBUS'), vbusTapX, yB + 85, 0);
  await wb.tiePinToFlag(PAGE_META, Ck21.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // Rk04 (510R) VBUS sense: Ck_VBUS -> Rk04 -> Ck_VBUS_SENSE
  const Rk04 = await placeHoriz(PAGE_META, 'C114563', 825, yB - 35, '1', { designator: `R${D('04')}` });
  await wb.tieOutwardLabel(PAGE_META, Rk04.byNum['1'], N('VBUS'), 35, 'left');
  await wb.tieOutwardLabel(PAGE_META, Rk04.byNum['2'], N('VBUS_SENSE'), 35, 'right');

  // 5. Controller Support Sub-Row (y = ySub = yB - 120)
  // Ck10 (1uF VDD3V3)
  const Ck10 = await placeVertical(PAGE_META, 'C28323', 140, ySub, '1', { designator: `C${D('10')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck10.byNum['1'], N('VDD3V3'), 35, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck10.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // Ck11 (10uF/16V X7R VDD5)
  const Ck11 = await placeVertical(PAGE_META, 'C408142', 240, ySub, '1', { designator: `C${D('11')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck11.byNum['1'], N('VDD5'), 35, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck11.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // Ck12 (100nF BST-SW)
  const Ck12 = await placeHoriz(PAGE_META, 'C49678', 355, ySub, '1', { designator: `C${D('12')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck12.byNum['1'], N('BST'), 40, 'left');
  await wb.tieOutwardLabel(PAGE_META, Ck12.byNum['2'], N('SW'), 40, 'right');

  // Ck13 (10uF/16V X7R CSP1-CSN1 adjacent cap)
  const Ck13 = await placeVertical(PAGE_META, 'C408142', 475, ySub, '1', { designator: `C${D('13')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck13.byNum['1'], N('VOUT'), 35, 'up');
  await wb.tieOutwardLabel(PAGE_META, Ck13.byNum['2'], N('CSN'), 35, 'down');

  // COMP Network: Ck15 (2.2nF) + Rk03 (20k) + Ck16 (100pF)
  const Ck15 = await placeHoriz(PAGE_META, 'C107146', 575, ySub + 15, '1', { designator: `C${D('15')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck15.byNum['1'], N('COMP'), 40, 'left');
  const Rk03 = await placeHoriz(PAGE_META, 'C114566', 650, ySub + 15, '1', { designator: `R${D('03')}` });
  wb.pin(N('COMP_RC'), Ck15.byNum['2']);
  wb.pin(N('COMP_RC'), Rk03.byNum['1']);
  wb.orth(N('COMP_RC'), Ck15.byNum['2'].x, Ck15.byNum['2'].y, Rk03.byNum['1'].x, Rk03.byNum['1'].y, true);
  wb.label(N('COMP_RC'), r3((Ck15.byNum['2'].x + Rk03.byNum['1'].x) / 2), ySub + 15, 0);
  await wb.tiePinToFlag(PAGE_META, Rk03.byNum['2'], 'Ground', 'GND', 15, -25, 0, true);

  const Ck16 = await placeVertical(PAGE_META, 'C62768', 555, ySub - 30, '1', { designator: `C${D('16')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck16.byNum['1'], N('COMP'), 30, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck16.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // Onboard NTC RTk01 (100k B4250 0805)
  const RTk01 = await placeVertical(PAGE_META, 'C95970', 715, ySub, '1', { designator: `RT${D('01')}` });
  await wb.tieOutwardLabel(PAGE_META, RTk01.byNum['1'], N('NTC'), 35, 'up');
  await wb.tiePinToFlag(PAGE_META, RTk01.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // CC caps Ck17 (330pF CC1) & Ck18 (330pF CC2)
  const Ck17 = await placeVertical(PAGE_META, 'C107116', 825, ySub, '1', { designator: `C${D('17')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck17.byNum['1'], N('CC1'), 35, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck17.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  const Ck18 = await placeVertical(PAGE_META, 'C107116', 885, ySub, '1', { designator: `C${D('18')}` });
  await wb.tieOutwardLabel(PAGE_META, Ck18.byNum['1'], N('CC2'), 35, 'up');
  await wb.tiePinToFlag(PAGE_META, Ck18.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // SW-GND RC Snubber: Rk05 (2.2R 0805) + Ck23 (1nF 100V X7R 0805)
  const Rk05 = await placeHoriz(PAGE_META, 'C17561', 960, ySub + 25, '1', { designator: `R${D('05')}` });
  await wb.tieOutwardLabel(PAGE_META, Rk05.byNum['1'], N('SW'), 30, 'left');
  const Ck23 = await placeVertical(PAGE_META, 'C106244', 1015, ySub - 15, '1', { designator: `C${D('23')}` });
  wb.pin(N('SNUB'), Rk05.byNum['2']);
  wb.pin(N('SNUB'), Ck23.byNum['1']);
  wb.orth(N('SNUB'), Rk05.byNum['2'].x, Rk05.byNum['2'].y, Ck23.byNum['1'].x, Ck23.byNum['1'].y, true);
  wb.label(N('SNUB'), Ck23.byNum['1'].x, Rk05.byNum['2'].y, 0);
  await wb.tiePinToFlag(PAGE_META, Ck23.byNum['2'], 'Ground', 'GND', 0, -25, 0, false);

  // Debug/Programming 2.54mm Through-Hole Pin Header Holes (GPIO2/3/6/7 + GND, Add into BOM = no)
  const tpDefs = [
    [`TP${D('01')}`, N('GPIO6'), 1105],
    [`TP${D('02')}`, N('GPIO7'), 1175],
    [`TP${D('03')}`, N('GPIO2'), 1245],
    [`TP${D('04')}`, N('GPIO3'), 1315],
    [`TP${D('05')}`, 'GND',      1385],
  ];
  for (const [tpDes, tpNet, tpX] of tpDefs) {
    const wantSide = tpNet === 'GND' ? 'down' : 'up';
    let tp = await placeComp(PAGE_META, 'C213443', tpX, ySub - 15, { rot: 0, designator: tpDes });
    if (tp.byNum['1'] && tp.byNum['1'].side && tp.byNum['1'].side !== wantSide) {
      for (const tryRot of [90, 180, 270]) {
        await eda.sch_SourcePrimitiveComponent.remove({
          projectId: PAGE_META.projectId,
          schematicName: PAGE_META.schematicName,
          pageName: PAGE_META.pageName,
          primitiveId: tp.id,
          withWires: false,
        });
        tp = await placeComp(PAGE_META, 'C213443', tpX, ySub - 15, { rot: tryRot, designator: tpDes });
        if (tp.byNum['1'] && tp.byNum['1'].side === wantSide) break;
      }
    }
    const fullTp = await eda.sch_SourcePrimitiveComponent.get({
      projectId: PAGE_META.projectId,
      schematicName: PAGE_META.schematicName,
      pageName: PAGE_META.pageName,
      primitiveId: tp.id,
    });
    if (fullTp && fullTp.ok && fullTp.value && fullTp.value.properties) {
      await eda.sch_SourcePrimitiveComponent.update({
        projectId: PAGE_META.projectId,
        schematicName: PAGE_META.schematicName,
        pageName: PAGE_META.pageName,
        primitiveId: tp.id,
        properties: { ...fullTp.value.properties, 'Add into BOM': 'no' },
      });
    }
    if (tpNet === 'GND') {
      await wb.tiePinToFlag(PAGE_META, tp.byNum['1'], 'Ground', 'GND', 0, -25, 0, false);
    } else {
      await wb.tieOutwardLabel(PAGE_META, tp.byNum['1'], tpNet, 30, 'up');
    }
  }

  // 6. Controller Uk01 (SW3566H) at x=1085, y=yB+5
  const Uk01 = await placeComp(PAGE_META, 'C5444674', 1085, yB + 5, { rot: 0, designator: `U${D('01')}` });
  await markNoConnect(PAGE_META, Uk01, ['4', '5', '6', '7', '10', '16', '30', '31']);

  // Left pins of SW3566H (staggered lengths for readability)
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['1'],  N('DM'),     40, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['2'],  N('CC1'),    85, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['3'],  N('CC2'),    40, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['8'],  N('COMP'),   40, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['9'],  N('NTC'),    85, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['11'], N('GPIO2'),  40, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['12'], N('GPIO3'),  85, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['13'], N('GPIO6'),  40, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['14'], N('GPIO7'),  85, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['15'], N('VDD5'),   40, 'left');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['17'], N('VDD3V3'), 85, 'left');

  // Right pins of SW3566H (staggered lengths)
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['18'], N('LG'),         40, 'right');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['19'], N('BST'),        85, 'right');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['20'], N('SW'),         40, 'right');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['21'], N('HG'),         85, 'right');
  await wb.tiePinToFlag(PAGE_META,    Uk01.byNum['22'], 'Power', N('VIN'), 125, 0, 0, true);
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['23'], N('GATE'),       85, 'right');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['24'], N('VBUS_SENSE'), 40, 'right');
  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['25'], N('CSN'),        85, 'right');

  // Pins 26(CSP1), 27(DSC), 28(CSP2), 29(CSN2) strapped on vertical bus at x = p26.x + 25 -> Ck_VOUT
  const voutBarX = Uk01.byNum['26'].x + 25;
  for (const pNum of ['26', '27', '28', '29']) {
    wb.pin(N('VOUT'), Uk01.byNum[pNum]);
    wb.orth(N('VOUT'), Uk01.byNum[pNum].x, Uk01.byNum[pNum].y, voutBarX, Uk01.byNum[pNum].y, true);
  }
  const ys26_29 = ['26', '27', '28', '29'].map((n) => Uk01.byNum[n].y);
  wb.seg(N('VOUT'), voutBarX, Math.min(...ys26_29), voutBarX, Math.max(...ys26_29));
  wb.seg(N('VOUT'), voutBarX, Uk01.byNum['27'].y, voutBarX + 45, Uk01.byNum['27'].y);
  wb.label(N('VOUT'), voutBarX + 25, Uk01.byNum['27'].y, 0);

  await wb.tieOutwardLabel(PAGE_META, Uk01.byNum['32'], N('DP'), 40, 'right');
  await wb.tiePinToFlag(PAGE_META, Uk01.byNum['33'], 'Ground', 'GND', 30, 20, 0, true);

  // 7. ESD Protection: Dk01 (USBLC6-2SC6, Pin5 = NC!) & Dk02 (PESD36VS2UT)
  const Dk01 = await placeComp(PAGE_META, 'C2687116', 1335, yB + 70, { rot: 0, designator: `D${D('01')}` });
  await markNoConnect(PAGE_META, Dk01, ['5']); // CRITICAL: Never tie Pin 5 VBUS to 28V PD rail!
  await wb.tieOutwardLabel(PAGE_META, Dk01.byNum['1'], N('DP'), 30, 'left');
  await wb.tieOutwardLabel(PAGE_META, Dk01.byNum['6'], N('DP'), 30, 'right');
  await wb.tiePinToFlag(PAGE_META,    Dk01.byNum['2'], 'Ground', 'GND', -65, 0, 0, true);
  await wb.tieOutwardLabel(PAGE_META, Dk01.byNum['3'], N('DM'), 30, 'left');
  await wb.tieOutwardLabel(PAGE_META, Dk01.byNum['4'], N('DM'), 30, 'right');

  const Dk02 = await placeComp(PAGE_META, 'C85381', 1335, yB - 45, { rot: 0, designator: `D${D('02')}` });
  await wb.tieOutwardLabel(PAGE_META, Dk02.byNum['1'], N('CC1'), 30);
  await wb.tieOutwardLabel(PAGE_META, Dk02.byNum['2'], N('CC2'), 30);
  await wb.tiePinToFlag(PAGE_META,    Dk02.byNum['3'], 'Ground', 'GND', -25, -25, 0, true);

  // 8. USB-C Receptacle Jk01 (USB4145-03-0070-C) at x=1510, y=yB+5
  const Jk01 = await placeComp(PAGE_META, 'C5815189', 1510, yB + 5, { rot: 0, designator: `J${D('01')}` });
  await markNoConnect(PAGE_META, Jk01, ['A8', 'B8']);
  // Left pins: 0(SHELL), A5(CC1), B5(CC2), A7(DN1), B7(DN2), A6(DP1), B6(DP2)
  await wb.tiePinToFlag(PAGE_META, Jk01.byNum['0'], 'Ground', 'GND', -30, 15, 0, true);
  await wb.tieOutwardLabel(PAGE_META, Jk01.byNum['A5'], N('CC1'), 35, 'left');
  await wb.tieOutwardLabel(PAGE_META, Jk01.byNum['B5'], N('CC2'), 35, 'left');

  const dmBarX = Jk01.byNum['A7'].x - 20;
  wb.pin(N('DM'), Jk01.byNum['A7']);
  wb.pin(N('DM'), Jk01.byNum['B7']);
  wb.orth(N('DM'), Jk01.byNum['A7'].x, Jk01.byNum['A7'].y, dmBarX, Jk01.byNum['A7'].y, true);
  wb.orth(N('DM'), Jk01.byNum['B7'].x, Jk01.byNum['B7'].y, dmBarX, Jk01.byNum['B7'].y, true);
  wb.seg(N('DM'), dmBarX, Jk01.byNum['B7'].y, dmBarX, Jk01.byNum['A7'].y);
  wb.seg(N('DM'), dmBarX, Jk01.byNum['A7'].y, dmBarX - 30, Jk01.byNum['A7'].y);
  wb.label(N('DM'), dmBarX - 15, Jk01.byNum['A7'].y, 0);

  const dpBarX = Jk01.byNum['A6'].x - 20;
  wb.pin(N('DP'), Jk01.byNum['A6']);
  wb.pin(N('DP'), Jk01.byNum['B6']);
  wb.orth(N('DP'), Jk01.byNum['A6'].x, Jk01.byNum['A6'].y, dpBarX, Jk01.byNum['A6'].y, true);
  wb.orth(N('DP'), Jk01.byNum['B6'].x, Jk01.byNum['B6'].y, dpBarX, Jk01.byNum['B6'].y, true);
  wb.seg(N('DP'), dpBarX, Jk01.byNum['B6'].y, dpBarX, Jk01.byNum['A6'].y);
  wb.seg(N('DP'), dpBarX, Jk01.byNum['A6'].y, dpBarX - 30, Jk01.byNum['A6'].y);
  wb.label(N('DP'), dpBarX - 15, Jk01.byNum['A6'].y, 0);

  // Right pins: VBUS (A4, A9, B4, B9) & GND (A1, A12, B1, B12)
  const jVbusBarX = Jk01.byNum['A4'].x + 20;
  for (const pNum of ['A4', 'A9', 'B4', 'B9']) {
    wb.pin(N('VBUS'), Jk01.byNum[pNum]);
    wb.orth(N('VBUS'), Jk01.byNum[pNum].x, Jk01.byNum[pNum].y, jVbusBarX, Jk01.byNum[pNum].y, true);
  }
  const jvYs = ['A4', 'A9', 'B4', 'B9'].map((n) => Jk01.byNum[n].y);
  wb.seg(N('VBUS'), jVbusBarX, Math.min(...jvYs), jVbusBarX, Math.max(...jvYs));
  wb.seg(N('VBUS'), jVbusBarX, Jk01.byNum['A4'].y, jVbusBarX + 30, Jk01.byNum['A4'].y);
  wb.label(N('VBUS'), jVbusBarX + 15, Jk01.byNum['A4'].y, 0);

  const jGndBarX = Jk01.byNum['A1'].x + 20;
  for (const pNum of ['A1', 'A12', 'B1', 'B12']) {
    wb.pin('GND', Jk01.byNum[pNum]);
    wb.orth('GND', Jk01.byNum[pNum].x, Jk01.byNum[pNum].y, jGndBarX, Jk01.byNum[pNum].y, true);
  }
  const jgYs = ['A1', 'A12', 'B1', 'B12'].map((n) => Jk01.byNum[n].y);
  wb.seg('GND', jGndBarX, Math.min(...jgYs), jGndBarX, Math.max(...jgYs));
  const gfUsb = await placeNetFlag(PAGE_META, 'Ground', 'GND', jGndBarX + 20, Math.min(...jgYs) - 20, 0);
  wb.pt('GND', gfUsb.x, gfUsb.y);
  wb.orth('GND', jGndBarX, Math.min(...jgYs), gfUsb.x, gfUsb.y, true);
}

await drawTypeCChannel(PAGE_META.channels[0], 860);
await drawTypeCChannel(PAGE_META.channels[1], 430);

const flushRes = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 25000 });
await sleep(1500);

return {
  page: PAGE_META.pageName,
  channels: PAGE_META.channels,
  elapsedMs: Date.now() - t0,
  flushRes,
};
