import json
import pathlib

PLAN_PATH = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\project\v2_placement_plan.json")
OUT_JS = pathlib.Path(r"e:\OpenCode\多口快充模块pcb设计\v2\scripts\apply_v2_placement.js")

plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
compact_plan = {
    des: {
        "x_mm": round(float(v["x_mm"]), 4),
        "y_mm": round(float(v["y_mm"]), 4),
        "rot": int(v["rot"]),
        "layer": int(v.get("layer", 1)),
    }
    for des, v in sorted(plan.items())
}

js_template = f"""const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MIL_TO_MM = 0.0254;
const MM_TO_MIL = 1.0 / MIL_TO_MM;
const r3 = (v) => Math.round(v * 1000) / 1000;

const pcbUuid = '79e1dd1d493ba9a1';
const PLACEMENT = {json.dumps(compact_plan, ensure_ascii=False, separators=(',', ':'))};

await eda.dmt_EditorControl.openDocument(pcbUuid);
await sleep(2000);

const comps = await eda.pcb_PrimitiveComponent.getAll();
const byDes = {{}};
for (const c of comps) {{
  const des = c.getState_Designator ? c.getState_Designator() : '';
  if (des) byDes[des] = c;
}}

const missing = [];
let modified = 0;
const modErrors = [];

for (const [des, p] of Object.entries(PLACEMENT)) {{
  const c = byDes[des];
  if (!c) {{
    missing.push(des);
    continue;
  }}
  const cid = c.getState_PrimitiveId();
  const x = Number((p.x_mm * MM_TO_MIL).toFixed(2));
  const y = Number((p.y_mm * MM_TO_MIL).toFixed(2));
  try {{
    await eda.pcb_PrimitiveComponent.modify(cid, {{
      layer: 1,
      x,
      y,
      rotation: p.rot,
    }});
    modified++;
  }} catch (e) {{
    modErrors.push({{ des, err: String(e) }});
  }}
}}

const saved = await eda.pcb_Document.save();
await sleep(1500);

// Re-read and verify
const compsAfter = await eda.pcb_PrimitiveComponent.getAll();
const byDesAfter = {{}};
for (const c of compsAfter) {{
  const des = c.getState_Designator ? c.getState_Designator() : '';
  if (des) byDesAfter[des] = c;
}}

const mismatches = [];
const extra = [];
for (const des of Object.keys(byDesAfter)) {{
  if (!PLACEMENT[des]) extra.push(des);
}}
for (const [des, p] of Object.entries(PLACEMENT)) {{
  const c = byDesAfter[des];
  if (!c) continue;
  const ax = r3(c.getState_X() * MIL_TO_MM);
  const ay = r3(c.getState_Y() * MIL_TO_MM);
  const arot = ((Math.round(c.getState_Rotation()) % 360) + 360) % 360;
  const alay = c.getState_Layer();
  const trot = ((p.rot % 360) + 360) % 360;
  if (Math.abs(ax - p.x_mm) > 0.05 || Math.abs(ay - p.y_mm) > 0.05 || arot !== trot || alay !== 1) {{
    mismatches.push({{ des, target: p, actual: {{ x_mm: ax, y_mm: ay, rot: arot, layer: alay }} }});
  }}
}}

const layers = await eda.pcb_Layer.getAllLayers();
const stackup = await eda.pcb_Layer.getStackup();
const drcCfg = await eda.pcb_Drc.getCurrentRuleConfiguration();

const apiMethods = {{
  pcb_Layer: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_Layer)),
  pcb_Drc: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_Drc)),
  pcb_PrimitiveLine: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitiveLine)),
  pcb_PrimitiveVia: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitiveVia)),
  pcb_PrimitivePour: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitivePour)),
  pcb_PrimitiveRegion: Object.getOwnPropertyNames(Object.getPrototypeOf(eda.pcb_PrimitiveRegion)),
}};

return {{
  totalCompsInPcb: compsAfter.length,
  plannedCount: Object.keys(PLACEMENT).length,
  modified,
  missing,
  extra,
  modErrors,
  mismatches,
  saved,
  layers: layers.map((l) => ({{ id: l.id, name: l.name, type: l.type, use: l.use, lock: l.lock }})),
  stackup,
  drcCfgKeys: drcCfg ? Object.keys(drcCfg) : null,
  drcCfg,
  apiMethods,
}};
"""

OUT_JS.write_text(js_template, encoding="utf-8")
print(f"Wrote {{OUT_JS}} with {{len(compact_plan)}} components")
