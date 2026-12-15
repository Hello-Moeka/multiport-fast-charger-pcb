const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const queries=['CL32B106KBJNNNE','CL32B226KBJNNNE','GRM32ER71H226KE15L','GRM32ER71H106KA12L','104AT-2','104AT','CC0805JRNPO9BN331','RC0805JR-070RL'];
const result=[];
for(const query of queries)result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,6,1)});
return result;
