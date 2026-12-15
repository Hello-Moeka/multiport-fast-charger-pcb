import json
import sys
from pathlib import Path
root=Path(__file__).resolve().parent
channel=int(sys.argv[1])
shift=(channel-1)*100
def des(prefix,num):return prefix+str(num+shift)
def n(s):return f'A{channel}_'+s
pins={
 des('U',501):{'1':n('UNUSED_CC2'),'2':n('UNUSED_CC1'),'3':None,'4':None,'5':None,
 '6':n('VOUT'),'7':n('UNUSED_CSN'),'8':n('CSNA'),'9':n('VOUT'),
 '10':n('UNUSED_VBUS'),'11':n('VBUS'),'12':n('VDD'),'13':'GND','14':n('VDRV'),
 '15':n('BST'),'16':n('LG'),'17':n('HG'),'18':n('SW'),'19':n('VIN'),
 '20':None,'21':None,'22':n('UNUSED_GATE'),'23':n('GATE'),'24':n('NTC'),
 '25':n('COMP'),'26':'GND','27':n('DP'),'28':n('DM'),'29':'GND'},
 des('L',501):{'1':n('SW'),'2':n('VOUT')},
 des('R',501):{'1':n('VOUT'),'2':n('CSNA')},
 des('R',502):{'1':n('VOUT'),'2':n('UNUSED_CSN')},
 des('R',503):{'1':n('COMP_RC'),'2':'GND'},
 des('R',504):{'1':n('NTC_SERIES'),'2':n('NTC')},
 des('RT',501):{'1':'GND','2':n('NTC_SERIES')},
 des('J',501):{'1':n('VBUS'),'2':n('DM'),'3':n('DP'),'4':'GND','5':'GND','6':'GND'},
}
for num,source,gate,drain in [(501,n('SW'),n('HG'),n('VIN')),(502,'GND',n('LG'),n('SW')),(503,n('UNUSED_VBUS'),n('UNUSED_GATE'),n('UNUSED_CSN')),(504,n('VBUS'),n('GATE'),n('CSNA'))]:
 pins[des('Q',num)]={**{str(i):source for i in (1,2,3)},'4':gate,**{str(i):drain for i in (5,6,7,8)}}
for i in (501,502,503,504,505):pins[des('C',i)]={'1':n('VIN'),'2':'GND'}
for i in (506,507,508,509):pins[des('C',i)]={'1':n('VOUT'),'2':'GND'}
for i,net in [(510,'VDD'),(511,'VDRV'),(516,'COMP'),(517,'UNUSED_CC1'),(518,'UNUSED_CC2'),(519,'VBUS'),(520,'UNUSED_CSN'),(521,'UNUSED_VBUS'),(522,'CSNA')]:
 pins[des('C',i)]={'1':n(net),'2':'GND'}
pins[des('C',512)]={'1':n('BST'),'2':n('SW')}
pins[des('C',513)]={'1':n('VOUT'),'2':n('CSNA')}
pins[des('C',514)]={'1':n('VOUT'),'2':n('UNUSED_CSN')}
pins[des('C',515)]={'1':n('COMP'),'2':n('COMP_RC')}
# This public symbol predates H revision: aliases only at pins 5 and 26.
# Number 26 is GND in DS029 v1.7; never use the obsolete IDA function.
names={str(i+1):v for i,v in enumerate(['CC2','CC1','DPC','DMC','IDC/FLED','CSPC','CSNC','CSNA','CSPA','VBUSC','VBUSA','VDD','DGND','VDRV','BST','LGATE','HGATE','SW','VIN','SDA','SCK','GATEC','GATEA','NTC','COMP','IDA','DPA','DMA','EP'])}
placed=json.loads((root/f'a{channel}_placement_response.json').read_text(encoding='utf-8'))['result']
for c in placed['placed']:
 assert set(pins[c['designator']])=={p['number'] for p in c['pins']},c['designator']
 if c['designator']==des('U',501):assert all(names[p['number']]==p['name'] for p in c['pins'])
manifest=json.loads((root/f'a{channel}_component_manifest.json').read_text(encoding='utf-8'))
labels={x['designator']:x['value'].split(' / ')[0] for x in manifest}
template=(root/'wire_c1_page.js').read_text(encoding='utf-8')
# Replace JSON blocks using fixed separators, so catalog identifiers remain intact.
begin=template.index('const map=');end=template.index(';\nconst components=',begin)
template=template[:begin]+f'const map={json.dumps(pins)}, expected={json.dumps(names)}, labels={json.dumps(labels,ensure_ascii=False)}'+template[end:]
template=template.replace(json.dumps('7a63fffd1e96f4ee'),json.dumps(placed['page']))
template=template.replace("components.length!==35","components.length!==34")
template=template.replace("des==='U101'",f"des==='{des('U',501)}'")
template=template.replace('SW3566 pin mismatch','SW3516H library pin mismatch')
template=template.replace('C1 already wired',f'A{channel} already wired').replace('c1_power_draft',f'a{channel}_power_draft')
begin=template.index('const saved=')
template=template[:begin]+"await eda.sch_PrimitiveText.create(20,1650,'库符号为旧SW3516：26脚标IDA，但H版v1.7定义为GND，此处已接地；5脚旧IDC/FLED按FLED悬空。',0,'#AA2222',undefined,14,true,false,false,1);\n"+template[begin:]
(root/f'a{channel}_pin_map.json').write_text(json.dumps(pins,ensure_ascii=False,indent=2),encoding='utf-8')
(root/f'wire_a{channel}_page.js').write_text(template,encoding='utf-8')
print('A wiring prepared',channel,sum(net is not None for pp in pins.values() for net in pp.values()))
