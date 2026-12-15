const result=[];
for(const query of ['SMCJ33A','C6112656','RC0805FR-0710KL','C28323'])result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,5,1)});
return result;
