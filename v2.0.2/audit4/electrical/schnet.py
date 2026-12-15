import json, collections, sys, math, re
from esch import *

def page_objs(pg):
    objs = {}
    for h, b in pg['items']:
        if b is not None: objs[h.get('id')] = (h['type'], b)
    return objs

def symbol_pins(doc):
    objs = {}
    for h, b in doc['items']:
        if b is not None and isinstance(b, dict): objs[h.get('id')] = (h['type'], b)
    pins = {}
    for i, (t, b) in objs.items():
        if t == 'PIN': pins[i] = dict(x=b['x'], y=b['y'], rot=b.get('rotation', 0), length=b.get('length', 0), num=None, name=None, part=b.get('partId'))
    for i, (t, b) in objs.items():
        if t == 'ATTR' and b.get('parentId') in pins:
            if b['key'] == 'Pin Number': pins[b['parentId']]['num'] = str(b['value'])
            if b['key'] == 'Pin Name': pins[b['parentId']]['name'] = str(b['value'])
    return list(pins.values())

def xf(px, py, cx, cy, rot, mir, mode):
    if mode == 0:
        if mir: px = -px
        r = math.radians(rot)
        x = px * math.cos(r) - py * math.sin(r); y = px * math.sin(r) + py * math.cos(r)
    else:
        r = math.radians(rot)
        x = px * math.cos(r) - py * math.sin(r); y = px * math.sin(r) + py * math.cos(r)
        if mir: x = -x
    return (round(cx + x, 3), round(cy + y, 3))

class UF:
    def __init__(s): s.p = {}
    def f(s, a):
        s.p.setdefault(a, a)
        while s.p[a] != a:
            s.p[a] = s.p[s.p[a]]; a = s.p[a]
        return a
    def u(s, a, b): s.p[s.f(a)] = s.f(b)

def onseg(pt, a, b):
    (x, y), (x1, y1), (x2, y2) = pt, a, b
    if abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) > 1e-3: return False
    return min(x1, x2) - 1e-3 <= x <= max(x1, x2) + 1e-3 and min(y1, y2) - 1e-3 <= y <= max(y1, y2) + 1e-3

def build(mode=0):
    uf = UF()
    comps = {}          # designator -> info
    pinnode = {}        # (des,pin) -> node
    flags = []          # (node, netname)
    unconnected = []
    allsym = {}
    for p in ['P1', 'P2', 'P3', 'P4', 'P5']:
        docs = load(SCH + '\\' + p + '.esch2')
        for d in docs:
            if d['head'].get('docType') == 'SYMBOL':
                allsym[d['head'].get('uuid')] = (title(d), symbol_pins(d))
        pg = [d for d in docs if d['head'].get('docType') == 'SCH_PAGE'][0]
        objs = page_objs(pg)
        attrs = collections.defaultdict(dict)
        for i, (t, b) in objs.items():
            if t == 'ATTR' and isinstance(b, dict) and b.get('parentId'):
                attrs[b['parentId']][b['key']] = b.get('value')
        # wires
        segs = []
        for i, (t, b) in objs.items():
            if t == 'LINE' and isinstance(b, dict) and b.get('lineGroup'):
                a = (round(b['startX'], 3), round(b['startY'], 3)); c = (round(b['endX'], 3), round(b['endY'], 3))
                segs.append((a, c, b['lineGroup']))
        for a, c, g in segs:
            uf.u((p, a), (p, 'W', g)); uf.u((p, c), (p, 'W', g))
            if 'NET' in attrs[g] and attrs[g]['NET']:
                flags.append(((p, 'W', g), attrs[g]['NET']))
        pts_all = []
        for i, (t, b) in objs.items():
            if t != 'COMPONENT': continue
            at = attrs[i]
            sym = allsym.get(at.get('Symbol'))
            if sym is None:
                print('nosym', p, i, at.get('Symbol'), at.get('Designator')); continue
            stitle, spins = sym
            des = at.get('Designator')
            gnet = at.get('Global Net Name')
            if des is None and not gnet:
                continue
            for pin in spins:
                pt = xf(pin['x'], pin['y'], b['x'], b['y'], b.get('rotation', 0), b.get('isMirror', False), mode)
                node = (p, pt)
                uf.f(node)
                hit = any(onseg(pt, a, c) for a, c, g in segs)
                if hit:
                    for a, c, g in segs:
                        if onseg(pt, a, c): uf.u(node, (p, 'W', g))
                if des and not gnet:
                    key = (des, pin['num'])
                    pinnode[key] = node
                    pts_all.append((pt, key))
                    if not hit: unconnected.append((p, des, pin['num'], pin['name']))
                    comps.setdefault(des, dict(page=p, symbol=stitle, attrs=at, pins={}))
                    comps[des]['pins'][pin['num']] = pin['name']
                else:
                    flags.append((node, gnet or at.get('Name')))
        # pins touching pins directly
        byp = collections.defaultdict(list)
        for pt, key in pts_all: byp[pt].append(key)
        for pt, keys in byp.items():
            if len(keys) > 1:
                for k in keys[1:]: uf.u(pinnode[keys[0]], pinnode[k])
    # name-based merging
    for node, name in flags:
        uf.u(node, ('NET', name))
    nets = collections.defaultdict(set)
    for key, node in pinnode.items(): nets[uf.f(node)].add(key)
    names = collections.defaultdict(set)
    for node, name in flags: names[uf.f(node)].add(name)
    out = {}
    for r, pins in nets.items():
        nm = sorted(names.get(r, []))
        out[(tuple(nm) if nm else ('?',)) + (r if not nm else (),)] = pins
    return comps, out, unconnected

if __name__ == '__main__':
    mode = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    comps, nets, unc = build(mode)
    print('comps', len(comps), 'nets', len(nets), 'unconnected pins', len(unc))
    json.dump({'comps': {k: dict(page=v['page'], symbol=v['symbol'], pins=v['pins'], attrs={a: v['attrs'].get(a) for a in ['Name','Device','Manufacturer Part','Supplier Part','Footprint','Value','Add into BOM']}) for k, v in comps.items()},
               'nets': [{'names': list(k[:]) if k[0] != '?' else ['?'], 'pins': sorted(f'{d}.{n}' for d, n in v)} for k, v in nets.items()],
               'unconnected': unc}, open(f'sch_netlist_mode{mode}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0, default=str)
