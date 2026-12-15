const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const r3 = (v) => Math.round(v * 1000) / 1000;

const pcbUuid = '79e1dd1d493ba9a1';
const PLACEMENT = {"C101":{"x_mm":29.05,"y_mm":87.2,"rot":0,"layer":1},"C103":{"x_mm":38.92,"y_mm":92.05,"rot":0,"layer":1},"C104":{"x_mm":38.92,"y_mm":82.35,"rot":180,"layer":1},"C105":{"x_mm":42.65,"y_mm":89.45,"rot":90,"layer":1},"C106":{"x_mm":69.55,"y_mm":87.2,"rot":0,"layer":1},"C107":{"x_mm":76.35,"y_mm":90.4,"rot":90,"layer":1},"C108":{"x_mm":76.35,"y_mm":84.0,"rot":90,"layer":1},"C109":{"x_mm":80.1,"y_mm":92.0,"rot":0,"layer":1},"C110":{"x_mm":33.8,"y_mm":92.72,"rot":0,"layer":1},"C111":{"x_mm":24.6,"y_mm":81.68,"rot":0,"layer":1},"C112":{"x_mm":42.65,"y_mm":84.95,"rot":270,"layer":1},"C113":{"x_mm":35.25,"y_mm":89.35,"rot":90,"layer":1},"C115":{"x_mm":35.25,"y_mm":85.05,"rot":90,"layer":1},"C116":{"x_mm":24.6,"y_mm":92.72,"rot":0,"layer":1},"C117":{"x_mm":88.5,"y_mm":83.75,"rot":0,"layer":1},"C118":{"x_mm":89.8,"y_mm":91.6,"rot":90,"layer":1},"C121":{"x_mm":84.3,"y_mm":83.35,"rot":0,"layer":1},"C123":{"x_mm":52.21,"y_mm":85.25,"rot":270,"layer":1},"C1402":{"x_mm":11.5,"y_mm":90.0,"rot":0,"layer":1},"C1403":{"x_mm":11.5,"y_mm":94.0,"rot":0,"layer":1},"C1404":{"x_mm":11.2,"y_mm":81.0,"rot":90,"layer":1},"C1405":{"x_mm":11.2,"y_mm":34.5,"rot":90,"layer":1},"C201":{"x_mm":29.05,"y_mm":74.1,"rot":0,"layer":1},"C203":{"x_mm":38.92,"y_mm":78.95,"rot":0,"layer":1},"C204":{"x_mm":38.92,"y_mm":69.25,"rot":180,"layer":1},"C205":{"x_mm":42.65,"y_mm":76.35,"rot":90,"layer":1},"C206":{"x_mm":69.55,"y_mm":74.1,"rot":0,"layer":1},"C207":{"x_mm":76.35,"y_mm":77.3,"rot":90,"layer":1},"C208":{"x_mm":76.35,"y_mm":70.9,"rot":90,"layer":1},"C209":{"x_mm":80.1,"y_mm":78.9,"rot":0,"layer":1},"C210":{"x_mm":33.8,"y_mm":79.62,"rot":0,"layer":1},"C211":{"x_mm":24.6,"y_mm":68.58,"rot":0,"layer":1},"C212":{"x_mm":42.65,"y_mm":71.85,"rot":270,"layer":1},"C213":{"x_mm":35.25,"y_mm":76.25,"rot":90,"layer":1},"C215":{"x_mm":35.25,"y_mm":71.95,"rot":90,"layer":1},"C216":{"x_mm":24.6,"y_mm":79.62,"rot":0,"layer":1},"C217":{"x_mm":88.5,"y_mm":70.65,"rot":0,"layer":1},"C218":{"x_mm":89.8,"y_mm":78.5,"rot":90,"layer":1},"C221":{"x_mm":84.3,"y_mm":70.25,"rot":0,"layer":1},"C223":{"x_mm":52.21,"y_mm":72.15,"rot":270,"layer":1},"C301":{"x_mm":29.05,"y_mm":61.0,"rot":0,"layer":1},"C303":{"x_mm":38.92,"y_mm":65.85,"rot":0,"layer":1},"C304":{"x_mm":38.92,"y_mm":56.15,"rot":180,"layer":1},"C305":{"x_mm":42.65,"y_mm":63.25,"rot":90,"layer":1},"C306":{"x_mm":69.55,"y_mm":61.0,"rot":0,"layer":1},"C307":{"x_mm":76.35,"y_mm":64.2,"rot":90,"layer":1},"C308":{"x_mm":76.35,"y_mm":57.8,"rot":90,"layer":1},"C309":{"x_mm":80.1,"y_mm":65.8,"rot":0,"layer":1},"C310":{"x_mm":33.8,"y_mm":66.52,"rot":0,"layer":1},"C311":{"x_mm":24.6,"y_mm":55.48,"rot":0,"layer":1},"C312":{"x_mm":42.65,"y_mm":58.75,"rot":270,"layer":1},"C313":{"x_mm":35.25,"y_mm":63.15,"rot":90,"layer":1},"C315":{"x_mm":35.25,"y_mm":58.85,"rot":90,"layer":1},"C316":{"x_mm":24.6,"y_mm":66.52,"rot":0,"layer":1},"C317":{"x_mm":88.5,"y_mm":57.55,"rot":0,"layer":1},"C318":{"x_mm":89.8,"y_mm":65.4,"rot":90,"layer":1},"C321":{"x_mm":84.3,"y_mm":57.15,"rot":0,"layer":1},"C323":{"x_mm":52.21,"y_mm":59.05,"rot":270,"layer":1},"C401":{"x_mm":29.05,"y_mm":47.9,"rot":0,"layer":1},"C403":{"x_mm":38.92,"y_mm":52.75,"rot":0,"layer":1},"C404":{"x_mm":38.92,"y_mm":43.05,"rot":180,"layer":1},"C405":{"x_mm":42.65,"y_mm":50.15,"rot":90,"layer":1},"C406":{"x_mm":69.55,"y_mm":47.9,"rot":0,"layer":1},"C407":{"x_mm":76.35,"y_mm":51.1,"rot":90,"layer":1},"C408":{"x_mm":76.35,"y_mm":44.7,"rot":90,"layer":1},"C409":{"x_mm":80.1,"y_mm":52.7,"rot":0,"layer":1},"C410":{"x_mm":33.8,"y_mm":53.42,"rot":0,"layer":1},"C411":{"x_mm":24.6,"y_mm":42.38,"rot":0,"layer":1},"C412":{"x_mm":42.65,"y_mm":45.65,"rot":270,"layer":1},"C413":{"x_mm":35.25,"y_mm":50.05,"rot":90,"layer":1},"C415":{"x_mm":35.25,"y_mm":45.75,"rot":90,"layer":1},"C416":{"x_mm":24.6,"y_mm":53.42,"rot":0,"layer":1},"C417":{"x_mm":88.5,"y_mm":44.45,"rot":0,"layer":1},"C418":{"x_mm":89.8,"y_mm":52.3,"rot":90,"layer":1},"C421":{"x_mm":84.3,"y_mm":44.05,"rot":0,"layer":1},"C423":{"x_mm":52.21,"y_mm":45.95,"rot":270,"layer":1},"C501":{"x_mm":29.05,"y_mm":32.6,"rot":0,"layer":1},"C503":{"x_mm":38.92,"y_mm":37.45,"rot":0,"layer":1},"C504":{"x_mm":38.92,"y_mm":27.75,"rot":180,"layer":1},"C505":{"x_mm":42.65,"y_mm":34.85,"rot":90,"layer":1},"C506":{"x_mm":74.15,"y_mm":32.6,"rot":0,"layer":1},"C507":{"x_mm":81.05,"y_mm":35.8,"rot":90,"layer":1},"C508":{"x_mm":81.05,"y_mm":29.4,"rot":90,"layer":1},"C509":{"x_mm":81.05,"y_mm":39.5,"rot":0,"layer":1},"C510":{"x_mm":27.0,"y_mm":25.65,"rot":0,"layer":1},"C511":{"x_mm":35.15,"y_mm":30.45,"rot":90,"layer":1},"C512":{"x_mm":42.65,"y_mm":30.35,"rot":270,"layer":1},"C513":{"x_mm":35.15,"y_mm":34.75,"rot":90,"layer":1},"C515":{"x_mm":33.8,"y_mm":39.55,"rot":0,"layer":1},"C516":{"x_mm":27.0,"y_mm":39.55,"rot":0,"layer":1},"C519":{"x_mm":89.1,"y_mm":27.1,"rot":90,"layer":1},"C522":{"x_mm":74.0,"y_mm":25.8,"rot":0,"layer":1},"C523":{"x_mm":52.27,"y_mm":30.65,"rot":270,"layer":1},"C601":{"x_mm":29.05,"y_mm":15.6,"rot":0,"layer":1},"C603":{"x_mm":38.92,"y_mm":20.45,"rot":0,"layer":1},"C604":{"x_mm":38.92,"y_mm":10.75,"rot":180,"layer":1},"C605":{"x_mm":42.65,"y_mm":17.85,"rot":90,"layer":1},"C606":{"x_mm":74.15,"y_mm":15.6,"rot":0,"layer":1},"C607":{"x_mm":81.05,"y_mm":18.8,"rot":90,"layer":1},"C608":{"x_mm":81.05,"y_mm":12.4,"rot":90,"layer":1},"C609":{"x_mm":81.05,"y_mm":22.5,"rot":0,"layer":1},"C610":{"x_mm":27.0,"y_mm":8.65,"rot":0,"layer":1},"C611":{"x_mm":35.15,"y_mm":13.45,"rot":90,"layer":1},"C612":{"x_mm":42.65,"y_mm":13.35,"rot":270,"layer":1},"C613":{"x_mm":35.15,"y_mm":17.75,"rot":90,"layer":1},"C615":{"x_mm":33.8,"y_mm":22.55,"rot":0,"layer":1},"C616":{"x_mm":27.0,"y_mm":22.55,"rot":0,"layer":1},"C619":{"x_mm":89.1,"y_mm":10.1,"rot":90,"layer":1},"C622":{"x_mm":74.0,"y_mm":8.8,"rot":0,"layer":1},"C623":{"x_mm":52.27,"y_mm":13.65,"rot":270,"layer":1},"C701":{"x_mm":8.4,"y_mm":24.88,"rot":90,"layer":1},"C702":{"x_mm":11.8,"y_mm":24.88,"rot":90,"layer":1},"C703":{"x_mm":17.6,"y_mm":4.9,"rot":90,"layer":1},"C704":{"x_mm":14.6,"y_mm":20.0,"rot":0,"layer":1},"C705":{"x_mm":8.6,"y_mm":12.2,"rot":90,"layer":1},"C706":{"x_mm":3.1,"y_mm":17.5,"rot":0,"layer":1},"C707":{"x_mm":3.1,"y_mm":15.4,"rot":0,"layer":1},"D101":{"x_mm":92.5,"y_mm":82.75,"rot":90,"layer":1},"D102":{"x_mm":96.2,"y_mm":82.75,"rot":90,"layer":1},"D1401":{"x_mm":6.8,"y_mm":70.0,"rot":180,"layer":1},"D201":{"x_mm":92.5,"y_mm":69.65,"rot":90,"layer":1},"D202":{"x_mm":96.2,"y_mm":69.65,"rot":90,"layer":1},"D301":{"x_mm":92.5,"y_mm":56.55,"rot":90,"layer":1},"D302":{"x_mm":96.2,"y_mm":56.55,"rot":90,"layer":1},"D401":{"x_mm":92.5,"y_mm":43.45,"rot":90,"layer":1},"D402":{"x_mm":96.2,"y_mm":43.45,"rot":90,"layer":1},"D501":{"x_mm":89.1,"y_mm":31.8,"rot":90,"layer":1},"D601":{"x_mm":89.1,"y_mm":14.8,"rot":90,"layer":1},"F1001":{"x_mm":22.0,"y_mm":61.0,"rot":90,"layer":1},"F1101":{"x_mm":22.0,"y_mm":47.9,"rot":90,"layer":1},"F1201":{"x_mm":22.0,"y_mm":32.6,"rot":90,"layer":1},"F1301":{"x_mm":22.0,"y_mm":15.6,"rot":90,"layer":1},"F1401":{"x_mm":9.2,"y_mm":62.0,"rot":0,"layer":1},"F801":{"x_mm":22.0,"y_mm":87.2,"rot":90,"layer":1},"F901":{"x_mm":22.0,"y_mm":74.1,"rot":90,"layer":1},"J101":{"x_mm":94.3,"y_mm":87.2,"rot":0,"layer":1},"J1401":{"x_mm":12.4,"y_mm":50.0,"rot":90,"layer":1},"J201":{"x_mm":94.3,"y_mm":74.1,"rot":0,"layer":1},"J301":{"x_mm":94.3,"y_mm":61.0,"rot":0,"layer":1},"J401":{"x_mm":94.3,"y_mm":47.9,"rot":0,"layer":1},"J501":{"x_mm":94.2,"y_mm":32.6,"rot":270,"layer":1},"J601":{"x_mm":94.2,"y_mm":15.6,"rot":270,"layer":1},"J701":{"x_mm":11.8,"y_mm":4.0,"rot":0,"layer":1},"L101":{"x_mm":58.85,"y_mm":87.2,"rot":0,"layer":1},"L201":{"x_mm":58.85,"y_mm":74.1,"rot":0,"layer":1},"L301":{"x_mm":58.85,"y_mm":61.0,"rot":0,"layer":1},"L401":{"x_mm":58.85,"y_mm":47.9,"rot":0,"layer":1},"L501":{"x_mm":61.15,"y_mm":32.6,"rot":0,"layer":1},"L601":{"x_mm":61.15,"y_mm":15.6,"rot":0,"layer":1},"L701":{"x_mm":13.7,"y_mm":11.0,"rot":180,"layer":1},"Q101":{"x_mm":47.4,"y_mm":84.1,"rot":90,"layer":1},"Q102":{"x_mm":47.4,"y_mm":90.3,"rot":270,"layer":1},"Q103":{"x_mm":85.85,"y_mm":91.2,"rot":180,"layer":1},"Q201":{"x_mm":47.4,"y_mm":71.0,"rot":90,"layer":1},"Q202":{"x_mm":47.4,"y_mm":77.2,"rot":270,"layer":1},"Q203":{"x_mm":85.85,"y_mm":78.1,"rot":180,"layer":1},"Q301":{"x_mm":47.4,"y_mm":57.9,"rot":90,"layer":1},"Q302":{"x_mm":47.4,"y_mm":64.1,"rot":270,"layer":1},"Q303":{"x_mm":85.85,"y_mm":65.0,"rot":180,"layer":1},"Q401":{"x_mm":47.4,"y_mm":44.8,"rot":90,"layer":1},"Q402":{"x_mm":47.4,"y_mm":51.0,"rot":270,"layer":1},"Q403":{"x_mm":85.85,"y_mm":51.9,"rot":180,"layer":1},"Q501":{"x_mm":47.4,"y_mm":29.5,"rot":90,"layer":1},"Q502":{"x_mm":47.4,"y_mm":35.7,"rot":270,"layer":1},"Q504":{"x_mm":88.2,"y_mm":37.8,"rot":90,"layer":1},"Q601":{"x_mm":47.4,"y_mm":12.5,"rot":90,"layer":1},"Q602":{"x_mm":47.4,"y_mm":18.7,"rot":270,"layer":1},"Q604":{"x_mm":88.2,"y_mm":20.8,"rot":90,"layer":1},"R101":{"x_mm":80.1,"y_mm":86.0,"rot":90,"layer":1},"R103":{"x_mm":33.8,"y_mm":81.68,"rot":0,"layer":1},"R104":{"x_mm":84.3,"y_mm":85.45,"rot":0,"layer":1},"R105":{"x_mm":52.21,"y_mm":89.2,"rot":270,"layer":1},"R1401":{"x_mm":15.3,"y_mm":68.5,"rot":0,"layer":1},"R1402":{"x_mm":15.3,"y_mm":71.5,"rot":0,"layer":1},"R201":{"x_mm":80.1,"y_mm":72.9,"rot":90,"layer":1},"R203":{"x_mm":33.8,"y_mm":68.58,"rot":0,"layer":1},"R204":{"x_mm":84.3,"y_mm":72.35,"rot":0,"layer":1},"R205":{"x_mm":52.21,"y_mm":76.1,"rot":270,"layer":1},"R301":{"x_mm":80.1,"y_mm":59.8,"rot":90,"layer":1},"R303":{"x_mm":33.8,"y_mm":55.48,"rot":0,"layer":1},"R304":{"x_mm":84.3,"y_mm":59.25,"rot":0,"layer":1},"R305":{"x_mm":52.21,"y_mm":63.0,"rot":270,"layer":1},"R401":{"x_mm":80.1,"y_mm":46.7,"rot":90,"layer":1},"R403":{"x_mm":33.8,"y_mm":42.38,"rot":0,"layer":1},"R404":{"x_mm":84.3,"y_mm":46.15,"rot":0,"layer":1},"R405":{"x_mm":52.21,"y_mm":49.9,"rot":270,"layer":1},"R501":{"x_mm":84.85,"y_mm":30.6,"rot":90,"layer":1},"R503":{"x_mm":33.8,"y_mm":25.65,"rot":0,"layer":1},"R504":{"x_mm":47.4,"y_mm":25.25,"rot":0,"layer":1},"R505":{"x_mm":52.27,"y_mm":34.6,"rot":270,"layer":1},"R506":{"x_mm":43.2,"y_mm":25.0,"rot":0,"layer":1},"R507":{"x_mm":39.1,"y_mm":40.2,"rot":0,"layer":1},"R601":{"x_mm":84.85,"y_mm":13.6,"rot":90,"layer":1},"R603":{"x_mm":33.8,"y_mm":8.65,"rot":0,"layer":1},"R604":{"x_mm":47.4,"y_mm":8.25,"rot":0,"layer":1},"R605":{"x_mm":52.27,"y_mm":17.6,"rot":270,"layer":1},"R606":{"x_mm":43.2,"y_mm":8.0,"rot":0,"layer":1},"R607":{"x_mm":39.1,"y_mm":23.2,"rot":0,"layer":1},"R701":{"x_mm":4.0,"y_mm":24.4,"rot":90,"layer":1},"R702":{"x_mm":5.9,"y_mm":12.5,"rot":90,"layer":1},"R703":{"x_mm":3.75,"y_mm":12.5,"rot":270,"layer":1},"R704":{"x_mm":3.1,"y_mm":19.6,"rot":0,"layer":1},"RT101":{"x_mm":67.0,"y_mm":80.65,"rot":0,"layer":1},"RT201":{"x_mm":67.0,"y_mm":67.55,"rot":0,"layer":1},"RT301":{"x_mm":67.0,"y_mm":54.45,"rot":0,"layer":1},"RT401":{"x_mm":67.0,"y_mm":41.35,"rot":0,"layer":1},"RT501":{"x_mm":51.4,"y_mm":25.1,"rot":0,"layer":1},"RT601":{"x_mm":51.4,"y_mm":8.1,"rot":0,"layer":1},"TP101":{"x_mm":63.5,"y_mm":96.35,"rot":0,"layer":1},"TP102":{"x_mm":66.04,"y_mm":96.35,"rot":0,"layer":1},"TP103":{"x_mm":68.58,"y_mm":96.35,"rot":0,"layer":1},"TP104":{"x_mm":71.12,"y_mm":96.35,"rot":0,"layer":1},"TP105":{"x_mm":73.66,"y_mm":96.35,"rot":0,"layer":1},"TP201":{"x_mm":49.5,"y_mm":96.35,"rot":0,"layer":1},"TP202":{"x_mm":52.04,"y_mm":96.35,"rot":0,"layer":1},"TP203":{"x_mm":54.58,"y_mm":96.35,"rot":0,"layer":1},"TP204":{"x_mm":57.12,"y_mm":96.35,"rot":0,"layer":1},"TP205":{"x_mm":59.66,"y_mm":96.35,"rot":0,"layer":1},"TP301":{"x_mm":35.5,"y_mm":96.35,"rot":0,"layer":1},"TP302":{"x_mm":38.04,"y_mm":96.35,"rot":0,"layer":1},"TP303":{"x_mm":40.58,"y_mm":96.35,"rot":0,"layer":1},"TP304":{"x_mm":43.12,"y_mm":96.35,"rot":0,"layer":1},"TP305":{"x_mm":45.66,"y_mm":96.35,"rot":0,"layer":1},"TP401":{"x_mm":21.5,"y_mm":96.35,"rot":0,"layer":1},"TP402":{"x_mm":24.04,"y_mm":96.35,"rot":0,"layer":1},"TP403":{"x_mm":26.58,"y_mm":96.35,"rot":0,"layer":1},"TP404":{"x_mm":29.12,"y_mm":96.35,"rot":0,"layer":1},"TP405":{"x_mm":31.66,"y_mm":96.35,"rot":0,"layer":1},"U101":{"x_mm":38.9,"y_mm":87.2,"rot":270,"layer":1},"U201":{"x_mm":38.9,"y_mm":74.1,"rot":270,"layer":1},"U301":{"x_mm":38.9,"y_mm":61.0,"rot":270,"layer":1},"U401":{"x_mm":38.9,"y_mm":47.9,"rot":270,"layer":1},"U501":{"x_mm":39.1,"y_mm":32.6,"rot":270,"layer":1},"U601":{"x_mm":39.1,"y_mm":15.6,"rot":270,"layer":1},"U701":{"x_mm":7.8,"y_mm":18.3,"rot":180,"layer":1}};

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(2000);

