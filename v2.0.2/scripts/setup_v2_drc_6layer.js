const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const multi = await eda.pcb_Drc.getRuleConfiguration('JLCPCB Capability(Multiple Layers Board)');
if (!multi || !multi.config) {
  throw new Error('Failed to load JLCPCB Capability(Multiple Layers Board)');
}

const ok = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(multi.config);
const curName = await eda.pcb_Drc.getCurrentRuleConfigurationName();
const curCfg = await eda.pcb_Drc.getCurrentRuleConfiguration();
const saved = await eda.pcb_Document.save();
await sleep(1200);

const drcRes = await eda.pcb_Drc.checkDetailed({ includeGroups: true });

const groupCounts = {};
let totalErrors = 0;
if (drcRes && drcRes.groups && Array.isArray(drcRes.groups)) {
  for (const g of drcRes.groups) {
    const cnt = Array.isArray(g.items) ? g.items.length : (g.count ?? 0);
    groupCounts[g.name || g.ruleName || 'unknown'] = cnt;
    totalErrors += cnt;
  }
} else if (drcRes && Array.isArray(drcRes.items)) {
  totalErrors = drcRes.items.length;
  for (const it of drcRes.items) {
    const k = it.ruleName || it.type || it.errorType || 'unknown';
    groupCounts[k] = (groupCounts[k] || 0) + 1;
  }
}

return {
  overwriteOk: ok,
  curName,
  saved,
  spacingSummary: {
    safeSpacing1oz: curCfg?.config?.Spacing?.['Safe Spacing']?.copperThickness1oz?.tables?.['1']?.content?.[0],
    hole2Hole: curCfg?.config?.Spacing?.['Other Spacing']?.otherClearance?.form?.hole2Hole,
    track1oz: curCfg?.config?.Physics?.Track?.copperThickness1oz?.form?.data?.['1'],
    viaSize: curCfg?.config?.Physics?.['Via Size']?.viaSize?.form,
    diffPair: curCfg?.config?.Physics?.['Differential Pair']?.differentialPair?.form,
    planeZone: curCfg?.config?.Plane?.['Plane Zone']?.innerPlane?.form,
    copperZone: curCfg?.config?.Plane?.['Copper Zone']?.copperRegion?.form,
  },
  drcResKeys: drcRes ? Object.keys(drcRes) : null,
  drcPassed: drcRes?.passed ?? null,
  totalErrors,
  groupCounts,
  sampleErrors: Array.isArray(drcRes?.items) ? drcRes.items.slice(0, 5) : null,
};
