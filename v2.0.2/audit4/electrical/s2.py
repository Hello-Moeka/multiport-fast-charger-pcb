import json, collections, sys
from esch import *
docs = load(SCH + r'\P1.esch2')
pg = [d for d in docs if d['head'].get('docType') == 'SCH_PAGE'][0]
seen = collections.Counter()
for h, b in pg['items']:
    t = h['type']
    if seen[t] < 3:
        print(t, h.get('id'), json.dumps(b, ensure_ascii=False)[:700]); seen[t] += 1
c = collections.Counter(b.get('key') for h, b in pg['items'] if h['type'] == 'ATTR' and isinstance(b, dict))
print(c)
# a symbol pin sample
sym = [d for d in docs if d['head'].get('docType') == 'SYMBOL' and title(d) == 'XT60PW-M'][0]
for h, b in sym['items']:
    print(h['type'], json.dumps(b, ensure_ascii=False)[:300])