const comps = await eda.pcb_PrimitiveComponent.getAll();
const byDes = {};
for (const c of comps) {
  const des = c.getState_Designator ? c.getState_Designator() : '';
  if (des) byDes[des] = c;
}

const missing = [];
let modified = 0;
const modErrors = [];

for (const [des, p] of Object.entries(PLACEMENT)) {
  const c = byDes[des];
  if (!c) {
    missing.push(des);
    continue;
  }
  const cid = c.getState_PrimitiveId();
  const x = Number((p.x_mm * MM_TO_MIL).toFixed(2));
  const y = Number((p.y_mm * MM_TO_MIL).toFixed(2));
  try {
    await eda.pcb_PrimitiveComponent.modify(cid, {
      layer: 1,
      x,
      y,
      rotation: p.rot,
    });
    modified++;
  } catch (e) {
    modErrors.push({ des, err: String(e) });
  }
}

const saved = await eda.pcb_Document.save();
await sleep(1500);

// Re-read and verify
const compsAfter = await eda.pcb_PrimitiveComponent.getAll();
const byDesAfter = {};
for (const c of compsAfter) {
  const des = c.getState_Designator ? c.getState_Designator() : '';
  if (des) byDesAfter[des] = c;
}

const mismatches = [];
const extra = [];
for (const des of Object.keys(byDesAfter)) {
  if (!PLACEMENT[des]) extra.push(des);
}
for (const [des, p] of Object.entries(PLACEMENT)) {
  const c = byDesAfter[des];
  if (!c) continue;
  const ax = r3(c.getState_X() * MIL_TO_MM);
  const ay = r3(c.getState_Y() * MIL_TO_MM);
  const arot = ((Math.round(c.getState_Rotation()) % 360) + 360) % 360;
  const alay = c.getState_Layer();
  const trot = ((p.rot % 360) + 360) % 360;
  if (Math.abs(ax - p.x_mm) > 0.05 || Math.abs(ay - p.y_mm) > 0.05 || arot !== trot || alay !== 1) {
    mismatches.push({ des, target: p, actual: { x_mm: ax, y_mm: ay, rot: arot, layer: alay } });
  }
}

const layers = await eda.pcb_Layer.getAllLayers();
const stackup = await eda.pcb_Layer.getStackup();
const drcCfg = await eda.pcb_Drc.getCurrentRuleConfiguration();

const apiMethods = {
  pcb_Layer: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_Layer)),
  pcb_Drc: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_Drc)),
  pcb_PrimitiveLine: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitiveLine)),
  pcb_PrimitiveVia: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitiveVia)),
  pcb_PrimitivePour: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitivePour)),
  pcb_PrimitiveRegion: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitiveRegion)),
};

return {
  totalCompsInPcb: compsAfter.length,
  plannedCount: Object.keys(PLACEMENT).length,
  modified,
  missing,
  extra,
  modErrors,
  mismatches,
  saved,
  layers: layers.map((l) => ({ id: l.id, name: l.name, type: l.type, use: l.use, lock: l.lock })),
  stackup,
  drcCfgKeys: drcCfg ? Object.keys(drcCfg) : null,
  drcCfg,
  apiMethods,
};
