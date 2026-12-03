// Import a Desert/Canyon Storm line-up from the alliance's attendance tab
// (Google Sheets "ABSENSI BADRUN" / "ABSENSI NGARAI").
//
// Tab layout: one block per battle, side by side. Each block starts with
//   "Hari Pertempuran : dd-mm-yyyy"   (time text to the right)
//   team header row ("A" | "B", or side names such as Apollo | Dionysus)
//   PARTISIPAN, 20 names · PENGGANTI, 10 names
// with a checkbox (attendance) to the right of every name. The first team
// column of a block is team A, the second team B.

import type { EventKey, Team } from './data';

/** Attendance tabs in the MAAX sheet (gid + tab name) per event. */
export const ATTENDANCE_TABS: Record<EventKey, { gid: string; name: string }> = {
  gurun: { gid: '828621777', name: 'ABSENSI BADRUN' },
  ngarai: { gid: '1151582522', name: 'ABSENSI NGARAI' },
};

export interface BattleEntry {
  name: string;
  team: Team;
  reserve: boolean;
  /** attendance checkbox; undefined when the row has none */
  checked?: boolean;
}

export interface Battle {
  /** yyyy-mm-dd */
  date: string;
  /** as written in the sheet: dd-mm-yyyy */
  label: string;
  time?: string;
  teamLabels: Record<Team, string>;
  entries: BattleEntry[];
}

type Xlsx = typeof import('xlsx');
type Sheet = import('xlsx').WorkSheet;

const DATE_RE = /pertempuran\s*:\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4})/i;
const STOP_RE = /^(poin\b|w\s*i\s*n\s*n\s*e\s*r|l\s*o\s*s\s*e|medan perang|badai)/i;

export function parseBattles(X: Xlsx, ws: Sheet): Battle[] {
  if (!ws?.['!ref']) return [];
  const range = X.utils.decode_range(ws['!ref']);
  const cell = (r: number, c: number) => ws[X.utils.encode_cell({ r, c })];
  const text = (r: number, c: number) => {
    const v = cell(r, c)?.v;
    return typeof v === 'string' ? v.trim() : typeof v === 'number' ? String(v) : '';
  };

  // Every "Hari Pertempuran" cell starts a block; a block ends where the next one starts on that row.
  const heads: { r: number; c: number; m: RegExpMatchArray }[] = [];
  for (let r = range.s.r; r <= range.e.r; r++)
    for (let c = range.s.c; c <= range.e.c; c++) {
      const v = cell(r, c)?.v;
      if (typeof v !== 'string') continue;
      const m = v.match(DATE_RE);
      if (m) heads.push({ r, c, m });
    }

  const battles: Battle[] = [];
  for (const h of heads) {
    const next = heads.filter((o) => o.r === h.r && o.c > h.c).sort((a, b) => a.c - b.c)[0];
    const end = Math.min(next ? next.c - 1 : h.c + 12, range.e.c);
    const [, dd, mm, yyyy] = h.m;
    const date = `${yyyy}-${mm.padStart(2, '0')}-${dd.padStart(2, '0')}`;

    let time: string | undefined;
    for (let c = h.c + 1; c <= end && !time; c++) if (/\d{1,2}[.:]\d{2}/.test(text(h.r, c))) time = text(h.r, c);

    // Team header row: the first two non-empty text cells under the date.
    const teamRow = h.r + 1;
    const teamCols: number[] = [];
    for (let c = h.c; c <= end && teamCols.length < 2; c++) if (text(teamRow, c)) teamCols.push(c);
    if (teamCols.length < 2) continue;
    const teams: Team[] = ['A', 'B'];

    const entries: BattleEntry[] = [];
    teamCols.forEach((col, ti) => {
      const team = teams[ti];
      const spanEnd = ti === 0 ? teamCols[1] - 1 : end;
      let section: 'core' | 'reserve' | null = null;
      for (let r = teamRow + 1; r <= Math.min(range.e.r, teamRow + 45); r++) {
        const t = text(r, col);
        if (/^partisipan$/i.test(t)) {
          section = 'core';
          continue;
        }
        if (/^pengganti$/i.test(t)) {
          section = 'reserve';
          continue;
        }
        if (DATE_RE.test(t) || STOP_RE.test(t)) break;
        if (!section || !t || /^\d+([.,]\d+)?$/.test(t)) continue;
        let checked: boolean | undefined;
        for (let c = col + 1; c <= spanEnd; c++) {
          const v = cell(r, c);
          if (v?.t === 'b') {
            checked = Boolean(v.v);
            break;
          }
        }
        entries.push({ name: t, team, reserve: section === 'reserve', checked });
      }
    });
    if (!entries.length) continue;
    battles.push({
      date,
      label: `${dd.padStart(2, '0')}-${mm.padStart(2, '0')}-${yyyy}`,
      time,
      teamLabels: { A: text(teamRow, teamCols[0]), B: text(teamRow, teamCols[1]) },
      entries,
    });
  }
  // Newest first; a date that appears twice keeps the block with more names.
  const byDate = new Map<string, Battle>();
  for (const b of battles) {
    const prev = byDate.get(b.date);
    if (!prev || b.entries.length > prev.entries.length) byDate.set(b.date, b);
  }
  return [...byDate.values()].sort((a, b) => b.date.localeCompare(a.date));
}

