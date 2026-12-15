import json,csv
from collections import defaultdict
from pathlib import Path
p=Path(__file__).resolve().parent
net=json.loads((p/'six_port_a_output_fixed.net.json').read_text(encoding='utf-8'))['components']
pcb={c['des']:c for c in json.loads((p/'pcb_a_output_corrected_verified.json').read_text(encoding='utf-8'))['result']['components']}
groups=defaultdict(list)
for c in net.values():groups[(c['props'].get('Supplier Part',''),c['props'].get('Manufacturer Part',''),c['props'].get('Value',''))].append(c['props']['Designator'])
rows=[]
for (sku,mfr,value),refs in groups.items():
 refs.sort(key=lambda d:(int(''.join(filter(str.isdigit,d))),d));status='库存及小批量价格待复核';stock=price=moq='';note='草稿，非采购下单清单'
 if sku=='C20415555':status='已核对自营现货及原厂额定，温升待样板验证';stock=1673;price=2.97;moq=1;note='22uH; Irms典型6.5A/Isat典型10A; DCR最大45mΩ，不能只按商城典型32mΩ算损耗'
 if sku=='C95970':status='有货；默认固件NTC曲线/门限未确认';stock=5890;price=.2703;moq=10;note='100kΩ; B25/50=4250K; 不可当成104AT精确等效'
 if sku=='C7497160':status='有货；外部NTC保护默认使能未确认';stock=23950;price=.2635;moq=10;note='10kΩ; B25/85=3435K'
 if sku=='C5291559':status='原方案无自营现货，已有同系列C5181332候选';note='C5181332/USB4145-03-0170-C自营803颗，1+¥10.24；同XY封装但外壳脚1.7mm，需核对1.6mm板焊接与实物强度后再冻结'
 if sku=='C720195':note='40A总保险价格偏高；替代须DC分断和浪涌配合依据'
 sample=pcb[refs[0]]
 rows.append({'立创编号':sku,'厂家型号':mfr,'值':value,'数量':len(refs),'位号':','.join(refs),'当前PCB封装':sample['footprint']['name'],'正面数量':sum(pcb[d]['layer']==1 for d in refs),'背面数量':sum(pcb[d]['layer']==2 for d in refs),'采购状态':status,'查价时自营现货':stock,'参考单价RMB':price,'起订量':moq,'备注':note})
rows.sort(key=lambda r:r['立创编号'])
with (p/'electrical_core_bom_draft.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
assert sum(r['数量'] for r in rows)==235
(p/'usb4145_0170_procurement_candidate.json').write_text(json.dumps({'candidate_lcsc':'C5181332','manufacturer_part':'USB4145-03-0170-C','stock_observed_chinese_self_operated':803,'price_1_RMB':10.24,'price_10_RMB':8.69,'current_formal_lcsc':'C5291559','rating_from_common_vendor_drawing':'48VDC, 5A collectively for VBUS','common_XY_footprint':True,'difference':'Shell stake S=1.70mm +0.10/-0.20; current formal 2.30mm','status':'Candidate only; preserve current formal source until routing operation is resolved and mechanical solder depth reviewed','limits':['1.6mm board thickness tolerance may leave shell stakes flush or recessed; prototype solder fill and insertion-force retention checks needed','Do not substitute 0.70mm shell stake option for this board']},ensure_ascii=False,indent=2),encoding='utf-8')
print('BOM groups',len(rows),'parts',sum(r['数量'] for r in rows))
