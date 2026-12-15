const currentSource = await eda.sys_FileManager.getDocumentSource();
const reference = await eda.dmt_Project.getProjectInfo('9738253053884a1583b39f06d1abb31a');
const controller = await eda.lib_Device.getByLcscIds('C5444674');
return { currentSource, reference, controller };
