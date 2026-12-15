const results=[];
for(const query of ['EEUFR1H101','HDR-M_2.54_1x2P']) results.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,4,1)});
return results;
