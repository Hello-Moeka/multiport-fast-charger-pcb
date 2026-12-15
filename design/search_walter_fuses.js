const queries=['6125F 8A','6125F 40A','1206T 8A','1206F 8A'];
const result=[];for(const query of queries)result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,10,1)});return result;
