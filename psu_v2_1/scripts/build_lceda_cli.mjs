import { spawn } from 'node:child_process';
import fs from 'node:fs';

const LCEDA_EXE = 'C:\\Program Files\\lceda-pro\\lceda-pro.exe';

/**
 * Usage:
 *   node psu_v2_1/scripts/build_lceda_cli.mjs call <path> [--k=v ...] | [@file.json]
 *   node psu_v2_1/scripts/build_lceda_cli.mjs help [path]
 *   node psu_v2_1/scripts/build_lceda_cli.mjs discover <query>
 */
const [, , mode = 'help', target = '', ...rest] = process.argv;

function parseVal(v) {
  if (v === 'true') return true;
  if (v === 'false') return false;
  if (v === 'null') return null;
  if (/^-?\d+(\.\d+)?$/.test(v)) return Number(v);
  if ((v.startsWith('[') && v.endsWith(']')) || (v.startsWith('{') && v.endsWith('}'))) {
    try { return JSON.parse(v); } catch {}
  }
  return v;
}

let parsedInput = {};
for (const arg of rest) {
  if (arg.startsWith('@')) {
    Object.assign(parsedInput, JSON.parse(fs.readFileSync(arg.slice(1), 'utf8')));
  } else if (arg.startsWith('--')) {
    const eq = arg.indexOf('=');
    if (eq > 2) {
      parsedInput[arg.slice(2, eq)] = parseVal(arg.slice(eq + 1));
    } else {
      parsedInput[arg.slice(2)] = true;
    }
  } else if (arg.trim().startsWith('{')) {
    Object.assign(parsedInput, JSON.parse(arg));
  }
}

let toolName = 'lceda-pro.help';
let toolArgs = {};
if (mode === 'call') {
  toolName = 'lceda-pro.call';
  toolArgs = { path: target, input: parsedInput };
} else if (mode === 'discover') {
  toolName = 'lceda-pro.discover';
  toolArgs = { query: target, limit: 25 };
} else {
  toolName = 'lceda-pro.help';
  toolArgs = target ? { path: target } : {};
}

const child = spawn(LCEDA_EXE, ['--mcp', 'stdio'], {
  stdio: ['pipe', 'pipe', 'pipe'],
});

let buf = '';
child.stdout.on('data', (chunk) => {
  buf += chunk.toString('utf8');
  const lines = buf.split('\n');
  buf = lines.pop();
  for (const line of lines) {
    if (!line.trim()) continue;
    let msg;
    try {
      msg = JSON.parse(line);
    } catch {
      continue;
    }
    if (msg.id === 1) {
      child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');
      child.stdin.write(
        JSON.stringify({
          jsonrpc: '2.0',
          id: 2,
          method: 'tools/call',
          params: { name: toolName, arguments: toolArgs },
        }) + '\n'
      );
    } else if (msg.id === 2) {
      const text = msg.result?.content?.[0]?.text;
      if (text !== undefined) {
        process.stdout.write(text + '\n');
      } else {
        process.stdout.write(JSON.stringify(msg, null, 2) + '\n');
      }
      child.stdin.end();
      const isErr = Boolean(msg.error || msg.result?.isError);
      process.exit(isErr ? 1 : 0);
    }
  }
});

child.stderr.on('data', (chunk) => {
  const s = chunk.toString('utf8');
  if (!/disk_cache|gpu_disk_cache|Unable to move the cache|Unable to create cache/i.test(s)) {
    process.stderr.write(s);
  }
});

child.stdin.write(
  JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'initialize',
    params: {
      protocolVersion: '2024-11-05',
      capabilities: {},
      clientInfo: { name: 'psu_v2_1_eda_builder', version: '1.0.0' },
    },
  }) + '\n'
);
