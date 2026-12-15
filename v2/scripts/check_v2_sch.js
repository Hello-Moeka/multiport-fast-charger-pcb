const projectId = '099b35b41b11c63c3bf0769109bce07031c7da3442f615eecf2baf4883ecb4a0';
const p1Uuid = '1bf57b82c95745ad';

await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 25000 });
const tabId = await eda.dmt_EditorControl.openDocument(p1Uuid);
await new Promise((r) => setTimeout(r, 2000));

const drc = await eda.sch_Drc.check(true, false, true);
const nlStr = await eda.sch_Netlist.getNetlist('JLCEDA');
const netlist = typeof nlStr === 'string' ? JSON.parse(nlStr) : nlStr;
const compCount = Object.keys(netlist.components || {}).length;

return {
  drcCount: drc.length,
  compCount,
  drc,
  netlist,
};
