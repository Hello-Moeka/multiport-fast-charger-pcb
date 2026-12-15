import json
import zipfile
from pathlib import Path
root=Path(__file__).resolve().parent
archive=zipfile.ZipFile(root/'six_port_power_draft.epro2')
source=archive.read(next(n for n in archive.namelist() if n.endswith('.epru'))).decode('utf-8')
docs={};current=None
for line in source.splitlines():
 try:
  h,b=line.split('||',1);h=json.loads(h);b=json.loads(b.rstrip('|'))
 except (ValueError,json.JSONDecodeError):continue
 if h.get('type')=='DOCHEAD':
  current=b['uuid'];docs[current]=dict(head=b,records=[])
 elif current:docs[current]['records'].append(dict(header=h,data=b))
(root/'export_library_documents.json').write_text(json.dumps(docs,ensure_ascii=False),encoding='utf-8')
print('Export documents',len(docs))
for uuid in ['a3a09be7fa54b7b3']:
 doc=docs[uuid]
 print(doc['head'])
 for r in [r for r in doc['records'] if r['header']['type'] in ['PAD','POLY','CIRCLE']][:5]:print(r)
