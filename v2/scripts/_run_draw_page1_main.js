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


// === draw_page1_main.js ===
const PAGE_META = {
  projectId: '099b35b41b11c63c3bf0769109bce07031c7da3442f615eecf2baf4883ecb4a0',
  schematicName: 'Schematic2',
  pageName: 'P1',
  pageUuid: '1bf57b82c95745ad',
};

const t0 = Date.now();
const CODES = ['C428722', 'C720195', 'C3039953', 'C437638', 'C48986181', 'C84376', 'C136374', 'C136390'];
await loadDevices(CODES);
await clearPageSource(PAGE_META);

const wb = new WireBuilder();

// Title & Warning
await addText(PAGE_META, 80, 1090, 'SHEET 1/5: 01_Main_Input_Protection | 31.5V 输入总保护与六路分路熔断 (V2.0)');
await addText(PAGE_META, 80, 1050, '【安全提示】31.5V 直流输入，建议先接好 XT60 再上电，避免强电源带电热插拔（方案 C 整板 2,260uF，Sim-1 短线浪涌 997A / F1401 I2t 30.6%）。');
await addText(PAGE_META, 80, 1015, '说明：保留 40A 一次性总熔断 + SMCJ33A (C3039953) 钳位 + 6路独立 2410 快断分路保险丝（C口 10A JFC2410-2100FS / A口 8A JFC2410-1800TS）。');

const BUS_Y = 860;
const GND_Y = 540;

// 1. Input Connector J1401 (XT60PW-F)
const J1401 = await placeComp(PAGE_META, 'C428722', 180, 820, { rot: 180, designator: 'J1401' });
const jPlus = J1401.byNum['3'];
const jMinus = J1401.byNum['4'];
await markNoConnect(PAGE_META, J1401, ['1', '2']);
wb.pin('MAIN_IN_RAW', jPlus);
wb.pin('GND', jMinus);

// 2. Main Fuse F1401 (40A 72VDC)
const F1401 = await placeComp(PAGE_META, 'C720195', 360, BUS_Y, { rot: 0, designator: 'F1401' });
const f1In = F1401.byNum['1'].x <= F1401.byNum['2'].x ? F1401.byNum['1'] : F1401.byNum['2'];
const f1Out = f1In.num === '1' ? F1401.byNum['2'] : F1401.byNum['1'];
wb.pin('MAIN_IN_RAW', f1In);
wb.pin('BUS_32V_FUSED', f1Out);

// Wire J1401 '+' -> F1401 pin 1
wb.orth('MAIN_IN_RAW', jPlus.x, jPlus.y, f1In.x, f1In.y, true);
wb.label('MAIN_IN_RAW', 290, jPlus.y, 0);

// Wire J1401 '-' safely around top-left to GND spine (y=540) without crossing jPlus
const gndLoopY = Math.max(jMinus.y + 80, 920);
wb.poly('GND', [
  [jMinus.x, jMinus.y],
  [jMinus.x + 25, jMinus.y],
  [jMinus.x + 25, gndLoopY],
  [120, gndLoopY],
  [120, GND_Y],
  [840, GND_Y],
]);
const gfMain = await placeNetFlag(PAGE_META, 'Ground', 'GND', 120, 490, 0);
wb.pt('GND', gfMain.x, gfMain.y);
wb.orth('GND', 120, GND_Y, gfMain.x, gfMain.y, false);

// Main BUS_32V_FUSED horizontal spine from F1401.2 to x=940
wb.orth('BUS_32V_FUSED', f1Out.x, f1Out.y, 940, BUS_Y, true);
const pfBus = await placeNetFlag(PAGE_META, 'Power', 'BUS_32V_FUSED', 420, 920, 0);
wb.pt('BUS_32V_FUSED', pfBus.x, pfBus.y);
wb.orth('BUS_32V_FUSED', 420, BUS_Y, pfBus.x, pfBus.y, false);

// Protection & Bulk Caps between BUS_Y (860) and GND_Y (540)
// NOTE: C3039953 Pin 1 = K (Cathode), Pin 2 = A (Anode)
const D1401 = await placeVertical(PAGE_META, 'C3039953', 480, 700, '1', { designator: 'D1401' }); // Pin 1 (K) UP -> BUS, Pin 2 (A) DOWN -> GND
wb.pin('BUS_32V_FUSED', D1401.byNum['1']);
wb.pin('GND', D1401.byNum['2']);
wb.orth('BUS_32V_FUSED', D1401.byNum['1'].x, D1401.byNum['1'].y, D1401.byNum['1'].x, BUS_Y, false);
wb.orth('GND', D1401.byNum['2'].x, D1401.byNum['2'].y, D1401.byNum['2'].x, GND_Y, false);

