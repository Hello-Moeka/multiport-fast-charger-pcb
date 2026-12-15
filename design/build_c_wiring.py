import json
from pathlib import Path
root=Path(__file__).resolve().parent
placed=json.loads((root/'c1_placement_response.json').read_text(encoding='utf-8'))['result']
page=placed['page']
def n(s): return 'C1_'+s
pins={
 'U101': {'1':n('DM'),'2':n('CC1'),'3':n('CC2'),'4':None,'5':None,
          '6':n('UNUSED_CC1'),'7':n('UNUSED_CC2'),'8':n('COMP'),'9':n('NTC'),
          '10':None,'11':None,'12':None,'13':None,'14':None,
          '15':n('VDD5'),'16':None,'17':n('VDD3V3'),'18':n('LG'),
          '19':n('BST'),'20':n('SW'),'21':n('HG'),'22':n('VIN'),
          '23':n('GATE'),'24':n('VBUS_SENSE'),'25':n('CSN'),'26':n('VOUT'),
          '27':n('VOUT'),'28':n('VOUT'),'29':n('UNUSED_CSN'),'30':n('UNUSED_GATE'),
          '31':n('UNUSED_VBUS_SENSE'),'32':n('DP'),'33':'GND'},
 'L101':{'1':n('SW'),'2':n('VOUT')},
 'R101':{'1':n('VOUT'),'2':n('CSN')},
 'R102':{'1':n('VOUT'),'2':n('UNUSED_CSN')},
 'R103':{'1':n('COMP_RC'),'2':'GND'},
 'R104':{'1':n('VBUS'),'2':n('VBUS_SENSE')},
 'R105':{'1':n('UNUSED_VBUS'),'2':n('UNUSED_VBUS_SENSE')},
 'J101':{'0':'GND','A1':'GND','B1':'GND','A12':'GND','B12':'GND',
         'A4':n('VBUS'),'A9':n('VBUS'),'B4':n('VBUS'),'B9':n('VBUS'),
         'A5':n('CC1'),'B5':n('CC2'),'A6':n('DP'),'B6':n('DP'),
         'A7':n('DM'),'B7':n('DM'),'A8':None,'B8':None},
 'J102':{'1':n('NTC'),'2':'GND'},
}
for des,source,gate,drain in [
 ('Q101',n('SW'),n('HG'),n('VIN')),
 ('Q102','GND',n('LG'),n('SW')),
 ('Q103',n('VBUS'),n('GATE'),n('CSN')),
 ('Q104',n('UNUSED_VBUS'),n('UNUSED_GATE'),n('UNUSED_CSN')),
]: pins[des]={**{str(i):source for i in (1,2,3)},'4':gate,**{str(i):drain for i in (5,6,7,8)}}
for i in (101,102,103,104,105): pins[f'C{i}']={'1':n('VIN'),'2':'GND'}
for i in (106,107,108,109): pins[f'C{i}']={'1':n('VOUT'),'2':'GND'}
for i,net in [(110,'VDD3V3'),(111,'VDD5'),(116,'COMP'),(117,'CC1'),(118,'CC2'),(119,'UNUSED_CC1'),(120,'UNUSED_CC2'),(121,'VBUS'),(122,'UNUSED_VBUS')]:
    pins[f'C{i}']={'1':n(net),'2':'GND'}
pins['C112']={'1':n('BST'),'2':n('SW')}
pins['C113']={'1':n('VOUT'),'2':n('CSN')}
pins['C114']={'1':n('VOUT'),'2':n('UNUSED_CSN')}
pins['C115']={'1':n('COMP'),'2':n('COMP_RC')}
expected_names={str(i+1):v for i,v in enumerate(['DM1','CC11','CC21','DP2','DM2','CC12','CC22','COMP','GPIO0','GPIO1','GPIO2','GPIO3','GPIO6','GPIO7','VDD5V','VD','VDD3V3','LG','BST','SW','HG','VIN','GATE1','VBUS1','CSN1','CSP1','DSC','CSP2','CSN2','GATE2','VBUS2','DP1','EPAD'])}
for c in placed['placed']:
    des=c['designator']
    assert set(pins[des])=={p['number'] for p in c['pins']},des
    if des=='U101':
        assert all(expected_names[p['number']]==p['name'] for p in c['pins'])
    if des.startswith('Q'):
        assert all(p['name']==('S' if int(p['number'])<4 else 'G' if p['number']=='4' else 'D') for p in c['pins'])
