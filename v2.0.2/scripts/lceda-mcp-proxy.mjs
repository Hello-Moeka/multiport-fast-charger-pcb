import { spawn } from 'node:child_process';
import readline from 'node:readline';

const LCEDA_EXE = 'C:\\Program Files\\lceda-pro\\lceda-pro.exe';

const TO_EXTERNAL = {
  'lceda-pro.help': 'lceda_pro_help',
  'lceda-pro.discover': 'lceda_pro_discover',
  'lceda-pro.call': 'lceda_pro_call',
};

const TO_INTERNAL = {
  lceda_pro_help: 'lceda-pro.help',
  lceda_pro_discover: 'lceda-pro.discover',
  lceda_pro_call: 'lceda-pro.call',
};

const child = spawn(LCEDA_EXE, ['--mcp', 'stdio'], {
  stdio: ['pipe', 'pipe', 'pipe'],
});

const rlIn = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rlIn.on('line', (line) => {
  if (!line.trim()) return;
  try {
    const msg = JSON.parse(line);
    if (msg.method === 'tools/call' && msg.params?.name && TO_INTERNAL[msg.params.name]) {
      msg.params.name = TO_INTERNAL[msg.params.name];
    }
    child.stdin.write(JSON.stringify(msg) + '\n');
  } catch {
    child.stdin.write(line + '\n');
  }
});
rlIn.on('close', () => {
  try { child.stdin.end(); } catch {}
});

const rlOut = readline.createInterface({ input: child.stdout, crlfDelay: Infinity });
rlOut.on('line', (line) => {
  if (!line.trim()) return;
  try {
    const msg = JSON.parse(line);
    if (Array.isArray(msg.result?.tools)) {
      msg.result.tools = msg.result.tools.map((t) => {
        const schema = (t.inputSchema && typeof t.inputSchema === 'object')
          ? { $schema: 'http://json-schema.org/draft-07/schema#', type: 'object', ...t.inputSchema }
          : { $schema: 'http://json-schema.org/draft-07/schema#', type: 'object', properties: {} };
        return {
          ...t,
          name: TO_EXTERNAL[t.name] || t.name.replace(/[.-]/g, '_'),
          inputSchema: schema,
        };
      });
    }
    process.stdout.write(JSON.stringify(msg) + '\n');
  } catch {
    process.stdout.write(line + '\n');
  }
});

const rlErr = readline.createInterface({ input: child.stderr, crlfDelay: Infinity });
rlErr.on('line', (line) => {
  if (/disk_cache|gpu_disk_cache|Unable to move the cache|Unable to create cache/i.test(line)) {
    return;
  }
  process.stderr.write(line + '\n');
});

child.on('exit', (code) => {
  process.exit(code ?? 0);
});
child.on('error', (err) => {
  process.stderr.write(`lceda-mcp-proxy spawn error: ${err.message}\n`);
  process.exit(1);
});
