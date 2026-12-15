const result=[];
for(const query of ['0456040','LCB60PB','XT120PW','AS150UPB','EEUFR1J471','SM8S36CA_C967382'])result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,5,1)});
return result;
