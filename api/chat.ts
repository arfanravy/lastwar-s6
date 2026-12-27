// AI chat for the floating chat box on every page (src/components/ChatWidget.astro).
// Vercel Function: POST /api/chat with {lang, messages: [{role, content}]}; the
// answer streams back as plain text. Plain fetch to the Claude API, no SDK.
//
// No API key: Workload Identity Federation. Vercel puts a signed OIDC token on
// every function request (x-vercel-oidc-token); we trade it at Anthropic's
// token endpoint for a short-lived access token. Vercel env vars (IDs, not
// secrets): ANTHROPIC_FEDERATION_RULE_ID, ANTHROPIC_ORGANIZATION_ID, optional
// ANTHROPIC_SERVICE_ACCOUNT_ID / ANTHROPIC_WORKSPACE_ID; CHAT_MODEL overrides
// the model.
//
// The bot only knows what this site knows: the Season guide, the calendar and
// the data files are read from the repo on a cold start and sent as a cached
// system prompt. Data files are listed in vercel.json (includeFiles).
import { readFileSync } from 'node:fs';

const API = process.env.CHAT_API_BASE_URL || 'https://api.anthropic.com'; // override only for local tests
const MODEL = process.env.CHAT_MODEL || 'claude-opus-5-5';
const MAX_TURNS = 12; // messages kept from the conversation
const MAX_USER_CHARS = 1000;
const MAX_ASSISTANT_CHARS = 6000;
const RATE_LIMIT = { max: 20, windowMs: 10 * 60_000 }; // per IP, per warm instance
const FEDERATION = {
  rule: process.env.ANTHROPIC_FEDERATION_RULE_ID,
  org: process.env.ANTHROPIC_ORGANIZATION_ID,
  serviceAccount: process.env.ANTHROPIC_SERVICE_ACCOUNT_ID,
  workspace: process.env.ANTHROPIC_WORKSPACE_ID,
};

// ---------- knowledge from the repo ----------
const file = (url: URL) => readFileSync(url, 'utf8');
const json = (url: URL) => JSON.parse(file(url));

const DAY = 86_400_000;
const HOUR = 3_600_000;
const SERVER_TZ = 'Etc/GMT+2'; // UTC-2 (IANA sign is inverted)

type L10n = { id: string; en: string };
interface RawEvent {
  id: string;
  cat: string;
  phase?: 'pre' | 'season' | 'celebration';
  week?: number;
  weeks?: number[];
  day?: number;
  days?: number[];
  time?: string;
  hours?: number;
  durDays?: number;
  tbc?: boolean;
  title: L10n;
  desc?: L10n;
  weekNote?: Record<string, L10n>;
}

