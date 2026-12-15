const project = await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const queries = ['LM5164DDA', 'TPS26630PWP', 'USB4145', 'XAL1510-103', '0805 448K', '0805 49.9K', '0805 2.2nF', '68uH', '4P 2.54'];
const results = [];
for (const q of queries) results.push({query:q, matches:await eda.lib_Device.search(q, undefined, undefined, undefined, 8, 1)});
return results;
