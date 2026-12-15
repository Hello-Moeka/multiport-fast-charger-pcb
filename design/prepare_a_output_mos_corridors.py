from pathlib import Path
p=Path('design');s=(p/'plan_six_output_mos_drain_copper.py').read_text(encoding='utf-8')
s=s.replace('copper_output_ground_completed.json','copper_c_sampling_positive_connected.json').replace('pcb_a_output_corrected_verified.json','pcb_c_output_mos_current.json').replace('for i in range(1,7):','for i in range(5,7):')
s=s.replace("foreign=[o for o in objects if o['net']!=net]", "oldv=[o for o in objects if o['des']=='fill' and o['net']==port+'_VOUT' and o['layers']==[2]];oldids={o['id'] for o in oldv};foreign=[o for o in objects if o['net']!=net and o.get('id') not in oldids]")
needle="plans.append({'port':port,'net':net,'vias':vias,'fills':"
insert="""vregion=union_all([o['shape'] for o in oldv]).difference(selected[1][1].buffer(.275,quad_segs=4))
 vtargets=[o['center'] for o in objects if o['net']==port+'_VOUT' and o.get('number') and 2 in o['layers'] and o['des'] in [f'R{i}01',f'C{i}06',f'C{i}07',f'C{i}08']]
 vvids=json.loads((p/f'vout_filter_{port}_response.json').read_text(encoding='utf-8'))['result']['created'][:9];vtargets += [[v['x']*.0254,v['y']*.0254] for v in state['vias'] if v['id'] in vvids]
 vselected=[q for q in pieces(vregion) if all(q.covers(Point(t)) for t in vtargets)]
 if len(vselected)!=1:fails.append((port,'VOUT cut interrupts filter'));continue
 vpolys=[[list(xy) for xy in q.exterior.coords] for q in noholes(vselected[0])]
 """
s=s.replace(needle,insert+"plans.append({'port':port,'net':net,'replace_vout':sorted(oldids),'vout_polys':vpolys,'vias':vias,'fills':")
s=s.replace('six_output_mos_drain_proposal.json','a_output_mos_corridor_proposal.json')
needle='const created=[];for(const [x,y] of r.vias)'
replacement="const created=[];for(const id of r.replace_vout){const f=await eda.pcb_PrimitiveFill.get(id);if(!f||f.getState_Net()!==r.port+'_VOUT'||f.getState_Layer()!==2)throw Error('VOUT changed');await eda.pcb_PrimitiveFill.delete(id);}for(const q of r.vout_polys){const s=[q[0][0]/.0254,q[0][1]/.0254,'L',...q.slice(1).flatMap(x=>x.map(v=>v/.0254))];const f=await eda.pcb_PrimitiveFill.create(2,eda.pcb_MathPolygon.createPolygon(s),r.port+'_VOUT',0,0,false);if(!f)throw Error('VOUT fill');created.push(f.getState_PrimitiveId());}for(const [x,y] of r.vias)"
s=s.replace(needle,replacement).replace('apply_output_mos_drain_','apply_a_output_mos_corridor_')
(p/'plan_a_output_mos_corridors.py').write_text(s,encoding='utf-8')
