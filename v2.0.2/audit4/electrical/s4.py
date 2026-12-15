import json, collections, sys
from esch import *
for p in ['P1','P2','P3','P4','P5']:
    docs = load(SCH + '\\' + p + '.esch2')
    pg = [d for d in docs if d['head'].get('docType') == 'SCH_PAGE'][0]
    nn = collections.defaultdict(list)
    for k,(h, b) in enumerate(pg['items']):
        nn[h.get('id')].append((k, b is None, h.get('ticket')))
    both = [(i,v) for i,v in nn.items() if any(x[1] for x in v) and any(not x[1] for x in v)]
    multi = [(i,v) for i,v in nn.items() if len(v)>1]
    print(p, 'ids', len(nn), 'multi', len(multi), 'null+def', len(both), both[:3])
