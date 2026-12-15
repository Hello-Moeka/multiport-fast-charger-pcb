const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('7a63fffd1e96f4ee');
await eda.dmt_EditorControl.activateDocument(tab);
const parts=await eda.sch_PrimitiveComponent.getAll('part');
if(parts.length!==35)throw Error('Component count changed');
const r=parts.find(c=>c.getState_Designator()==='R102');
if(!r||r.getState_X()!==1460||r.getState_Y()!==680)throw Error('R102 position changed');
const wires=await eda.sch_PrimitiveWire.getAll();
if(wires.length!==129)throw Error('Wire count changed');
// EDA merged two intersecting generated wires; 129 remain in this new page.
const deleted=await eda.sch_PrimitiveWire.delete(wires.map(w=>w.getState_PrimitiveId()));
if((await eda.sch_PrimitiveWire.getAll()).length)throw Error('Wires were not cleared');
r.setState_Y(750);await r.done();
const titleBlock=await eda.dmt_Schematic.modifySchematicPageTitleBlock(false,{Border:{value:'0'}});
const saved=await eda.sch_Document.save();
return {deleted,titleBlock,saved,component:r};
