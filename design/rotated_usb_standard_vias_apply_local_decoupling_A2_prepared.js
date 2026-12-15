// Prepared only. Do not run until the prior native routing operation is cancelled/finished.
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const proposal={"plans": [{"net": "A2_BST", "source": "U601", "target": "C612", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [76.5, 82.60000000000001], "b": [76.4, 82.75000000000001], "direction": [-1, 1]}, {"layer": 2, "a": [76.4, 82.75000000000001], "b": [75.75, 82.30000000000001], "direction": [-1, -1]}, {"layer": 1, "a": [76.4921, 82.60079999999999], "b": [76.5, 82.60000000000001], "direction": null}, {"layer": 2, "a": [75.75, 82.30000000000001], "b": [75.75042, 82.30108], "direction": null}], "vias": [[76.4, 82.75000000000001]], "length_mm": 0.979946174302689}, {"net": "A2_VDD", "source": "U601", "target": "C610", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [78.0, 83.30000000000001], "b": [77.95, 83.80000000000001], "direction": [-1, 1]}, {"layer": 1, "a": [77.95, 83.80000000000001], "b": [77.85, 83.9], "direction": [-1, 1]}, {"layer": 1, "a": [77.85, 83.9], "b": [76.55, 84.10000000000001], "direction": [-1, 0]}, {"layer": 2, "a": [76.55, 84.10000000000001], "b": [75.8, 84.45000000000002], "direction": [-1, 1]}, {"layer": 1, "a": [78.00086, 83.30692], "b": [78.0, 83.30000000000001], "direction": null}, {"layer": 2, "a": [75.8, 84.45000000000002], "b": [75.80122, 84.44992], "direction": null}], "vias": [[76.55, 84.10000000000001]], "length_mm": 2.7950529036331306}, {"net": "A2_VDRV", "source": "U601", "target": "C611", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [77.2, 83.30000000000001], "b": [77.05, 83.45000000000002], "direction": [-1, 1]}, {"layer": 2, "a": [77.05, 83.45000000000002], "b": [77.7, 84.70000000000002], "direction": [1, 1]}, {"layer": 1, "a": [77.20076, 83.30692], "b": [77.2, 83.30000000000001], "direction": null}, {"layer": 2, "a": [77.7, 84.70000000000002], "b": [77.70114, 84.69883999999999], "direction": null}], "vias": [[77.05, 83.45000000000002]], "length_mm": 1.62962033080905}], "remove": []};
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
