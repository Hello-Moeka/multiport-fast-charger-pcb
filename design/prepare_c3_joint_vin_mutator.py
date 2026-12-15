from pathlib import Path
p=Path('design');s=(p/'build_c1_joint_vin_mutator.py').read_text(encoding='utf-8').replace('c1_complete_vin_joint_plan.json','c3_complete_vin_joint_plan.json').replace('c1_joint_vin_offline_verified.json','c3_joint_vin_offline_verified.json').replace('apply_c1_joint_vin.js','apply_c3_joint_vin.js').replace('C1_','C3_').replace('U101.22','U301.22').replace('!==444','!==431').replace('!==580','!==582').replace('!==133','!==143')
s=s.replace("'C3_HG','C3_GATE','C3_BST','C3_SW'","'C3_HG','C3_GATE','C3_BST','C3_SW','GND'")
needle="for(const t of r.trims){const f=await"
guard="const bc=await eda.pcb_PrimitiveComponent.get(r.bypass.id);if(!bc||bc.getState_Designator()!==r.bypass.des||bc.getState_Layer()!==2||Math.abs(bc.getState_X()*.0254-r.bypass.old_xy[0])>.001||Math.abs(bc.getState_Y()*.0254-r.bypass.old_xy[1])>.001)throw Error('Bypass guard');\n"
s=s.replace(needle,guard+needle)
s=s.replace("for(const t of r.trims){if", "if(!await eda.pcb_PrimitiveComponent.modify(r.bypass.id,{x:r.bypass.new_xy[0]/.0254,y:r.bypass.new_xy[1]/.0254,rotation:r.bypass.rotation}))throw Error('Bypass move');\nfor(const v of r.extra_vias)if(!await eda.pcb_PrimitiveVia.create(v.net,v.xy[0]/.0254,v.xy[1]/.0254,.3/.0254,.5/.0254,0,null,{topSolderMask:-.3/.0254,bottomSolderMask:-.3/.0254},false))throw Error('Ground via');\nfor(const t of r.trims){if")
(p/'build_c3_joint_vin_mutator.py').write_text(s,encoding='utf-8')
