"""Prepare the independently resettable input protection draft; no PD configuration invented."""
import json, math
from pathlib import Path

ROOT=Path(__file__).resolve().parent
targets=json.loads((ROOT/'design_targets.json').read_text(encoding='utf8'))
queries=[]
for name in ['protection_search.json','protection_precision_search.json','protection_final_search.json','branch_bulk_search.json']:
    queries.extend(json.loads((ROOT/name).read_text(encoding='utf8'))['result'])
devices={d.get('supplierId'):d for q in queries for d in q['matches']}
branches=[(name,p['hardware_budget_W'],p['RILIM_kohm']) for name,p in targets['ports'].items()]
manifest=[]; maps={}; expected={}; budget=[]
for i,(name,power,r) in enumerate(branches):
    base=(i+1)*100+700
    x=(i%2)*1420; y=(i//2)*1030
    def net(s): return name+'_'+s
    specs=[
        ('U',1,'C2866319',600,480,0,'TPS26631PWPR'),
        ('Q',1,'C86513',280,260,0,'CSD18540Q5B'),
        ('Q',2,'C282405',450,230,0,'2N7002BK'),
        ('R',1,'C865513',80,520,90,'475k 0.1%'),
        ('R',2,'C865292',80,680,90,'20.5k 0.1%'),
        ('R',3,'C865588',250,520,90,'619k 0.1%'),
        ('R',4,'C865310',250,680,90,'22.1k 0.1%'),
        ('R',5,'C865513',1050,520,90,'475k 0.1%'),
        ('R',6,'C865292',1050,680,90,'20.5k 0.1%'),
        ('R',7,targets['ports'][name]['RILIM_lcsc'],600,750,90,f'{r:g}k 1%'),
        ('C',1,'C107147',760,750,90,'22nF 50V'),
        ('C',2,'C6112656',80,250,90,'2.2uF 100V'),
        ('C',3,'C178702',1230,260,90,'100uF 50V'),
        ('C',4,'C6112656',1090,260,90,'2.2uF 100V'),
        ('J',1,'C124375',1240,700,0,'RESET normally open'),
    ]
    for prefix,n,lcsc,px,py,rot,value in specs:
        des=f'{prefix}{base+n}'
        if lcsc not in devices: raise ValueError(lcsc)
        manifest.append({'designator':des,'device':devices[lcsc],'x':x+px,'y':y+py,'rotation':rot,'value':value,'branch':name})
    maps[f'U{base+1}']={'1':net('EF_IN'),'2':net('EF_IN'),'3':net('EF_IN'),'4':net('BGATE'),'5':net('DRV'),'6':'BUS_32V_PROTECTED','7':net('UVLO'),'8':net('OVP'),'9':'GND','10':net('DVDT'),'11':net('ILIM'),'12':None,'13':net('RESET_N'),'14':None,'15':None,'16':net('PGTH'),'17':None,'18':net('VIN'),'19':net('VIN'),'20':net('VIN'),'21':'GND'}
    maps[f'Q{base+1}']={'1':'BUS_32V_PROTECTED','2':'BUS_32V_PROTECTED','3':'BUS_32V_PROTECTED','4':net('BGATE'),'5':net('EF_IN'),'6':net('EF_IN'),'7':net('EF_IN'),'8':net('EF_IN')}
    maps[f'Q{base+2}']={'1':net('DRV'),'2':'BUS_32V_PROTECTED','3':net('BGATE')}
    maps[f'J{base+1}']={'1':'GND','2':net('RESET_N')}
    for n,a,b in [(1,'BUS_32V_PROTECTED',net('UVLO')),(2,net('UVLO'),'GND'),(3,'BUS_32V_PROTECTED',net('OVP')),(4,net('OVP'),'GND'),(5,net('VIN'),net('PGTH')),(6,net('PGTH'),'GND'),(7,net('ILIM'),'GND')]: maps[f'R{base+n}']={'1':a,'2':b}
    for n,a,b in [(1,net('DVDT'),'GND'),(2,'BUS_32V_PROTECTED','GND'),(3,net('VIN'),'GND'),(4,net('VIN'),'GND')]: maps[f'C{base+n}']={'1':a,'2':b}
    nominal=18/r
    accuracy=.07 if power>=100 else .10
    min_limit=nominal*(1-accuracy)/1.01; max_limit=nominal*(1+accuracy)/.99
    path_r=.053+.0044
    vin=30.4
    current=(vin-math.sqrt(vin*vin-4*path_r*(power/.92)))/(2*path_r)
    budget.append({'port':name,'output_W':power,'RILIM_kohm':r,'nominal_limit_A':nominal,'min_limit_A':min_limit,'max_limit_A':max_limit,'full_load_at_30_4V_A':current,'path_loss_W':current**2*path_r,'normal_margin_A':min_limit-current})
total=sum(b['full_load_at_30_4V_A'] for b in budget)+12/30.4
for b in budget:
    b['single_overload_total_A']=total-b['full_load_at_30_4V_A']+2*b['max_limit_A']
summary={'assumptions':{'vin_min_V':30.4,'dc_efficiency':.92,'aux_input_budget_W':12,'efuse_hot_max_ohm':.053,'blocking_fet_hot_budget_ohm':.0044,'resistor_tolerance':.01,'limit_accuracy_for_all_current_limits_above_1A':.07,'pulse_multiplier':2,'pulse_time_max_ms':31,'A_hardware_budget_W_per_port':100,'A_budget_is_not_protocol_rating':True},'branches':budget,'normal_full_load_A':total,'single_overload_max_A':max(b['single_overload_total_A'] for b in budget),'provisional_supply':'32V / 40A for 760W conservative hardware envelope; no foldback below 36A for >=31ms single-branch overload; measure microsecond peaks','not_included':['main input path losses','measured MOS temperature dependence','USB buck startup/load sequencing','hard-short sub-microsecond current peak','all six simultaneous faults','supply control-loop and cable impedance']}
(ROOT/'protection_budget.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
(ROOT/'protection_component_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
(ROOT/'protection_pin_map.json').write_text(json.dumps(maps,ensure_ascii=False,indent=2),encoding='utf8')
code="""const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw new Error('Not working project');
const pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
if(pages.some(p=>p.name==='08_六路输入保护_草稿'))throw new Error('Protection page exists');
const page=await eda.dmt_Schematic.createSchematicPage('af6e4dffceb39746');
await eda.dmt_Schematic.modifySchematicPageName(page,'08_六路输入保护_草稿');
const tab=await eda.dmt_EditorControl.openDocument(page);
await eda.dmt_EditorControl.activateDocument(tab);
const manifest=MANIFEST;
const placed=[];
for(const item of manifest){
 const component=await eda.sch_PrimitiveComponent.create(item.device,item.x,item.y,undefined,item.rotation,false,true,true);
 if(!component)throw new Error('Failed '+item.designator);
 component.setState_Designator(item.designator);component.setState_Name(item.value);await component.done();
 placed.push({designator:item.designator,id:component.getState_PrimitiveId(),pins:await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(component.getState_PrimitiveId())});
}
const ESCH_PrimitiveTextAlignMode={LEFT_TOP:1};
for(const [i,name,power] of [[0,'C1',140],[1,'C2',140],[2,'C3',140],[3,'C4',140],[4,'A1',100],[5,'A2',100]]){
 const x=(i%2)*1420,y=Math.floor(i/2)*1030;
 await eda.sch_PrimitiveText.create(x+20,y+60,name+' 输入保护 / '+(name.startsWith('A')?'默认配置，100W硬件预算':power+'W独立通道'),0,undefined,undefined,18,true,false,false,ESCH_PrimitiveTextAlignMode.LEFT_TOP);
 await eda.sch_PrimitiveText.create(x+20,y+860,'MODE开路：锁断故障支路；RESET_N仅本支路复位。功率控制器尚未连接。',0,'#AA2222',undefined,12,false,false,false,ESCH_PrimitiveTextAlignMode.LEFT_TOP);
 await eda.sch_PrimitiveText.create(x+20,y+910,'BUS输入已保护；本页不替代主输入保险/过压保护。电容为起始值，须核验纹波与偏置。',0,undefined,undefined,11,false,false,false,ESCH_PrimitiveTextAlignMode.LEFT_TOP);
}
const saved=await eda.sch_Document.save();
return {page,tab,saved,placed};
""".replace('MANIFEST',json.dumps(manifest,ensure_ascii=False))
(ROOT/'create_protection_page.js').write_text(code,encoding='utf8')
print(f'Prepared {len(manifest)} components; normal {total:.2f}A; single overload budget {summary["single_overload_max_A"]:.2f}A')
