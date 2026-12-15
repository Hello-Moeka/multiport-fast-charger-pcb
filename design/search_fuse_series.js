const result=[];for(const query of ['6125F','6125SF','1206F','1206T'])result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,60,1)});return result;
