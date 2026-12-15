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


// === draw_page4_aports.js ===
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
