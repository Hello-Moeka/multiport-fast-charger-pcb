import fs from 'node:fs';
import { execFileSync } from 'node:child_process';

const SESSION = process.env.LCEDA_SESSION || '3174561e-82ec-4996-b881-a5f141185d40';
const pageFile = process.argv[2];
if (!pageFile) throw new Error('Usage: node build_exec_sch_page.mjs <page_js_file>');

const libCode = fs.readFileSync('e:/OpenCode/多口快充模块pcb设计/psu_v2_2/scripts/build_sch_lib.js', 'utf8');
const pageCode = fs.readFileSync(pageFile, 'utf8');
const combinedPath = 'e:/OpenCode/多口快充模块pcb设计/psu_v2_2/project/_tmp_exec_page.js';
fs.writeFileSync(combinedPath, libCode + '\n' + pageCode, 'utf8');

const out = execFileSync(
  process.execPath,
  [
    'e:/OpenCode/多口快充模块pcb设计/psu_v2_2/scripts/build_lceda_cli.mjs',
    'call',
    'invoke',
    `--session=${SESSION}`,
    `--codeFile=${combinedPath}`,
    '--timeout=90000',
  ],
  { encoding: 'utf8', maxBuffer: 50 * 1024 * 1024 }
);
console.log(out);