const fmt = (tz: string, o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('id-ID', { timeZone: tz, ...o });
const serverDay = fmt(SERVER_TZ, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
const serverTime = fmt(SERVER_TZ, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const wibTime = fmt('Asia/Jakarta', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const wibClock = fmt('Asia/Jakarta', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });

function seasonClock() {
  const season = json(new URL('../src/data/season.json', import.meta.url));
  const start = Date.parse(season.preseason.endsAt); // week 1 day 1, 00:00 server time
  const phaseStart = { pre: start - 14 * DAY, season: start, celebration: start + 8 * 7 * DAY };
  return { season, start, phaseStart, celebrationEnd: phaseStart.celebration + 4 * 7 * DAY };
}

function calendarText(): string {
  const { phaseStart } = seasonClock();
  const cal = json(new URL('../src/data/calendar.json', import.meta.url));
  const phaseName = { pre: 'Pra-musim', season: 'Season', celebration: 'Celebration' };
  const rows: { start: number; line: string }[] = [];
  for (const ev of cal.events as RawEvent[]) {
    const phase = ev.phase ?? 'season';
    const weekList = ev.weeks ?? (ev.week ? [ev.week] : []);
    const dayList: (number | undefined)[] = ev.days ?? (ev.day ? [ev.day] : [undefined]);
    for (const w of weekList) {
      for (const d of dayList) {
        const dayStart = phaseStart[phase] + ((w - 1) * 7 + ((d ?? 1) - 1)) * DAY;
        let when: string;
        let start = dayStart;
        if (d === undefined) {
          when = `sepanjang minggu (${serverDay.format(dayStart)} – ${serverDay.format(dayStart + 6 * DAY)})`;
        } else if (ev.time) {
          const [h, m] = ev.time.split(':').map(Number);
          start = dayStart + h * HOUR + m * 60_000;
          const end = start + (ev.hours ?? 0) * HOUR;
          when =
            `${serverDay.format(start)} ${serverTime.format(start)}` +
            (ev.hours ? `–${serverTime.format(end)}` : '') +
            ` waktu server = ${wibTime.format(start)}${ev.hours ? `–${wibClock.format(end)}` : ''} WIB`;
        } else {
          const days = ev.durDays ?? 1;
          when = days > 1 ? `${serverDay.format(dayStart)} – ${serverDay.format(dayStart + (days - 1) * DAY)}` : serverDay.format(dayStart);
          when += ' (sepanjang hari, waktu server)';
        }
        const note = ev.weekNote?.[String(w)]?.id;
        const parts = [
          `- ${phaseName[phase]} minggu ${w}${d ? ` hari ${d}` : ''}: ${when} | [${ev.cat}] ${ev.title.id}`,
          ev.desc?.id && `— ${ev.desc.id}`,
          note && `(${note})`,
          ev.tbc && '(belum terkonfirmasi)',
        ];
        rows.push({ start, line: parts.filter(Boolean).join(' ') });
      }
    }
  }
  rows.sort((a, b) => a.start - b.start);
  return [`Terakhir diverifikasi: ${cal.lastVerified}. Sumber: ${cal.sources.join('; ')}`, ...rows.map((r) => r.line)].join('\n');
}

function seasonMapText(): string {
  const map = json(new URL('../src/data/season-map.json', import.meta.url));
  const base = json(new URL('../src/data/territory-1196.json', import.meta.url));
  const outerTypes: string[] = base.areas.map((a: { t: string }) => a.t);
  // #8153 (centre): 20×20 cells minus the 2×2 capital, 3-deep ring of Fishing Grounds, altars inside, capital last.
  const centreTypes: string[] = [];
  for (let r = 0; r < 20; r++)
    for (let c = 0; c < 20; c++) {
      if (r >= 9 && r <= 10 && c >= 9 && c <= 10) continue;
      const ring = Math.min(r, c, 19 - r, 19 - c);
      const innerCorner = (r === 3 || r === 16) && (c === 3 || c === 16);
      centreTypes.push(ring <= 2 || innerCorner ? 'FG' : 'ALT');
    }
  centreTypes.push('CAP');

  const lines = [
    `Diperbarui ${map.updatedAt}. Sumber: ${map.source}`,
    `Grid 3×3 (baris atas ke bawah): ${map.grid.map((row: string[]) => row.map((z) => '#' + z).join(' ')).join(' / ')}. #8153 = Central Area.`,
    'Singkatan: WS=Sanctuary (ibu kota warzone), WO=Outpost, WA=Assembly, WB=Barracks, WV=Village, TP=Trade Post, CON=Console, FG=Fishing Ground, ALT=Altar, CAP=Season capital.',
  ];
  for (const zone of map.grid.flat() as string[]) {
    const owners: number[] = map.owners[zone] ?? [];
    const types = zone === '8153' ? centreTypes : outerTypes;
    const byAlliance = new Map<string, Record<string, number>>();
    let free = 0;
    let unread = 0;
    owners.forEach((o, i) => {
      if (o === -1) return void free++;
      if (o === -2 || !map.alliances[o]) return void unread++;
      const a = map.alliances[o];
      const key = `${a.tag} (#${a.server})`;
      const counts = byAlliance.get(key) ?? {};
      const t = types[i] ?? '?';
      counts[t] = (counts[t] ?? 0) + 1;
      byAlliance.set(key, counts);
    });
    const parts = [...byAlliance.entries()]
      .sort((a, b) => total(b[1]) - total(a[1]))
      .map(([k, c]) => `${k}: ${Object.entries(c).map(([t, n]) => `${n} ${t}`).join(', ')}`);
    lines.push(`Warzone #${zone}: ${parts.join('; ') || '—'}; belum dimiliki: ${free}${unread ? `; pemilik tak terbaca: ${unread}` : ''}`);
  }
  return lines.join('\n');
}
const total = (c: Record<string, number>) => Object.values(c).reduce((s, n) => s + n, 0);

function rosterText(): string {
  const r = json(new URL('../src/data/alliances/maax.json', import.meta.url));
  const players = r.players as { name: string; rank: string; power?: number; type?: string }[];
  return [
    `Diperbarui ${r.updatedAt}. Sumber: ${r.source}. Power dalam juta (Power SQ1).`,
    ...players.map((p) => `- ${p.name} | ${p.rank}${p.power != null ? ` | ${p.power} jt` : ''}${p.type ? ` | ${p.type}` : ''}`),
  ].join('\n');
}

/** Holders of the 80 Trade Posts, same source as the /trade-post/ page. */
function tradePostText(): string {
  const d = json(new URL('../src/data/trade-posts.json', import.meta.url));
  type Post = { zone: number; x: number; y: number; lv: number; server: number; tag: string; gov: string; power: number; kills: number };
  type Ally = { tag: string; server: number; name: string; power: number; leader: string; members: string };
  const posts = d.posts as Post[];
  const battle = Date.parse(d.nextBattle);
  const allies = (d.alliances as Ally[])
    .map((a) => ({ ...a, held: posts.filter((p) => p.tag === a.tag && p.server === a.server) }))
    .filter((a) => a.held.length)
    .sort((a, b) => b.held.length - a.held.length || b.power - a.power);
  const zones = [...new Set(posts.map((p) => p.zone))].sort((a, b) => a - b);
  const perServer: Record<string, number> = Object.fromEntries(zones.map((z) => [`#${z}`, 0]));
  for (const p of posts) perServer[`#${p.server}`] = (perServer[`#${p.server}`] ?? 0) + 1;
  return [
    `Diperbarui ${serverDay.format(Date.parse(d.updatedAt))}. Sumber: ${d.source}.`,
    `Governor menjabat sejak perebutan ${d.heldSince}. Perebutan sesudah data ini diambil: ${serverDay.format(battle)} ${serverTime.format(battle)} waktu server = ${wibTime.format(battle)} WIB. ` +
      'Kalau waktu itu sudah lewat, data ini keadaan SEBELUM perebutan tersebut: bilang penguasanya bisa sudah berganti, dan jangan sebut waktu itu sebagai jadwal berikutnya.',
    'Trade Post berpasangan di dua sisi perbatasan dengan level dan koordinat sejajar: #1314–#1196, #1297–#1212, #1200–#1271, #1281–#1276.',
    `Jumlah dipegang per server: ${Object.entries(perServer).sort((a, b) => b[1] - a[1]).map(([z, n]) => `${z} ${n}`).join(', ')} (total ${posts.length}).`,
    'Aliansi penguasa (jumlah post, Alliance Power dalam miliar):',
    ...allies.map((a) => `- ${a.tag} (#${a.server}) "${a.name}": ${a.held.length} post, ${(a.power / 1e9).toFixed(2)} miliar, pemimpin ${a.leader}, anggota ${a.members}`),
    'Tiap Trade Post per warzone (koordinat, level: aliansi pemegang, governor, power dan kill player dalam juta):',
    ...zones.map(
      (z) =>
        `Di wilayah #${z}: ` +
        posts
          .filter((p) => p.zone === z)
          .sort((a, b) => a.x - b.x || a.y - b.y)
          .map((p) => `(${p.x},${p.y}) Lv${p.lv}: ${p.tag} (#${p.server}), ${p.gov}, ${p.power}/${p.kills}`)
          .join('; '),
    ),
  ].join('\n');
}

let knowledgeCache: string | undefined;
function knowledge(): string {
  if (knowledgeCache) return knowledgeCache;
  const { season } = seasonClock();
  const raw = (url: URL) => JSON.stringify(json(url));
  const sections: [string, string][] = [
    ['Panduan Season 6 (halaman /id/season/, bahasa Indonesia)', file(new URL('../src/content/guides/id/season-overview.md', import.meta.url))],
    ['Season 6 guide (page /en/season/, English)', file(new URL('../src/content/guides/en/season-overview.md', import.meta.url))],
    ['Kalender event (dihitung dari data situs; waktu server UTC-2, WIB = server + 9 jam)', calendarText()],
    ['Data season: pra-musim, timer, checklist persiapan (season.json)', JSON.stringify(season)],
    ['Faction Reveal: grup dan posisi warzone (faction-reveal.json)', raw(new URL('../src/data/faction-reveal.json', import.meta.url))],
    ['Top 5 aliansi per server (top-alliances.json; power mentah)', raw(new URL('../src/data/top-alliances.json', import.meta.url))],
    ['Top 10 Total Hero Power per server (top-players.json)', raw(new URL('../src/data/top-players.json', import.meta.url))],
    ['Peta wilayah season: jumlah wilayah per aliansi per warzone (season-map.json)', seasonMapText()],
    ['Penguasa Trade Post: aliansi, governor, power (halaman /id/trade-post/; pakai ini, bukan peta wilayah, untuk pertanyaan Trade Post)', tradePostText()],
    ['Roster aliansi MAAX #1196', rosterText()],
  ];
  knowledgeCache = sections.map(([title, body]) => `<section title="${title}">\n${body.trim()}\n</section>`).join('\n\n');
  return knowledgeCache;
}

const INSTRUCTIONS = `Kamu adalah asisten tanya-jawab di 1196-MAAX, situs fan tidak resmi untuk Last War: Survival Season 6 "Lost Rainforest", dibuat untuk aliansi MAAX di server #1196 (faksi Wetland). Pengunjungnya pemain Last War, kebanyakan anggota MAAX.

Cara menjawab:
- Pakai bahasa pengunjung: bahasa Indonesia santai kalau mereka menulis bahasa Indonesia, bahasa Inggris kalau mereka menulis bahasa Inggris. Kalau ragu, ikuti bahasa halaman.
- Singkat dan praktis: biasanya 1–5 kalimat atau daftar pendek. Ini kotak chat kecil, bukan artikel.
- Jawab dari data situs di bawah. Kalau datanya tidak ada atau belum pasti, katakan terus terang (mis. "belum ada datanya di situs" atau "belum terkonfirmasi") dan sarankan tanya R4/R5 di chat aliansi. Jangan mengarang angka, jadwal, nama pemain, atau hadiah.
- Tips umum Last War di luar data situs boleh, tapi sebut bahwa itu pengetahuan umum yang bisa berbeda di Season 6.
- Waktu: sebut waktu server (UTC-2) dan WIB. Reset harian 00:00 waktu server = 09:00 WIB. Hitung "hari ini/besok/minggu ini" dari waktu sekarang yang diberikan.
- Info yang di data ditandai perkiraan atau belum terkonfirmasi, sebut juga begitu.
- Arahkan ke halaman situs yang relevan dengan link Markdown, pakai awalan bahasa yang dipakai (/id/ atau /en/): beranda /id/, kalender /id/calendar/, faction reveal (peta 3D, top 5 aliansi, top THP) /id/faction-reveal/, panduan season /id/season/, planner peta /id/planner/, peta wilayah season /id/wilayah/, penguasa Trade Post /id/trade-post/, Badai Manager (Storm Manager) /id/badai/, feed kalender iCal /id/s6-calendar.ics.
- Format: teks biasa dengan Markdown sederhana saja (**tebal**, daftar "- ", link). Jangan pakai tabel, judul (#), atau blok kode.
- Untuk topik di luar Last War, jawab singkat bahwa kamu hanya membantu soal Last War Season 6 dan situs ini.

Data situs (sumber kebenaranmu):

`;

// ---------- request handling ----------
interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

const hits = new Map<string, number[]>();
function rateLimited(ip: string, now: number): boolean {
  const recent = (hits.get(ip) ?? []).filter((t) => now - t < RATE_LIMIT.windowMs);
  recent.push(now);
  hits.set(ip, recent);
  if (hits.size > 5000) hits.clear();
  return recent.length > RATE_LIMIT.max;
}

function clean(input: unknown): ChatMessage[] | null {
  if (!Array.isArray(input)) return null;
  const out: ChatMessage[] = [];
  for (const m of input.slice(-MAX_TURNS)) {
    if (!m || (m.role !== 'user' && m.role !== 'assistant') || typeof m.content !== 'string') return null;
    const content = m.content.trim().slice(0, m.role === 'user' ? MAX_USER_CHARS : MAX_ASSISTANT_CHARS);
    if (content) out.push({ role: m.role, content });
  }
  while (out.length && out[0].role !== 'user') out.shift();
  if (!out.length || out[out.length - 1].role !== 'user') return null;
  return out;
}

function nowText(lang: 'id' | 'en', now: number): string {
  const { phaseStart, celebrationEnd } = seasonClock();
  const dayOf = (start: number) => {
    const days = Math.floor((now - start) / DAY);
    return `minggu ${Math.floor(days / 7) + 1} hari ${(days % 7) + 1}`;
  };
  const where =
    now < phaseStart.pre
      ? 'sebelum pra-musim'
      : now < phaseStart.season
        ? `Pra-musim ${dayOf(phaseStart.pre)}`
        : now < phaseStart.celebration
          ? `Season ${dayOf(phaseStart.season)}`
          : now < celebrationEnd
            ? `Celebration ${dayOf(phaseStart.celebration)}`
            : 'setelah Celebration';
  return (
    `Sekarang: ${serverDay.format(now)} ${serverTime.format(now)} waktu server (UTC-2) = ${wibTime.format(now)} WIB. ` +
    `Posisi di season: ${where} (hari 1 = Senin). Bahasa halaman pengunjung: ${lang === 'en' ? 'English' : 'Indonesia'}.`
  );
}

/**
 * Prompt for the local chat (`npm run dev`, tools/local-chat.mjs), which runs
 * Claude Code on the owner's computer instead of calling the API: same rules
 * and knowledge, with the conversation written out as one prompt.
 */
export function localPrompt(body: { lang?: unknown; messages?: unknown }) {
  const messages = clean(body?.messages);
  if (!messages) return null;
  const lang: 'id' | 'en' = body.lang === 'en' ? 'en' : 'id';
  const system = `${INSTRUCTIONS}${knowledge()}\n\n${nowText(lang, Date.now())}`;
  const last = messages[messages.length - 1].content;
  const earlier = messages.slice(0, -1).map((m) => `${m.role === 'user' ? 'Pengunjung' : 'Kamu'}: ${m.content}`);
  const prompt = earlier.length ? `Percakapan sebelumnya:\n\n${earlier.join('\n\n')}\n\nPesan terbaru pengunjung:\n${last}` : last;
  return { lang, system, prompt };
}

const ERRORS = {
  id: {
    off: 'Chat belum aktif. Admin perlu menyambungkan situs ke Claude dulu.',
    busy: 'Terlalu banyak pertanyaan. Coba lagi beberapa menit lagi.',
    bad: 'Pesan tidak valid.',
    fail: 'Maaf, bot sedang gangguan. Coba lagi sebentar lagi.',
    refusal: 'Maaf, pertanyaan ini tidak bisa saya jawab.',
    cut: '… (jawaban terpotong)',
  },
  en: {
    off: 'Chat is not enabled yet. The admin still needs to connect the site to Claude.',
    busy: 'Too many questions. Please try again in a few minutes.',
    bad: 'Invalid message.',
    fail: 'Sorry, the bot is having trouble. Please try again shortly.',
    refusal: "Sorry, I can't answer that question.",
    cut: '… (answer cut off)',
  },
};

const jsonError = (status: number, error: string) =>
  new Response(JSON.stringify({ error }), { status, headers: { 'content-type': 'application/json; charset=utf-8' } });

// ---------- Workload Identity Federation (no API key) ----------
// Vercel OIDC token → POST /v1/oauth/token (jwt-bearer grant) → access token,
// cached per warm instance until 2 minutes before it expires.
let access: { token: string; expiresAt: number } | null = null;
let exchanging: Promise<string> | null = null;

async function accessToken(oidcToken: string, force = false): Promise<string> {
  if (!force && access && access.expiresAt - 120_000 > Date.now()) return access.token;
  exchanging ??= exchange(oidcToken).finally(() => (exchanging = null));
  return exchanging;
}

async function exchange(oidcToken: string): Promise<string> {
  const res = await fetch(`${API}/v1/oauth/token`, {
    method: 'POST',
    redirect: 'manual',
    headers: { 'content-type': 'application/json', 'anthropic-beta': 'oauth-2025-04-20,oidc-federation-2026-04-01' },
    body: JSON.stringify({
      grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer',
      assertion: oidcToken,
      federation_rule_id: FEDERATION.rule,
      organization_id: FEDERATION.org,
      ...(FEDERATION.serviceAccount && { service_account_id: FEDERATION.serviceAccount }),
      ...(FEDERATION.workspace && { workspace_id: FEDERATION.workspace }),
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || !data.access_token) {
    // Log only the standard OAuth error fields: the body could echo the assertion.
    throw new Error(`token exchange ${res.status} (request-id ${res.headers.get('request-id')}): ${data.error ?? ''} ${data.error_description ?? ''}`);
  }
  access = { token: data.access_token, expiresAt: Date.now() + Number(data.expires_in || 600) * 1000 };
  return access.token;
}

// ---------- Claude Messages API (streaming, server-sent events) ----------
function callClaude(token: string, payload: object, signal: AbortSignal) {
  return fetch(`${API}/v1/messages`, {
    method: 'POST',
    signal,
    headers: {
      'content-type': 'application/json',
      authorization: `Bearer ${token}`,
      'anthropic-version': '2026-10-21',
      'anthropic-beta': 'oauth-2025-04-20,server-side-fallback-2026-07-01',
    },
    body: JSON.stringify(payload),
  });
}

/** Yields the parsed `data:` JSON of each server-sent event. */
async function* sseEvents(body: ReadableStream<Uint8Array>) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  for (;;) {
    const { done, value } = await reader.read();
    buf += decoder.decode(value, { stream: !done });
    let cut: number;
    while ((cut = buf.indexOf('\n\n')) >= 0) {
      const block = buf.slice(0, cut);
      buf = buf.slice(cut + 2);
      const data = block
        .split('\n')
        .filter((l) => l.startsWith('data:'))
        .map((l) => l.slice(5).trimStart())
        .join('\n');
      if (data) yield JSON.parse(data);
    }
    if (done) return;
  }
}

export async function POST(request: Request): Promise<Response> {
  let body: { lang?: unknown; messages?: unknown };
  try {
    body = await request.json();
  } catch {
    return jsonError(400, ERRORS.id.bad);
  }
  const lang = body.lang === 'en' ? 'en' : 'id';
  const t = ERRORS[lang];

  // Only answer the site's own pages (blocks casual use from other websites).
  const origin = request.headers.get('origin');
  if (origin && new URL(origin).host !== new URL(request.url).host && !/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin)) {
    return jsonError(403, t.bad);
  }
  const oidcToken = request.headers.get('x-vercel-oidc-token') || process.env.VERCEL_OIDC_TOKEN;
  if (!FEDERATION.rule || !FEDERATION.org || !oidcToken) return jsonError(503, t.off);

  const now = Date.now();
  const ip = (request.headers.get('x-forwarded-for') ?? '').split(',')[0].trim() || request.headers.get('x-real-ip') || 'unknown';
  if (rateLimited(ip, now)) return jsonError(429, t.busy);

  const messages = clean(body.messages);
  if (!messages) return jsonError(400, t.bad);

  const payload = {
    model: MODEL,
    max_tokens: 8000, // cost cap per answer on a public endpoint
    stream: true,
    output_config: { effort: 'low' }, // chat Q&A from a fixed knowledge base
    fallbacks: 'default', // a declined request is retried on Anthropic's recommended model
    system: [
      { type: 'text', text: INSTRUCTIONS + knowledge(), cache_control: { type: 'ephemeral' } },
      { type: 'text', text: nowText(lang, now) },
    ],
    messages,
  };

  const upstream = new AbortController();
  request.signal.addEventListener('abort', () => upstream.abort());
  let res: Response;
  try {
    res = await callClaude(await accessToken(oidcToken), payload, upstream.signal);
    if (res.status === 401) {
      // Token revoked or expired early: exchange once more and retry.
      res = await callClaude(await accessToken(oidcToken, true), payload, upstream.signal);
    }
  } catch (err) {
    console.error('chat error', err);
    return jsonError(502, t.fail);
  }
  if (!res.ok || !res.body) {
    const detail = await res.text().catch(() => '');
    console.error('claude error', res.status, res.headers.get('request-id'), detail.slice(0, 500));
    return jsonError(res.status === 429 || res.status === 529 ? 429 : 502, res.status === 429 || res.status === 529 ? t.busy : t.fail);
  }
  const claude = res.body;

  const encoder = new TextEncoder();
  const out = new ReadableStream<Uint8Array>({
    async start(controller) {
      const send = (s: string) => controller.enqueue(encoder.encode(s));
      let sent = false;
      let stop: string | null = null;
      try {
        for await (const ev of sseEvents(claude)) {
          if (ev.type === 'content_block_delta' && ev.delta?.type === 'text_delta') {
            send(ev.delta.text);
            sent = true;
          } else if (ev.type === 'message_delta' && ev.delta?.stop_reason) {
            stop = ev.delta.stop_reason;
          } else if (ev.type === 'error') {
            throw new Error(`stream error: ${ev.error?.type} ${ev.error?.message}`);
          }
        }
        if (stop === 'refusal') send((sent ? '\n\n' : '') + t.refusal);
        else if (stop === 'max_tokens') send(t.cut);
        else if (!sent) send(t.fail);
      } catch (err) {
        if (!upstream.signal.aborted) {
          console.error('chat error', err);
          send((sent ? '\n\n' : '') + t.fail);
        }
      } finally {
        controller.close();
      }
    },
    cancel() {
      upstream.abort();
    },
  });

  return new Response(out, {
    headers: {
      'content-type': 'text/plain; charset=utf-8',
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
    },
  });
}
