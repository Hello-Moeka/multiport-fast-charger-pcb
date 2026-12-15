const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw new Error('Not working project');
const queries=['SW3566H','XAL1010-103MED','2512 3mΩ','220uF 50V 固态','0805 1uF 50V X7R','0805 100nF 50V X7R','0805 330pF 50V','0805 100pF 50V','0805 20k','0805 100k NTC','PESD5V0S1BA'];
const result=[];
for(const query of queries)result.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,6,1)});
return result;
