const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pcbUuid = '075f3ef0b3d65f91';

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(500);

if (eda.pcb_PrimitivePour && eda.pcb_PrimitivePour.rebuildAllCopperRegions) {
  await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
} else if (eda.pcb_Document.rebuildAllCopperRegions) {
  await eda.pcb_Document.rebuildAllCopperRegions();
}
await sleep(1500);

const saved = await eda.pcb_Document.save();
await sleep(800);

const ratlines = (eda.pcb_ManufactureData && eda.pcb_ManufactureData.getRatlines)
  ? await eda.pcb_ManufactureData.getRatlines()
  : (eda.pcb_Document.getRatlines ? await eda.pcb_Document.getRatlines() : []);
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcSummary = Array.isArray(drcRaw)
  ? drcRaw.map((cat) => ({
      name: cat.name,
      count: cat.count,
      subs: (cat.list || []).map((s) => ({ name: s.name, n: (s.list || []).length })),
    }))
  : drcRaw;

// Close PCB2 tab via getSplitScreenTree so disk --slim compaction is never overwritten
let closedTab = false;
try {
  const tree = await eda.dmt_EditorControl.getSplitScreenTree();
  const findTabs = (node, out = []) => {
    if (!node) return out;
    if (Array.isArray(node)) { for (const x of node) findTabs(x, out); return out; }
    if (node.tabId && (node.uuid === pcbUuid || node.documentUuid === pcbUuid || String(node.tabId).includes(pcbUuid))) {
      out.push(node.tabId);
    }
    if (Array.isArray(node.tabs)) findTabs(node.tabs, out);
    if (Array.isArray(node.children)) findTabs(node.children, out);
    return out;
  };
  const tids = findTabs(tree);
  for (const tid of tids) {
    await eda.dmt_EditorControl.closeDocument(tid);
    closedTab = true;
  }
  if (!closedTab && eda.dmt_EditorControl.getCurrentDocumentInfo) {
    const cur = await eda.dmt_EditorControl.getCurrentDocumentInfo();
    if (cur && cur.tabId) {
      await eda.dmt_EditorControl.closeDocument(cur.tabId);
      closedTab = true;
    }
  }
} catch (e) {}

return {
  ok: true,
  saved,
  closedTab,
  ratlineCount: Array.isArray(ratlines) ? ratlines.length : (ratlines?.total ?? ratlines?.items?.length ?? ratlines),
  ratlinesSample: Array.isArray(ratlines) ? ratlines.slice(0, 10) : (ratlines?.items || []).slice(0, 10),
  drcSummary,
};
