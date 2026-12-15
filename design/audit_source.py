"""Extract the downloaded author's actual BOM and SW3566H net mapping."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
source = (ROOT / 'references/reference_main_schematic.esch').read_text(encoding='utf-8-sig')
primitives, attrs = {}, defaultdict(dict)
for line in source.splitlines():
    try:
        header, body = line.split('||', 1)
        header, body = json.loads(header), json.loads(body.rstrip('|'))
    except (ValueError, json.JSONDecodeError):
        continue
    pid = header.get('id')
    primitives[pid] = (header, body)
    if header.get('type') == 'ATTR':
        attrs[body.get('parentId')][body.get('key')] = body.get('value')

netlist = json.loads((ROOT / 'references/reference_netlist.json').read_text(encoding='utf-8-sig'))
rows = []
source_by_unique = {a.get('Unique ID'): (pid, primitives[pid][1], a)
                    for pid, a in attrs.items() if pid in primitives and primitives[pid][0]['type'] == 'COMPONENT'}
for uid, component in netlist['components'].items():
    p = component['props']
    src = source_by_unique.get(uid)
    row = {'designator': p.get('Designator'), 'name': p.get('Name'),
           'manufacturer_part': p.get('Manufacturer Part'),
           'lcsc': p.get('Supplier Part'), 'footprint': p.get('FootprintName'),
           'source_id': src[0] if src else '',
           'x': src[1].get('x') if src else '', 'y': src[1].get('y') if src else '',
           'pins': {n: {'name': pin.get('name'), 'net': pin.get('net')}
                    for n, pin in component.get('pinInfoMap', {}).items()}}
    rows.append(row)

(ROOT / 'references/reference_component_audit.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
fields = ['designator','name','manufacturer_part','lcsc','footprint','source_id','x','y']
with (ROOT / 'references/reference_bom.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
    writer.writeheader(); writer.writerows(rows)

print('Actual netlist components:',len(rows))
print('Source matching:',sum(bool(r['source_id']) for r in rows))
print('Package tally:',dict(Counter(r['footprint'] for r in rows)))
for r in rows:
    if 'SW3566' in str(r['manufacturer_part']):
        print(r['designator'],r['source_id'],r['x'],r['y'],r['pins'])
print('First converter block (source x < 950 and y < -1200):')
for r in rows:
    if isinstance(r['x'], (int,float)) and r['x'] < 950 and r['y'] < -1200:
        print(r['designator'],r['name'],r['manufacturer_part'],r['lcsc'],r['footprint'],r['x'],r['y'])
