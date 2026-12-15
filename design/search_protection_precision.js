const results=[];
for (const query of ['RT0805BRD07475KL','RT0805BRD0720K5L','RT0805BRD07634KL','RT0805BRD0722K6L','CGA6N3X7R2A225K230AB','RC0805FR-07100KL','RC0805FR-0730K1L']) results.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,3,1)});
return results;
