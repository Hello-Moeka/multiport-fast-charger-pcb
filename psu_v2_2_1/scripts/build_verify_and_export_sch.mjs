import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const ROOT = 'e:/OpenCode/多口快充模块pcb设计/psu_v2_2_1';
const CLI = `${ROOT}/scripts/build_lceda_cli.mjs`;
const SESSION = process.env.LCEDA_SESSION || '9784eb94-facd-48da-9094-3bbdb69f4768';

const rawOut = execFileSync(
  process.execPath,
  [CLI, 'call', 'invoke', `--session=${SESSION}`, `--codeFile=${ROOT}/scripts/build_sch_export_job.js`, '--timeout=120000'],
  { encoding: 'utf8', maxBuffer: 100 * 1024 * 1024 }
);

const parsed = JSON.parse(rawOut);
if (!parsed.ok) {
  console.error('Invoke failed:', JSON.stringify(parsed, null, 2));
  process.exit(1);
}

const { drcRes, netlist, renders } = parsed.data;

// Save Netlist
const nlPath = `${ROOT}/project/psu_v2_2_1_schematic_netlist.json`;
fs.writeFileSync(nlPath, JSON.stringify(netlist, null, 2), 'utf8');
console.log('Saved netlist ->', nlPath, 'components:', Object.keys(netlist.components || {}).length);

// Save Renders
fs.mkdirSync(`${ROOT}/renders`, { recursive: true });
const fileMap = {
  P1_EMI_PFC: 'sch_p1_emi_pfc.png',
  P2_LLC_Power: 'sch_p2_llc_power.png',
  P3_SR_Output_OVP: 'sch_p3_sr_output_ovp.png',
  P4_Aux_Fan_Ctrl: 'sch_p4_aux_fan_ctrl.png',
};
for (const r of renders) {
  const fn = fileMap[r.pageName] || `${r.pageName}.png`;
  const outPath = `${ROOT}/renders/${fn}`;
  fs.writeFileSync(outPath, Buffer.from(r.base64, 'base64'));
  console.log('Saved render ->', outPath, `(${r.size} bytes)`);
}

// Validate .esch2 files with format.validate
const eschDir = `${ROOT}/project/高压功率板_850W_v2_2/sch/Schematic2`;
const formatResults = [];
for (const pg of ['P1_EMI_PFC', 'P2_LLC_Power', 'P3_SR_Output_OVP', 'P4_Aux_Fan_Ctrl']) {
  const fpath = `${eschDir}/${pg}.esch2`;
  const valRaw = execFileSync(
    process.execPath,
    [CLI, 'call', 'format.validate', `--file=${fpath}`, '--lenient=true'],
    { encoding: 'utf8' }
  );
  const valObj = JSON.parse(valRaw);
  formatResults.push({ page: pg, ok: valObj.data?.ok ?? valObj.ok, summary: valObj.data?.summary });
}

const summary = {
  drcResult: drcRes,
  drcCount: Array.isArray(drcRes) ? drcRes.length : (typeof drcRes === 'boolean' ? (drcRes ? 0 : -1) : -1),
  componentCount: Object.keys(netlist.components || {}).length,
  formatResults,
};
fs.writeFileSync(`${ROOT}/project/sch_drc_and_format_report.json`, JSON.stringify(summary, null, 2), 'utf8');
console.log('=== SCHEMATIC DRC & FORMAT SUMMARY ===');
console.log(JSON.stringify(summary, null, 2));
