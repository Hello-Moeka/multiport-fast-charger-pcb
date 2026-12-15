const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const cur = await eda.pcb_Drc.getCurrentRuleConfiguration();
if (!cur || !cur.config) {
  throw new Error('Could not load current rule configuration');
}

const cfg = JSON.parse(JSON.stringify(cur.config));

// 1. Via Size: JLCPCB 6-layer (0.25mm / 0.50mm min, 0.30mm / 0.60mm default)
cfg.Physics['Via Size'].viaSize.form.viaInnerdiameterMin = 0.25;
cfg.Physics['Via Size'].viaSize.form.viaOuterdiameterMin = 0.50;
cfg.Physics['Via Size'].viaSize.form.viaInnerdiameterDefault = 0.30;
cfg.Physics['Via Size'].viaSize.form.viaOuterdiameterDefault = 0.60;

// 2. Track min/default (4 mil min, 8 mil default)
if (cfg.Physics?.Track?.copperThickness1oz?.form?.data?.['1']) {
  cfg.Physics.Track.copperThickness1oz.form.data['1'].minValue = 0.102;
  cfg.Physics.Track.copperThickness1oz.form.data['1'].defaultValue = 0.203;
}

// 3. Copper/Plane Zone clearances in Safe Spacing (row/col index 7 = Copper/Plane Zone -> 0.203mm / 8mil)
const ss = cfg.Spacing?.['Safe Spacing']?.copperThickness1oz?.tables?.['1']?.content;
if (ss && ss[7]) {
  for (let i = 0; i < ss[7].length; i++) {
    ss[7][i] = 0.203;
  }
  for (let r = 8; r < ss.length; r++) {
    if (ss[r] && ss[r].length > 7) ss[r][7] = 0.203;
  }
}

const ok1 = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);
await sleep(500);
const after = await eda.pcb_Drc.getCurrentRuleConfiguration();
const saved = await eda.pcb_Document.save();
await sleep(800);

return {
  ok1: ok1 ?? 'returned_undefined',
  nameAfter: after?.name,
  viaAfter: after?.config?.Physics?.['Via Size']?.viaSize?.form,
  trackAfter: after?.config?.Physics?.Track?.copperThickness1oz?.form?.data?.['1'],
  copperZoneClrRow7: after?.config?.Spacing?.['Safe Spacing']?.copperThickness1oz?.tables?.['1']?.content?.[7],
  saved,
};
