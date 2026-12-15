const tab=await eda.dmt_EditorControl.openDocument('82a8e1e205742c45');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='82a8e1e205742c45'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong notes page');
const updates={
 'b5bc3db4764309e3':'外部DC输入工作点31.5V，板端稳态31～32V；电源限流≤40A，瞬态与浪涌待实测。',
 '201ec9aae567dd89':'板框上限100×100mm，尽量缩小并优先长方形；最多六铜层、目标1.6mm，叠层未冻结。',
 '1da4ba46ba86771d':'优先贴片全部顶面；六颗快充QFN与功率器件同面。必要时背面仅少量阻容，普通阻容优先0805。',
 'd6c1b7fd390bcc25':'六路独立转换、六只分支保险及总保险、12V风扇已绘制；PCB已同步233器件，尚未布局布线。',
 '9863fcee64bd88b9':'装配：先顶面贴片加热台回流，再装通孔电容/插座。仍需叠层、布局布线、ERC/DRC和热/浪涌实测。',
 '42645a1ccfdcd3ef':'验收目标：六口正常同时工作及逐口USB插拔不互扰。已取消反接和支路电子保护，短路可能拖低母线。'
};
const applied=[];
for(const [id,content] of Object.entries(updates)){
 const t=await eda.sch_PrimitiveText.get(id);if(!t)throw Error('Missing note '+id);
 t.setState_Content(content);await t.done();applied.push(id);await new Promise(r=>setTimeout(r,300));
}
await eda.sch_Document.save();return {applied};
