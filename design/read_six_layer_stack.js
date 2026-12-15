const p=await eda.dmt_Project.getCurrentProjectInfo();if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const props={numberOfLayers:6,substrateMaterial:'Common'};
const defaultName=await eda.pcb_Layer.getDefaultPhysicalStackingConfigurationName(props);
const configurations=await eda.pcb_Layer.getAllPhysicalStackingConfigurations(props);
return {defaultName,configurations,overwriteAvailable:typeof eda.pcb_Layer.overwriteCurrentPhysicalStackingConfiguration==='function',currentAvailable:typeof eda.pcb_Layer.getCurrentPhysicalStackingConfiguration==='function'};
