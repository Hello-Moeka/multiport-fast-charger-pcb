const queries=['6125SF 8A','0451008.MRL','0451006.3MRL','1206T 8A','1032SF 40A'];
const result=[];for(const query of queries)result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,8,1)});return result;
