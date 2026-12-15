const queries=['C136390','C49305064','JFC2410-1500TS','JFC2410-2400TS','0452008.MRL'];
const result=[];
for(const query of queries)result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,5,1)});
return result;