// ─── Name matching ───────────────────────────────────────────────────────────

const norm = (s: string) => s.trim().replace(/\s+/g, ' ').toLowerCase();
/** Letters/digits only, compatibility-folded (ᵐᵃᵃˣ → maax), 0 read as o. */
const compact = (s: string) =>
  s
    .normalize('NFKC')
    .toLowerCase()
    .replace(/0/g, 'o')
    .replace(/[^\p{L}\p{N}]/gu, '');
const stripTag = (s: string) => s.replace(/maax$/, '') || s;

function similarity(a: string, b: string): number {
  if (a === b) return 1;
  const m = a.length;
  const n = b.length;
  if (!m || !n) return 0;
  let prev = Array.from({ length: n + 1 }, (_, j) => j);
  for (let i = 1; i <= m; i++) {
    const cur = [i];
    for (let j = 1; j <= n; j++)
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return 1 - prev[n] / Math.max(m, n);
}

/**
 * Map each sheet name to a player id (or null when nothing fits). Exact and
 * alias (earlier names) matches are claimed first, then spacing/case/"maax"
 * variants, then a unique close match. A player is matched at most once.
 * `aliases`: normalised earlier name → current name.
 */
export function matchSheetNames(
  names: string[],
  players: { id: string; name: string }[],
  aliases: Map<string, string> = new Map(),
): Map<string, string | null> {
  const result = new Map<string, string | null>();
  const used = new Set<string>();
  const byNorm = new Map<string, string>();
  const byCompact = new Map<string, string | null>();
  const addCompact = (key: string, id: string) => {
    if (!key) return;
    byCompact.set(key, byCompact.has(key) && byCompact.get(key) !== id ? null : id);
  };
  for (const p of players) {
    byNorm.set(norm(p.name), p.id);
    addCompact(compact(p.name), p.id);
    addCompact(stripTag(compact(p.name)), p.id);
  }
  const claim = (name: string, id: string | null | undefined) => {
    if (!id || used.has(id)) return false;
    used.add(id);
    result.set(name, id);
    return true;
  };

  const unique = [...new Set(names)];
  const pending: string[] = [];
  for (const name of unique) {
    const n = norm(name);
    const alias = aliases.get(n);
    const c = compact(name);
    if (
      claim(name, byNorm.get(n)) ||
      (alias && claim(name, byNorm.get(norm(alias)))) ||
      claim(name, byCompact.get(c)) ||
      claim(name, byCompact.get(stripTag(c)))
    )
      continue;
    pending.push(name);
  }

  for (const name of pending) {
    const c = stripTag(compact(name));
    const free = players.filter((p) => !used.has(p.id));
    // One name contains the other (e.g. "Takoyaki" ↔ "Takoyaki maax").
    const contains =
      c.length >= 4
        ? free.filter((p) => {
            const pc = stripTag(compact(p.name));
            return pc.length >= 4 && (pc.includes(c) || c.includes(pc));
          })
        : [];
    if (contains.length === 1 && claim(name, contains[0].id)) continue;
    // Close spelling (e.g. "Tareskhova" ↔ "Tareskovha"), only when clearly the best.
    const scored = free
      .map((p) => ({ id: p.id, s: similarity(c, stripTag(compact(p.name))) }))
      .sort((a, b) => b.s - a.s);
    if (scored[0] && scored[0].s >= 0.8 && (!scored[1] || scored[1].s < scored[0].s - 0.1) && claim(name, scored[0].id)) continue;
    result.set(name, null);
  }
  return result;
}

/** Download the attendance tab and parse its battles (browser; the sheet must be public). */
export async function fetchBattles(sheetId: string, gid: string, timeoutMs = 30000): Promise<Battle[]> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`https://docs.google.com/spreadsheets/d/${sheetId}/export?format=xlsx&gid=${gid}`, {
      signal: ctrl.signal,
      cache: 'no-store',
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const buf = new Uint8Array(await res.arrayBuffer());
    const X = await import('xlsx');
    const wb = X.read(buf, { type: 'array' });
    return parseBattles(X, wb.Sheets[wb.SheetNames[0]]);
  } finally {
    clearTimeout(timer);
  }
}
