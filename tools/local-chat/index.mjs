// Local chat backend for `npm run dev` only: the chat box's /api/chat request
// is answered by Claude Code (`claude -p`) on this computer, so it uses your own
// Claude login and plan limits instead of API credits. Only for you: requests
// from other machines are refused, and nothing here is part of the Vercel build.
// Needs Claude Code installed and logged in (`claude` on PATH).
// Optional env: CHAT_LOCAL_MODEL (e.g. sonnet, haiku), CHAT_LOCAL_EFFORT (default low).
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const LOOPBACK = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1']);
const MSG = {
  id: {
    remote: 'Chat lokal hanya bisa dipakai dari komputer ini.',
    missing: 'Claude Code tidak ditemukan. Pasang Claude Code lalu login (`claude`), kemudian jalankan ulang `npm run dev`.',
    fail: 'Claude Code gagal menjawab. Pastikan sudah login (jalankan `claude` sekali di terminal) dan limit belum habis.',
    bad: 'Pesan tidak valid.',
  },
  en: {
    remote: 'The local chat only works from this computer.',
    missing: 'Claude Code was not found. Install Claude Code and log in (`claude`), then restart `npm run dev`.',
    fail: "Claude Code couldn't answer. Make sure you're logged in (run `claude` once in a terminal) and still have usage left.",
    bad: 'Invalid message.',
  },
};

export default function localChat() {
  return {
    name: 'local-chat',
    hooks: {
      'astro:server:setup': ({ server, logger }) => {
        server.middlewares.use('/api/chat', (req, res, next) => {
          if (req.method !== 'POST') return next();
          handle(server, logger, req, res).catch((err) => {
            logger.error(String(err));
            if (!res.headersSent) res.writeHead(500, { 'content-type': 'application/json' });
            res.end(JSON.stringify({ error: MSG.id.fail }));
          });
        });
        logger.info('Chat box: answered locally by Claude Code (claude -p).');
      },
    },
  };
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = '';
    req.on('data', (c) => {
      data += c;
      if (data.length > 200_000) req.destroy();
    });
    req.on('end', () => resolve(data));
    req.on('error', reject);
  });
}

const json = (res, status, error) => {
  res.writeHead(status, { 'content-type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify({ error }));
};

async function handle(server, logger, req, res) {
  if (!LOOPBACK.has(req.socket.remoteAddress)) return json(res, 403, MSG.id.remote);
  let body;
  try {
    body = JSON.parse(await readBody(req));
  } catch {
    return json(res, 400, MSG.id.bad);
  }
  const t = MSG[body?.lang === 'en' ? 'en' : 'id'];
  // Same rules and knowledge as the online chat (api/chat.ts).
  const { localPrompt } = await server.ssrLoadModule('/api/chat.ts');
  const built = localPrompt(body);
  if (!built) return json(res, 400, t.bad);

  // Run in an empty temp folder so no project CLAUDE.md is picked up.
  const dir = mkdtempSync(join(tmpdir(), 'maax-chat-'));
  const sysFile = join(dir, 'system.txt');
  writeFileSync(sysFile, built.system);
  const args = [
    '-p',
    '--system-prompt-file', sysFile,
    '--tools', '', // answer from the knowledge only: no file, shell or web tools
    '--strict-mcp-config',
    '--setting-sources', '',
    '--no-session-persistence',
    '--effort', process.env.CHAT_LOCAL_EFFORT || 'low',
    '--output-format', 'stream-json',
    '--verbose',
    '--include-partial-messages',
    ...(process.env.CHAT_LOCAL_MODEL ? ['--model', process.env.CHAT_LOCAL_MODEL] : []),
  ];
  // Use the Claude login (plan limits), not an API key that may be set in this shell.
  const env = { ...process.env };
  delete env.ANTHROPIC_API_KEY;
  delete env.ANTHROPIC_AUTH_TOKEN;
  const win = process.platform === 'win32';
  const child = spawn('claude', win ? args.map((a) => (a === '' || /\s/.test(a) ? `"${a}"` : a)) : args, {
    cwd: dir,
    env,
    shell: win, // claude.cmd on Windows
    stdio: ['pipe', 'pipe', 'pipe'],
  });

  let started = false;
  let sent = false;
  let result = '';
  let stderr = '';
  const start = () => {
    if (started) return;
    started = true;
    res.writeHead(200, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' });
  };
  const cleanup = () => rmSync(dir, { recursive: true, force: true });

  res.on('close', () => {
    if (child.exitCode === null) child.kill();
  });
  child.on('error', (err) => {
    cleanup();
    if (!started) json(res, 503, err.code === 'ENOENT' ? t.missing : t.fail);
  });

  let buf = '';
  child.stdout.setEncoding('utf8');
  child.stdout.on('data', (chunk) => {
    buf += chunk;
    let nl;
    while ((nl = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, nl).trim();
      buf = buf.slice(nl + 1);
      if (!line) continue;
      let ev;
      try {
        ev = JSON.parse(line);
      } catch {
        continue;
      }
      const e = ev.type === 'stream_event' ? ev.event : null;
      if (e?.type === 'content_block_delta' && e.delta?.type === 'text_delta') {
        start();
        res.write(e.delta.text);
        sent = true;
      } else if (ev.type === 'result') {
        result = ev.is_error ? '' : ev.result || '';
      }
    }
  });
  child.stderr.setEncoding('utf8');
  child.stderr.on('data', (c) => (stderr += c));
  child.on('close', (code) => {
    cleanup();
    if (res.writableEnded) return;
    if (!sent && result) {
      start();
      res.write(result);
      sent = true;
    }
    if (!sent) {
      logger.error(`claude -p exited ${code}: ${stderr.slice(0, 500)}`);
      if (!started) return json(res, 502, t.fail);
      res.write(t.fail);
    }
    res.end();
  });

  child.stdin.end(built.prompt);
}
