const p=await eda.dmt_Project.getCurrentProjectInfo();
if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const queries=['SM8S36CA','MIDI 58V 40A','0299040','156.5611.5401','SMCJ36CA','63V 470uF'];
const result=[];
for(const query of queries)result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,5,1)});
return result;
