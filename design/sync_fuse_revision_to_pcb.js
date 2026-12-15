const tab=await eda.dmt_EditorControl.openDocument('fbf1394b3f9c5b81');await eda.dmt_EditorControl.activateDocument(tab);
const d=await eda.dmt_SelectControl.getCurrentDocumentInfo();if(d?.uuid!=='fbf1394b3f9c5b81'||d.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong PCB');
const before=await eda.pcb_PrimitiveComponent.getAll();if(![233,308].includes(before.length))throw Error('Unexpected PCB count; inspect before synchronization');
return {beforeParts:before.length,dialogOpened:await eda.pcb_Document.importChanges('af6e4dffceb39746'),note:'Import dialog must be applied, then verify native PCB state'};
