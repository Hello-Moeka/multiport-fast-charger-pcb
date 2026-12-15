const keys=['SRP1038A-680M', 'MSS1246', 'MSS1278-683', 'TPS26631PWPR', 'TPS26633PWPR', 'HDR-M-2.54_1x4'];
const results=[];
for (const key of keys) results.push({query:key,matches:await eda.lib_Device.search(key, undefined, undefined, undefined, 6, 1)});
return results;
