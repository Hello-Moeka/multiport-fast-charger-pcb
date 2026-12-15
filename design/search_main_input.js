const queries=['XT90PW-M','LM74700QDBVRQ1','CSD19536KCS','SM8S36A'];
const result=[];for(const query of queries)result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,5,1)});return result;
