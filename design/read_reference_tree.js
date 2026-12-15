const project = await eda.dmt_Project.getCurrentProjectInfo();
const document = await eda.dmt_SelectControl.getCurrentDocumentInfo();
return { project: project ? { uuid: project.uuid, friendlyName: project.friendlyName, data: project.data } : null, document };
