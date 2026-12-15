const project = await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Not working project');
const results = [];
for (const query of ['TPS26631PWPR','CSD18540Q5B','2N7002BK','RC0805FR-073K16L','RC0805FR-074K22L','RC0805FR-0718KL','RC0805FR-07475KL','RC0805FR-0733K2L','RC0805FR-07590KL','RC0805FR-0721K5L','RC0805FR-07634KL','RC0805FR-0730K1L','CC0805KRX7R9BB223','CGA5L3X7R2A105K160AB']) results.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,5,1)});
return results;
