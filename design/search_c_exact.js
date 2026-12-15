const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const ids=['C86513','C5291559','C6358489','C323766','C6112656'];
const exact=await eda.lib_Device.getByLcscIds(ids,undefined,true);
const queries=['CL21B105KBFNNNE','CL21A106KPFNNNE','CC0805KRX7R9BB104','CC0805KRX7R9BB222','CC0805JRNPO9BN101','CC0805JRNPO9BN331','RC0805FR-07510RL','RC0805FR-0720KL','NTCG203NH104JT1','PA50V220M10x12','EEHZA1H221P','50SVPF220M'];
const searches=[];
for(const q of queries)searches.push({query:q,matches:await eda.lib_Device.search(q,undefined,undefined,undefined,6,1)});
return {exact,searches};
