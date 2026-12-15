import json
from pathlib import Path
p=Path(__file__).resolve().parent
catalog=json.loads((p/'compact_a_inductor_candidates.json').read_text(encoding='utf-8'))['result']
dev=next(v for q in catalog for v in q['matches'] if v['supplierId']=='C20415555')
script="""if((await eda.dmt_Project.getCurrentProjectInfo())?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const out=[];for(const [des,page] of [['L501','336dddd7ed6f08e7'],['L601','5aaa1f0dca3305ce']]){
 const tab=await eda.dmt_EditorControl.openDocument(page);await eda.dmt_EditorControl.activateDocument(tab);
 if((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!==page)throw Error('Wrong page');
 const c=(await eda.sch_PrimitiveComponent.getAll('part')).find(c=>c.getState_Designator()===des);if(!c)throw Error('Missing inductor');
 const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 out.push({des,page,id:c.getState_PrimitiveId(),uniqueId:c.getState_UniqueId(),x:c.getState_X(),y:c.getState_Y(),rotation:c.getState_Rotation(),supplierId:c.getState_SupplierId(),pins:pins.map(q=>({number:q.getState_PinNumber(),x:q.getState_X(),y:q.getState_Y(),rotation:q.getState_Rotation()})),wires:(await eda.sch_PrimitiveWire.getAll()).map(q=>({id:q.getState_PrimitiveId(),net:q.getState_Net(),line:q.getState_Line()})),source:await eda.sys_FileManager.getDocumentSource()});
}return out;
"""
(p/'inspect_a_inductors_before_replace.js').write_text(script,encoding='utf-8')
(p/'selected_compact_a_inductor.json').write_text(json.dumps(dev,ensure_ascii=False,indent=2),encoding='utf-8')
calc={'vin_max_V':32,'fsw_min_Hz':110000,'L_nominal_H':22e-6,'L_tolerance_min_factor':.8,'L_bias_screening_factor':.7,'max_continuous_A':5,'dc_resistance_max_ohm':.045,'rated_rms_A_typical_40K_rise':6.5,'saturation_A_typical_30pct_drop':10}
effective_L=22e-6*.8*.7
delta=32/(4*effective_L*110000)
calc.update({'screened_L_H':effective_L,'worst_buck_delta_I_pp_A':delta,'peak_at_5A_A':5+delta/2,'rms_at_5A_A':(25+delta**2/12)**.5,'copper_loss_at_5A_max_25C_W':(25+delta**2/12)*.045,'limitations':['30 percent bias drop is a screening assumption, not a guaranteed curve at operating temperature','Rated currents are typical at 25C; final thermal and fault-current validation remains','5A continuous output design budget; no Type-A 100W protocol promise']})
(p/'compact_a_inductor_selection.json').write_text(json.dumps({'selected_part':dev['supplierId'],'stock_observed':1673,'price_1_RMB':2.97,'minimum_order':1,'vendor_pdf':'https://atta.szlcsc.com/upload/public/pdf/source/20240103/3CA526AF9C9EA27CDB3ABCA223075033.pdf','calculation':calc},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(calc,ensure_ascii=False,indent=2))
