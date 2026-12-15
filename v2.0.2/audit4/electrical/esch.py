import json, collections
SCH = r'e:\OpenCode\多口快充模块pcb设计\v2.0.2\project\六口快充模块_v2\sch\Schematic2'

def load(path):
    docs = []; cur = None
    for line in open(path, encoding='utf-8-sig'):
        line = line.rstrip('\r\n')
        if not line: continue
        parts = line.split('||', 1)
        try: h = json.loads(parts[0])
        except Exception: continue
        body = parts[1] if len(parts) > 1 else ''
        if body.endswith('|'): body = body[:-1]
        if h.get('type') == 'DOCHEAD':
            cur = {'head': json.loads(body) if body else {}, 'items': []}; docs.append(cur); continue
        try: b = json.loads(body) if body else None
        except Exception: b = body
        cur['items'].append((h, b))
    return docs

def title(d):
    for h, b in d['items']:
        if h.get('type') == 'META' and isinstance(b, dict): return b.get('title')
