// Prepared only. Do not run until the prior native routing operation is cancelled/finished.
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const proposal={"plans": [{"net": "C1_BST", "source": "U101", "target": "C112", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [11.75, 29.8], "b": [10.8, 29.8], "direction": [-1, 0]}, {"layer": 2, "a": [10.8, 29.8], "b": [9.950000000000001, 30.1], "direction": [-1, 0]}, {"layer": 1, "a": [11.75004, 29.79928], "b": [11.75, 29.8], "direction": null}, {"layer": 2, "a": [9.950000000000001, 30.1], "b": [9.94918, 30.099], "direction": null}], "vias": [[10.8, 29.8]], "length_mm": 1.8534021421739182}, {"net": "C1_VDD3V3", "source": "U101", "target": "C110", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [11.75, 30.6], "b": [11.75, 30.75], "direction": [0, 1]}, {"layer": 2, "a": [11.75, 30.75], "b": [11.200000000000001, 32.25], "direction": [0, 1]}, {"layer": 1, "a": [11.75004, 30.59938], "b": [11.75, 30.6], "direction": null}, {"layer": 2, "a": [11.200000000000001, 32.25], "b": [11.19886, 32.25038], "direction": null}], "vias": [[11.75, 30.75]], "length_mm": 1.7494774853605908}, {"net": "C1_VDD5", "source": "U101", "target": "C111", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [12.8, 31.250000000000004], "b": [12.8, 31.900000000000002], "direction": [0, 1]}, {"layer": 2, "a": [12.8, 31.900000000000002], "b": [13.1, 32.5], "direction": [1, 1]}, {"layer": 1, "a": [12.799059999999999, 31.249619999999997], "b": [12.8, 31.250000000000004], "direction": null}, {"layer": 2, "a": [13.1, 32.5], "b": [13.098780000000001, 32.4993], "direction": null}], "vias": [[12.8, 31.900000000000002]], "length_mm": 1.323240852676189}, {"net": "C1_HG", "source": "U101", "target": "Q101", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [11.75, 29.000000000000004], "b": [11.100000000000001, 29.000000000000004], "direction": [-1, 0]}, {"layer": 2, "a": [11.100000000000001, 29.000000000000004], "b": [11.3, 29.400000000000002], "direction": [0, 1]}, {"layer": 2, "a": [11.3, 29.400000000000002], "b": [11.3, 30.200000000000003], "direction": [0, 1]}, {"layer": 2, "a": [11.3, 30.200000000000003], "b": [10.8, 31.050000000000004], "direction": [-1, 1]}, {"layer": 2, "a": [10.8, 31.050000000000004], "b": [10.2, 31.250000000000004], "direction": [-1, 0]}, {"layer": 1, "a": [10.2, 31.250000000000004], "b": [9.7, 30.400000000000002], "direction": [-1, -1]}, {"layer": 1, "a": [11.75004, 28.99918], "b": [11.75, 29.000000000000004], "direction": null}, {"layer": 1, "a": [9.7, 30.400000000000002], "b": [9.700259999999998, 30.406339999999997], "direction": null}], "vias": [[11.100000000000001, 29.000000000000004], [10.2, 31.250000000000004]], "length_mm": 4.50914372388599}], "remove": ["eb15d6937cda29eb", "872a747b4dd9477d", "490dca347d3594ca"]};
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
