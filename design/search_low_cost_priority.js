const result=[];
for(const query of ['C428722','C720195','EG2132','HCM1A1010-100','CSHB1265-220','C6358489','C3911658'])result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,4,1)});
return result;
