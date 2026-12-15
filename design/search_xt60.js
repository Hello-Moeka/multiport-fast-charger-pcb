const result=[];
for(const query of ['XT60PW-M.G.Y','XT60PB-M.G.Y','XT60H-M.G.Y','XT60PW-M'])result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,3,1)});
return result;
