const project = await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== '9738253053884a1583b39f06d1abb31a' && project?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Unexpected active project');
if (project.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') await eda.dmt_Project.openProject('90cd93fd22eb4eec8737e57b1e9c960c');
return {opened:true};
