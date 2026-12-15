// Prepared only. Do not run until the prior native routing operation is cancelled/finished.
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='fbf1394b3f9c5b81'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const proposal={"plans": [{"net": "C2_BST", "source": "U201", "target": "C212", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [44.05, 29.8], "b": [43.1, 29.8], "direction": [-1, 0]}, {"layer": 2, "a": [43.1, 29.8], "b": [42.25, 30.1], "direction": [-1, 0]}, {"layer": 1, "a": [44.051219999999994, 29.79928], "b": [44.05, 29.8], "direction": null}, {"layer": 2, "a": [42.25, 30.1], "b": [42.25036, 30.099], "direction": null}], "vias": [[43.1, 29.8]], "length_mm": 1.8538672609717977}, {"net": "C2_VDD3V3", "source": "U201", "target": "C210", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [44.05, 30.6], "b": [44.05, 30.75], "direction": [0, 1]}, {"layer": 2, "a": [44.05, 30.75], "b": [43.5, 32.25], "direction": [0, 1]}, {"layer": 1, "a": [44.051219999999994, 30.59938], "b": [44.05, 30.6], "direction": null}, {"layer": 2, "a": [43.5, 32.25], "b": [43.50004, 32.25038], "direction": null}], "vias": [[44.05, 30.75]], "length_mm": 1.7494051331620957}, {"net": "C2_VDD5", "source": "U201", "target": "C211", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [45.1, 31.250000000000004], "b": [45.1, 31.900000000000002], "direction": [0, 1]}, {"layer": 2, "a": [45.1, 31.900000000000002], "b": [45.4, 32.5], "direction": [1, 1]}, {"layer": 1, "a": [45.10023999999999, 31.249619999999997], "b": [45.1, 31.250000000000004], "direction": null}, {"layer": 2, "a": [45.4, 32.5], "b": [45.39996, 32.4993], "direction": null}], "vias": [[45.1, 31.900000000000002]], "length_mm": 1.3219709792767382}, {"net": "C2_HG", "source": "U201", "target": "Q201", "width_mm": 0.18, "via_diameter_mm": 0.5, "via_drill_mm": 0.3, "segments": [{"layer": 1, "a": [44.050000000000004, 29.000000000000004], "b": [43.400000000000006, 29.000000000000004], "direction": [-1, 0]}, {"layer": 2, "a": [43.400000000000006, 29.000000000000004], "b": [43.6, 29.400000000000002], "direction": [0, 1]}, {"layer": 2, "a": [43.6, 29.400000000000002], "b": [43.6, 30.200000000000003], "direction": [0, 1]}, {"layer": 2, "a": [43.6, 30.200000000000003], "b": [43.1, 31.050000000000004], "direction": [-1, 1]}, {"layer": 2, "a": [43.1, 31.050000000000004], "b": [42.5, 31.250000000000004], "direction": [-1, 0]}, {"layer": 1, "a": [42.5, 31.250000000000004], "b": [42.0, 30.400000000000002], "direction": [-1, -1]}, {"layer": 1, "a": [44.051219999999994, 28.99918], "b": [44.050000000000004, 29.000000000000004], "direction": null}, {"layer": 1, "a": [42.0, 30.400000000000002], "b": [41.9989, 30.406339999999997], "direction": null}], "vias": [[43.400000000000006, 29.000000000000004], [42.5, 31.250000000000004]], "length_mm": 4.509882104182279}], "remove": ["8b65e9badc266379", "c82551791b19340c", "d2fade9d11806cb0"]};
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