for (const [des, code, xPos] of [
  ['C1404', 'C437638', 560],
  ['C1405', 'C437638', 640],
  ['C1402', 'C48986181', 715],
  ['C1403', 'C48986181', 780],
]) {
  const cap = await placeVertical(PAGE_META, code, xPos, 700, '1', { designator: des });
  wb.pin('BUS_32V_FUSED', cap.byNum['1']);
  wb.pin('GND', cap.byNum['2']);
  wb.orth('BUS_32V_FUSED', cap.byNum['1'].x, cap.byNum['1'].y, cap.byNum['1'].x, BUS_Y, false);
  wb.orth('GND', cap.byNum['2'].x, cap.byNum['2'].y, cap.byNum['2'].x, GND_Y, false);
}

// R1401 + R1402 Bleed Divider
const R1401 = await placeVertical(PAGE_META, 'C84376', 840, 770, '1', { designator: 'R1401' });
const R1402 = await placeVertical(PAGE_META, 'C84376', 840, 630, '1', { designator: 'R1402' });
wb.pin('BUS_32V_FUSED', R1401.byNum['1']);
wb.pin('MAIN_BLEED_MID', R1401.byNum['2']);
wb.pin('MAIN_BLEED_MID', R1402.byNum['1']);
wb.pin('GND', R1402.byNum['2']);
wb.orth('BUS_32V_FUSED', R1401.byNum['1'].x, R1401.byNum['1'].y, R1401.byNum['1'].x, BUS_Y, false);
wb.orth('MAIN_BLEED_MID', R1401.byNum['2'].x, R1401.byNum['2'].y, R1402.byNum['1'].x, R1402.byNum['1'].y, false);
wb.label('MAIN_BLEED_MID', 840, r3((R1401.byNum['2'].y + R1402.byNum['1'].y) / 2), 0);
wb.orth('GND', R1402.byNum['2'].x, R1402.byNum['2'].y, R1402.byNum['2'].x, GND_Y, false);

// 3. Branch Fuses (F801..F1301) on vertical spine x=940
await addText(PAGE_META, 960, 960, '6 路独立分支快断保险丝 (Type-C 140W 升级 10A / Type-A 8A)');
const branches = [
  { des: 'F801',  code: 'C136374', net: 'C1_VIN', y: 900 },
  { des: 'F901',  code: 'C136374', net: 'C2_VIN', y: 810 },
  { des: 'F1001', code: 'C136374', net: 'C3_VIN', y: 720 },
  { des: 'F1101', code: 'C136374', net: 'C4_VIN', y: 630 },
  { des: 'F1201', code: 'C136390', net: 'A1_VIN', y: 540 },
  { des: 'F1301', code: 'C136390', net: 'A2_VIN', y: 450 },
];

wb.seg('BUS_32V_FUSED', 940, 900, 940, 450);
for (const b of branches) {
  const f = await placeComp(PAGE_META, b.code, 1080, b.y, { rot: 0, designator: b.des });
  const pinLeft = f.byNum['1'].x <= f.byNum['2'].x ? f.byNum['1'] : f.byNum['2'];
  const pinRight = pinLeft.num === '1' ? f.byNum['2'] : f.byNum['1'];
  wb.pin('BUS_32V_FUSED', pinLeft);
  wb.orth('BUS_32V_FUSED', 940, b.y, pinLeft.x, pinLeft.y, true);
  await wb.tiePinToFlag(PAGE_META, pinRight, 'Power', b.net, 100, 20, 0, true);
}

const flushRes = await wb.flush(PAGE_META);
await eda.sch_SourceDocument.waitForPersistReady({ projectId: PAGE_META.projectId, timeoutMs: 15000 });
await sleep(1800);

await eda.dmt_EditorControl.openDocument(PAGE_META.pageUuid);
await sleep(1200);
const drc = await eda.sch_Drc.check(true, false, true);
const nl = await eda.sch_Netlist.getNetlist('JLCEDA');

return {
  elapsedMs: Date.now() - t0,
  flushRes,
  d1401Pins: { k: D1401.byNum['1'], a: D1401.byNum['2'] },
  j1401Pins: { plus: jPlus, minus: jMinus },
  drcCount: Array.isArray(drc) ? drc.length : drc,
  drc,
  compCount: Object.keys(JSON.parse(nl).components || {}).length,
};
