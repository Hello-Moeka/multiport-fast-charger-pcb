// Prepared only. Do not run until the prior native routing operation is cancelled/finished.
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const proposal={"plans": [{"net": "C3_BST", "source": "U301", "target": "C312", "width_mm": 0.18, "via_diameter_mm": 0.4, "via_drill_mm": 0.2, "segments": [{"layer": 1, "a": [11.75, 64.05000000000001], "b": [11.100000000000001, 64.0], "direction": [-1, 0]}, {"layer": 2, "a": [11.100000000000001, 64.0], "b": [11.15, 64.35000000000001], "direction": [0, 1]}, {"layer": 1, "a": [11.75004, 64.05117999999999], "b": [11.75, 64.05000000000001], "direction": null}, {"layer": 2, "a": [11.15, 64.35000000000001], "b": [11.150599999999999, 64.3509], "direction": null}], "vias": [[11.100000000000001, 64.0]], "length_mm": 1.0077359742676024}, {"net": "C3_VDD3V3", "source": "U301", "target": "C310", "width_mm": 0.18, "via_diameter_mm": 0.4, "via_drill_mm": 0.2, "segments": [{"layer": 1, "a": [11.75, 64.85000000000001], "b": [11.700000000000001, 65.45], "direction": [0, 1]}, {"layer": 2, "a": [11.700000000000001, 65.45], "b": [11.200000000000001, 66.5], "direction": [-1, 1]}, {"layer": 1, "a": [11.75004, 64.84873999999999], "b": [11.75, 64.85000000000001], "direction": null}, {"layer": 2, "a": [11.200000000000001, 66.5], "b": [11.19886, 66.49973999999999], "direction": null}], "vias": [[11.700000000000001, 65.45]], "length_mm": 1.767479971940252}, {"net": "C3_VDD5", "source": "U301", "target": "C311", "width_mm": 0.18, "via_diameter_mm": 0.4, "via_drill_mm": 0.2, "segments": [{"layer": 1, "a": [12.8, 65.5], "b": [12.8, 66.05], "direction": [0, 1]}, {"layer": 2, "a": [12.8, 66.05], "b": [13.1, 66.75], "direction": [0, 1]}, {"layer": 1, "a": [12.799059999999999, 65.49897999999999], "b": [12.8, 65.5], "direction": null}, {"layer": 2, "a": [13.1, 66.75], "b": [13.098780000000001, 66.7512], "direction": null}], "vias": [[12.8, 66.05]], "length_mm": 1.3146756507051989}, {"net": "C3_HG", "source": "U301", "target": "Q301", "width_mm": 0.18, "via_diameter_mm": 0.4, "via_drill_mm": 0.2, "segments": [{"layer": 1, "a": [11.75, 63.25], "b": [11.25, 63.3], "direction": [-1, 0]}, {"layer": 1, "a": [11.25, 63.3], "b": [10.75, 63.55], "direction": [-1, 1]}, {"layer": 1, "a": [10.75, 63.55], "b": [10.600000000000001, 63.7], "direction": [-1, 1]}, {"layer": 1, "a": [10.600000000000001, 63.7], "b": [10.600000000000001, 63.9], "direction": [0, 1]}, {"layer": 1, "a": [10.600000000000001, 63.9], "b": [9.7, 64.65], "direction": [-1, 1]}, {"layer": 1, "a": [11.75004, 63.251079999999995], "b": [11.75, 63.25], "direction": null}, {"layer": 1, "a": [9.7, 64.65], "b": [9.700259999999998, 64.6557], "direction": null}], "vias": [], "length_mm": 2.651966928403141}], "remove": ["5f22802a686231a9", "9fd016ca8c16c940", "576356fcd4ed133c"]};
const oldLines=await eda.pcb_PrimitiveLine.getAll();
for(const id of proposal.remove){const line=oldLines.find(l=>l.getState_PrimitiveId()===id);if(line&&!line.getState_Net().endsWith('_HG'))throw Error('Unexpected replacement net');}
const present=proposal.remove.filter(id=>oldLines.some(l=>l.getState_PrimitiveId()===id));
if(present.length)await eda.pcb_PrimitiveLine.delete(present);
const created=[];
for(const n of proposal.plans){
 const existingVias=await eda.pcb_PrimitiveVia.getAll(n.net);
 for(const [x,y] of n.vias){
  if(existingVias.some(v=>Math.hypot(v.getState_X()*.0254-x,v.getState_Y()*.0254-y)<.003))continue;
  const via=await eda.pcb_PrimitiveVia.create(n.net,x/.0254,y/.0254,n.via_drill_mm/.0254,n.via_diameter_mm/.0254);
  if(!via)throw Error('Via failed');created.push({net:n.net,type:'via',id:via.getState_PrimitiveId()});
 }
 const existingLines=await eda.pcb_PrimitiveLine.getAll(n.net);
 for(const s of n.segments){
  if(Math.hypot(s.a[0]-s.b[0],s.a[1]-s.b[1])<.003)continue;
  if(existingLines.some(l=>l.getState_Layer()===s.layer&&Math.max(Math.abs(l.getState_StartX()*.0254-s.a[0]),Math.abs(l.getState_StartY()*.0254-s.a[1]),Math.abs(l.getState_EndX()*.0254-s.b[0]),Math.abs(l.getState_EndY()*.0254-s.b[1]),Math.abs(l.getState_LineWidth()*.0254-n.width_mm))<.003))continue;
  const line=await eda.pcb_PrimitiveLine.create(n.net,s.layer,s.a[0]/.0254,s.a[1]/.0254,s.b[0]/.0254,s.b[1]/.0254,n.width_mm/.0254,false);
  if(!line)throw Error('Line failed');created.push({net:n.net,type:'line',id:line.getState_PrimitiveId()});
 }
}
await eda.pcb_Document.save();return {removed:present,created};
