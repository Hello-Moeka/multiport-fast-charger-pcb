const results=[];
for(const query of ['RT0805BRD07619KL','RT0805BRD0722K1L','2N7002BK,215','C3040107','RC0805FR-0718K2L']) results.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,3,1)});
return results;
