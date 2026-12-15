const queries=['2512-24FR005','RC0805FR-072KL'];
const searches=[];
for(const query of queries)searches.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,6,1)});
const exact=await eda.lib_Device.getByLcscIds(['C22394177','C5346323','C3911658'],undefined,true);
return {searches,exact};