(root/'c1_pin_map.json').write_text(json.dumps(pins,ensure_ascii=False,indent=2),encoding='utf-8')
manifest=json.loads((root/'c1_component_manifest.json').read_text(encoding='utf-8'))
labels={x['designator']:x['value'].split(' / ')[0].replace(' 默认固件','').replace(' 固态','') for x in manifest}
labels['J102']='NTC接线端'
code="""const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument(PAGE);
await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.sch_PrimitiveWire.getAll()).length)throw Error('C1 already wired; inspect before rerun');
const map=MAP, expected=EXPECTED, labels=LABELS;
const components=await eda.sch_PrimitiveComponent.getAll('part');
if(components.length!==35)throw Error('Unexpected component count '+components.length);
const work=[];
// Validate every library pin before making any connections.
for(const c of components){
 const des=c.getState_Designator();
 if(!map[des])throw Error('Unexpected designator '+des);
 const pp=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 if(pp.length!==Object.keys(map[des]).length)throw Error('Pin count changed '+des);
 for(const p of pp){
  const pn=String(p.getState_PinNumber());
  if(!(pn in map[des]))throw Error('Unexpected pin '+des+'.'+pn);
  if(des==='U101'&&p.getState_PinName()!==expected[pn])throw Error('SW3566 pin mismatch '+pn);
  if(des.startsWith('Q')&&p.getState_PinName()!==(Number(pn)<4?'S':pn==='4'?'G':'D'))throw Error('MOS pin mismatch '+des+'.'+pn);
  work.push({des,pn,p,net:map[des][pn]});
 }
 c.setState_Name(labels[des]);await c.done();
}
const connected=[],nc=[];
const segments=work.filter(w=>w.net!==null).map(w=>{
 const x=w.p.getState_X(),y=w.p.getState_Y(),r=w.p.getState_Rotation();
 const dx=r===0?30:r===180?-30:0,dy=r===90?30:r===270?-30:0;
 return {...w,x1:x,y1:y,x2:x+dx,y2:y+dy};
});
const eps=1e-6,between=(v,a,b)=>v>=Math.min(a,b)-eps&&v<=Math.max(a,b)+eps;
function touches(a,b){
 const ah=Math.abs(a.y1-a.y2)<eps,bh=Math.abs(b.y1-b.y2)<eps;
 if(ah&&bh)return Math.abs(a.y1-b.y1)<eps&&Math.max(Math.min(a.x1,a.x2),Math.min(b.x1,b.x2))<=Math.min(Math.max(a.x1,a.x2),Math.max(b.x1,b.x2))+eps;
 if(!ah&&!bh)return Math.abs(a.x1-b.x1)<eps&&Math.max(Math.min(a.y1,a.y2),Math.min(b.y1,b.y2))<=Math.min(Math.max(a.y1,a.y2),Math.max(b.y1,b.y2))+eps;
 const h=ah?a:b,v=ah?b:a;return between(v.x1,h.x1,h.x2)&&between(h.y1,v.y1,v.y2);
}
for(let i=0;i<segments.length;i++)for(let j=0;j<i;j++)if(segments[i].net!==segments[j].net&&touches(segments[i],segments[j]))throw Error('Different nets intersect: '+segments[i].des+'.'+segments[i].pn+' / '+segments[j].des+'.'+segments[j].pn);
for(const {des,pn,p,net}of work){
 if(net===null){p.setState_NoConnected(true);await p.done();nc.push({des,pn});continue;}
 const x=p.getState_X(),y=p.getState_Y(),r=p.getState_Rotation();
 const dx=r===0?30:r===180?-30:0,dy=r===90?30:r===270?-30:0;
 if(!dx&&!dy)throw Error('Non-orthogonal pin '+des+'.'+pn);
 const w=await eda.sch_PrimitiveWire.create([x,y,x+dx,y+dy],net);
 if(!w)throw Error('Failed to wire '+des+'.'+pn);
 connected.push({des,pn,net,id:w.getState_PrimitiveId()});
}
const saved=await eda.sch_Document.save();
const f=await eda.sch_ManufactureData.getNetlistFile('c1_power_draft','EasyEDA');
const source=await eda.sys_FileManager.getDocumentSource();
const drc=await eda.sch_Drc.check(true,false,true);
await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page:PAGE,tab,saved,connected,nc,netlist:f?await f.text():null,source,drc};
""".replace('PAGE',json.dumps(page)).replace('MAP',json.dumps(pins)).replace('EXPECTED',json.dumps(expected_names)).replace('LABELS',json.dumps(labels,ensure_ascii=False))
(root/'wire_c1_page.js').write_text(code,encoding='utf-8')
print('Prepared C1 wiring:',sum(v is not None for d in pins.values() for v in d.values()),'connected pins')
