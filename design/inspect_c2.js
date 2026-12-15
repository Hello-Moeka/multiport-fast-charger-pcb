const tab=await eda.dmt_EditorControl.openDocument('6f2bc2cb0ba04d1f');await eda.dmt_EditorControl.activateDocument(tab);
return {wires:await eda.sch_PrimitiveWire.getAll(),parts:(await eda.sch_PrimitiveComponent.getAll('part')).map(c=>({designator:c.getState_Designator(),name:c.getState_Name()}))};
