from collections import Counter
import json
from pathlib import Path
p=Path(__file__).resolve().parent
s=json.loads((p/'copper_kelvin_four_pairs.json').read_text(encoding='utf-8'))['result']
for key in ['lines','vias','fills']:
 print(key,dict(Counter(o.get('net') for o in s[key])))
 if key=='lines':
  for o in s[key]:
   if o['net']=='GND': print('GND',o['id'],[round(o[k]*.0254,3) for k in ['x1','y1','x2','y2']])
