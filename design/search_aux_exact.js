const keys = ['TPS26630', 'TPS26632', 'RC0805FR-07453KL', 'RC0805FR-0749K9L', 'RC0805FR-07100KL', 'RC0805FR-07360KL', 'CC0805KRX7R9BB222', 'CC0805KRX7R9BB332', 'CC0805JRNPO9BN560', 'TMK325B7226KMHT', 'CGA6N3X7R2A225K230AB', 'MSS1246T-683', '2.54-1*4P'];
const results=[];
for (const key of keys) results.push({query:key,matches:await eda.lib_Device.search(key, undefined, undefined, undefined, 5, 1)});
return results;
