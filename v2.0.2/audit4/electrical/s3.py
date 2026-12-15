import json, collections, sys
from esch import *
docs = load(SCH + r'\P1.esch2')
pg = [d for d in docs if d['head'].get('docType') == 'SCH_PAGE'][0]
objs = {}
order = []
for h, b in pg['items']:
    i = h.get('id')
    if b is None:
        objs.setdefault(i, (h['type'], None))
    else:
        objs[i] = (h['type'], b)
cnt = collections.Counter((t, b is None) for t, b in objs.values())
print(cnt)
seen = collections.Counter()
for i, (t, b) in objs.items():
    if t in ('WIRE', 'LINE', 'COMPONENT', 'TEXT') and b is not None and seen[t] < 3:
        print(t, i, json.dumps(b, ensure_ascii=False)[:500]); seen[t] += 1
# attrs whose parent is a WIRE
wires = {i for i, (t, b) in objs.items() if t == 'WIRE'}
for i, (t, b) in objs.items():
    if t == 'ATTR' and b and b.get('parentId') in wires:
        print('WIREATTR', b.get('key'), b.get('value')); break
ks = collections.Counter(b.get('key') for i, (t, b) in objs.items() if t == 'ATTR' and b and b.get('parentId') in wires)
print(ks)
