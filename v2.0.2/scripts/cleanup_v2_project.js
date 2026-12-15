const schUuid = '81e28df3b9723211';
const pcbUuid = '79e1dd1d493ba9a1';
const pageIds = [
  '1bf57b82c95745ad',
  '85db77160de580c5',
  '2a7d9b1c7c84efd6',
  '19a517f34505176e',
  '8f2da9ab92bab852'
];
const pageNames = [
  '01_Main_Input_Protection',
  '02_Port_C1_C2_SW3566H',
  '03_Port_C3_C4_SW3566H',
  '04_Port_A1_A2_SW3516H',
  '05_Aux_12V_Fan_LM5164'
];

await eda.dmt_Board.deleteBoard('Board1').catch(() => false);
await eda.dmt_Schematic.modifySchematicName(schUuid, '六口快充原理图_v2');
await eda.dmt_Pcb.modifyPcbName(pcbUuid, '六口快充PCB_v2');
for (let i = 0; i < pageIds.length; i++) {
  await eda.dmt_Schematic.modifySchematicPageName(pageIds[i], pageNames[i]);
}
await new Promise(r => setTimeout(r, 1200));

const proj = await eda.dmt_Project.getCurrentProjectInfo();
const boards = await eda.dmt_Board.getAllBoardsInfo();
const sch = await eda.dmt_Schematic.getSchematicInfo(schUuid);
const pcb = await eda.dmt_Pcb.getPcbInfo(pcbUuid);
return { proj, boards, sch, pcb };
