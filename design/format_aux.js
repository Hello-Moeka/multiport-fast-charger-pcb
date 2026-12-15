const project=await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const tab=await eda.dmt_EditorControl.openDocument('51634129074cf8ec');
const values={U701:'LM5164DDAR',L701:'33uH / MSS1246',C701:'2.2uF / 100V',C702:'2.2uF / 100V',C703:'22uF / 25V',C704:'22uF / 25V',C705:'2.2nF / 50V',C706:'3.3nF / 50V',C707:'56pF / C0G',R701:'60.4k / 1%',R702:'453k / 1%',R703:'49.9k / 1%',R704:'220k / 1%',J701:'FAN / 1x4 / 2.54'};
for (const comp of await eda.sch_PrimitiveComponent.getAll('part')) {
 comp.setState_Name(values[comp.getState_Designator()]);
 await comp.done();
}
let labels=0;
for (const attr of await eda.sch_PrimitiveAttribute.getAll()) {
 if (attr.getState_Key()==='NET') {
  await eda.sch_PrimitiveAttribute.modify(attr,{valueVisible:true,keyVisible:false,fontSize:5});
  labels++;
 }
}
const saved=await eda.sch_Document.save();
const zoomed=await eda.dmt_EditorControl.zoomToRegion(0,1400,-50,950,tab);
return {saved,labels,zoomed};
