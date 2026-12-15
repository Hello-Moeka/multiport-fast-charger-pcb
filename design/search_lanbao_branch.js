const result=[];for(const query of ['1032SF8A','1032SF5A','1032SF6.3A','1032SF40A'])result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,5,1)});return result;
