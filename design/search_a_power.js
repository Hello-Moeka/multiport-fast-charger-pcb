const project=await eda.dmt_Project.getCurrentProjectInfo();if(project?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const queries=['SW3516H','2512 5mΩ','XAL1510-223MED','XAL1510-223MEB','USB-C31-A-D-VT-CS1','USB-A-SA05-D','USB-A 5A 立式','104AT','103AT-2'];
const searches=[];
for(const query of queries)searches.push({query,matches:await eda.lib_Device.search(query,undefined,undefined,undefined,6,1)});
return searches;
