const before = await eda.dmt_Project.getCurrentProjectInfo();
if (before?.uuid !== '90cd93fd22eb4eec8737e57b1e9c960c') throw new Error('Current project changed; reference inspection stopped.');
const saved = await eda.sch_Document.save();
if (!saved) throw new Error('Could not save current schematic before reference inspection.');
const opened = await eda.dmt_Project.openProject('9738253053884a1583b39f06d1abb31a');
return { saved, opened, current: await eda.dmt_Project.getCurrentProjectInfo() };
