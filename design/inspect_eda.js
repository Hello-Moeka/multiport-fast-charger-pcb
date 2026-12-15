const project = await eda.dmt_Project.getCurrentProjectInfo();
const document = await eda.dmt_SelectControl.getCurrentDocumentInfo();
const searches = {};
for (const key of ['SW3566', 'SW3516H', 'TYPE-C 立式', 'USB-A 立式']) {
  searches[key] = await eda.lib_Device.search(key, undefined, undefined, undefined, 10, 1);
}
return { project, document, searches };
