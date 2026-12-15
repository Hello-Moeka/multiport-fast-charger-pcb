import json
from pathlib import Path
r=Path(__file__).resolve().parent
d=json.loads((r/'xt60_private_before_edit.json').read_text(encoding='utf-8'))['result']
source=d['source'];out=[];changes=[]
for line in source.splitlines():
 if '||' not in line:out.append(line);continue
 h,s=line.split('||',1);header=json.loads(h);v=json.loads(s.rstrip('|'))
 if header.get('type')=='PAD':
  before=json.loads(json.dumps(v))
  num=v['num'];mil=lambda mm:round(mm/0.0254,6)
  if num in ['1','2']:
   v['hole'].update(width=mil(1.9),height=mil(.8),cornerRadius=mil(.4))
   v['defaultPad'].update(width=mil(2.6),height=mil(1.5))
  elif num in ['3','4']:
   v['hole'].update(width=mil(2.9),height=mil(2.9))
  else:raise ValueError('Unexpected pad')
  changes.append(dict(number=num,before=before['hole'],after=v['hole'],pad=v['defaultPad']))
  line=json.dumps(header,separators=(',',':'))+'||'+json.dumps(v,separators=(',',':'),ensure_ascii=False)+'|'
 out.append(line)
if len(changes)!=4:raise ValueError('Expected exactly four holes')
corrected='\n'.join(out)+'\n'
(r/'xt60_private_corrected.efoo').write_text(corrected,encoding='utf-8')
(r/'xt60_hole_correction_plan.json').write_text(json.dumps(changes,indent=2),encoding='utf-8')
js="""const uuid='f0386f308a504260ada3efc968dc09f4',library='9d12505a4e644070825fc7292186f23f';
const source=__SOURCE__;
const updated=await eda.lib_Footprint.updateDocumentSource(uuid,library,source);
return {uuid,library,updated};
"""
(r/'apply_xt60_hole_correction.js').write_text(js.replace('__SOURCE__',json.dumps(corrected,ensure_ascii=False)),encoding='utf-8')
print('Prepared four-pad private footprint hole correction')
