const project=await eda.dmt_Project.getCurrentProjectInfo();
const document=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c' || document?.uuid !== 'fbf1394b3f9c5b81') throw new Error('Not working PCB');
const before=await eda.sys_FileManager.getDocumentSource();
const records=before.trim().split('\n').map(l=>({head:JSON.parse(l.split('||')[0])}));
if (records.some(r=>['LINE','PAD','VIA','COMPONENT','POLY','FILL','REGION','POUR','STRING','ARC'].includes(r.head.type))) throw new Error('PCB is no longer empty');
let ticket=Math.max(...records.map(r=>r.head.ticket||0));
let suffix='';
const factor=1/0.0254;
for (const [x1,y1,x2,y2] of [[0,0,100,0],[100,0,100,100],[100,100,0,100],[0,100,0,0]]) {
 const head={type:'LINE',id:crypto.randomUUID().replaceAll('-','').slice(0,16),ticket:++ticket};
 const body={partitionId:null,groupId:0,locked:false,zIndex:ticket,netName:'',layerId:11,startX:x1*factor,startY:y1*factor,endX:x2*factor,endY:y2*factor,width:10};
 suffix+=JSON.stringify(head)+'||'+JSON.stringify(body)+'|\n';
}
const applied=await eda.sys_FileManager.setDocumentSource(before.trim()+'\n'+suffix);
if (!applied) return {applied:false};
const after=await eda.sys_FileManager.getDocumentSource();
const lines=after.split('\n').filter(l=>l.startsWith('{"type":"LINE"'));
if (lines.length!==4) { await eda.sys_FileManager.setDocumentSource(before); throw new Error('Outline not retained; restored backup'); }
const saved=await eda.pcb_Document.save();
return {applied,saved,edgeCount:lines.length,source:after};
