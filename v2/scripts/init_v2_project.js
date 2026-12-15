const projectUuid = await eda.dmt_Project.createProject(
  '六口快充模块_v2',
  'six-port-fast-charge-v2',
  undefined,
  undefined,
  '6-Port Independent Fast Charge Module v2 (4x SW3566H 140W + 2x SW3516H + LM5164)',
  undefined,
  EDMT_ProjectFileFormat.EPRJ3
);
if (!projectUuid) throw new Error('createProject returned undefined');

await new Promise(r => setTimeout(r, 1500));
await eda.dmt_Project.waitForReady(projectUuid).catch(() => {});

const opened = await eda.dmt_Project.openProject(projectUuid);
if (!opened) throw new Error('openProject returned false');
await new Promise(r => setTimeout(r, 1500));

const schUuid = await eda.dmt_Schematic.createSchematic();
if (!schUuid) throw new Error('createSchematic returned undefined');
await new Promise(r => setTimeout(r, 1200));
await eda.dmt_Schematic.modifySchematicName(schUuid, '六口快充原理图_v2');

let schInfo = await eda.dmt_Schematic.getSchematicInfo(schUuid);
const pageNames = [
  '01_Main_Input_Protection',
  '02_Port_C1_C2_SW3566H',
  '03_Port_C3_C4_SW3566H',
  '04_Port_A1_A2_SW3516H',
  '05_Aux_12V_Fan_LM5164'
];

const pageUuids = [schInfo.page[0].uuid];
for (let i = 1; i < pageNames.length; i++) {
  const pu = await eda.dmt_Schematic.createSchematicPage(schUuid);
  if (!pu) throw new Error('createSchematicPage failed at index ' + i);
  pageUuids.push(pu);
  await new Promise(r => setTimeout(r, 400));
}

await new Promise(r => setTimeout(r, 1000));
for (let i = 0; i < pageNames.length; i++) {
  await eda.dmt_Schematic.modifySchematicPageName(pageUuids[i], pageNames[i]);
  await new Promise(r => setTimeout(r, 300));
}

const pcbUuid = await eda.dmt_Pcb.createPcb();
if (!pcbUuid) throw new Error('createPcb returned undefined');
await new Promise(r => setTimeout(r, 1200));
await eda.dmt_Pcb.modifyPcbName(pcbUuid, '六口快充PCB_v2');

await new Promise(r => setTimeout(r, 1000));
const boardName = await eda.dmt_Board.createBoard(schUuid, pcbUuid);
await new Promise(r => setTimeout(r, 1200));
await eda.dmt_Project.waitForReady(projectUuid).catch(() => {});

const projInfo = await eda.dmt_Project.getCurrentProjectInfo();
const allBoards = await eda.dmt_Board.getAllBoardsInfo();
const finalSch = await eda.dmt_Schematic.getSchematicInfo(schUuid);
const finalPcb = await eda.dmt_Pcb.getPcbInfo(pcbUuid);

return {
  projectUuid,
  projInfo,
  boardName,
  allBoards,
  schematic: finalSch,
  pcb: finalPcb
};
