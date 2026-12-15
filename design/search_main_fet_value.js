const result=[];
for(const query of ['HY4008W','HY4008','HYG025N10','STP110N10F7'])result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,4,1)});
return result;
