const keys=['RC0805FR-0760K4L','RC0805FR-07220KL'];
const results=[];
for (const key of keys) results.push({query:key,matches:await eda.lib_Device.search(key, undefined, undefined, undefined, 4, 1)});
return results;
