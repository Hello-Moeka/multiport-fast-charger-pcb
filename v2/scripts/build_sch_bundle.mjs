import fs from 'node:fs';
import path from 'node:path';

const root = 'e:/OpenCode/多口快充模块pcb设计/v2/scripts';
const lib = fs.readFileSync(path.join(root, 'sch_lib.js'), 'utf8');
const targets = process.argv.slice(2);
for (const name of targets) {
  const src = fs.readFileSync(path.join(root, name), 'utf8');
  const outName = '_run_' + name;
  fs.writeFileSync(path.join(root, outName), lib + '\n\n// === ' + name + ' ===\n' + src, 'utf8');
  console.log('Built', outName);
}
