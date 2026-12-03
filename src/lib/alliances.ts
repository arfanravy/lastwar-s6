// Built-in alliance rosters that the Planner and Badai Manager can import with
// one click. Anyone else just types or imports their own data as before.
//
// Rosters with a LIVE_SOURCES entry are read straight from the alliance's
// public Google Sheet when the button is clicked (see loadPreset). The JSON file
// is the fallback when the sheet can't be reached, and the place to record
// renames (`was`), which the sheet itself doesn't keep.
//
// To add/update a roster, edit the JSON file. Per player:
//   name  (required)  in-game name
//   rank  (optional)  R1–R5, used by the Planner (squad/tier)
//   power (optional)  number, same unit the Badai Manager uses (MAAX: Power SQ1 in millions)
//   type  (optional)  main squad type: Tank / Aircraft / Rudal (kept for future tools)
//   was   (optional)  earlier in-game names; an imported player with one of
//                     these names is renamed instead of added twice
import maax from '../data/alliances/maax.json';

export type Rank = 'R1' | 'R2' | 'R3' | 'R4' | 'R5';

export interface AlliancePlayer {
  name: string;
  rank?: Rank;
  power?: number;
  type?: string;
  was?: string[];
}

export interface AlliancePreset {
  tag: string;
  server: number;
  updatedAt: string;
  players: AlliancePlayer[];
}

const RANKS: readonly string[] = ['R1', 'R2', 'R3', 'R4', 'R5'];

function clean(raw: { tag: string; server: number; updatedAt: string; players: unknown[] }): AlliancePreset {
  const players: AlliancePlayer[] = [];
  const seen = new Set<string>();
  for (const p of raw.players as Partial<AlliancePlayer>[]) {
    const name = String(p?.name ?? '').trim();
    if (!name || seen.has(normName(name))) continue;
    seen.add(normName(name));
    const rank = String(p.rank ?? '').toUpperCase().trim();
    const power = Number(p.power);
    const type = String(p.type ?? '').trim();
    const was = (Array.isArray(p.was) ? p.was : []).map((w) => String(w).trim()).filter(Boolean);
    players.push({
      name,
      rank: RANKS.includes(rank) ? (rank as Rank) : undefined,
      power: Number.isFinite(power) && power > 0 ? power : undefined,
      type: type || undefined,
      was: was.length ? was : undefined,
    });
  }
  return { tag: raw.tag, server: raw.server, updatedAt: raw.updatedAt, players };
}

/** Case/space-insensitive key used to match players by name. */
export const normName = (s: string) => s.trim().replace(/\s+/g, ' ').toLowerCase();

/**
 * Find the local player that corresponds to a roster entry: by current name,
 * otherwise by one of its earlier names. When found, the local player's name is
 * brought up to date (also fixes upper/lower case) and the lookup map re-keyed.
 * Returns the player and whether its name changed.
 */
export function matchRosterPlayer<T extends { name: string }>(byName: Map<string, T>, ap: AlliancePlayer) {
  const key = normName(ap.name);
  let found = byName.get(key);
  if (!found) {
    for (const old of ap.was ?? []) {
      found = byName.get(normName(old));
      if (found) {
        byName.delete(normName(old));
        break;
      }
    }
  }
  if (!found) return null;
  const renamed = found.name !== ap.name;
  if (renamed) found.name = ap.name;
  byName.set(key, found);
  return { player: found, renamed };
}

export const ALLIANCE_PRESETS: AlliancePreset[] = [clean(maax)];

/** How many of `names` are not on the roster (by current or earlier name) and would be removed by a sync. */
export function countNotOnRoster(names: string[], preset: AlliancePreset): number {
  const keys = new Set<string>();
  for (const p of preset.players) {
    keys.add(normName(p.name));
    for (const w of p.was ?? []) keys.add(normName(w));
  }
  return names.filter((n) => !keys.has(normName(n))).length;
}

// ─── Live roster from Google Sheets ──────────────────────────────────────────

interface LiveSource {
  sheetId: string;
  /** tab id (gid) of the roster tab */
  gid: string;
}

/** Public sheets read on click. Columns: NO, Nama, Type Squad, Power SQ1; rank = fill colour of the name cell. */
export const MAAX_SHEET_ID = '1XbWHpMLdEGjrRPXrZkBMp2-5T7AaimfW8isBGMBbZW4';
const LIVE_SOURCES: Record<string, LiveSource> = {
  MAAX: { sheetId: MAAX_SHEET_ID, gid: '1997094973' },
};

/** Earlier names from the bundled rosters: normalised old name → current name. */
export function rosterAliases(): Map<string, string> {
  const m = new Map<string, string>();
  for (const preset of ALLIANCE_PRESETS) for (const p of preset.players) for (const w of p.was ?? []) m.set(normName(w), p.name);
  return m;
}

/** Fill colour of the name cell → rank (legend "KETERANGAN WARNA"). Uncoloured names count as R3. */
const FILL_RANK: Record<string, Rank> = {
  FFD966: 'R5',
  F6B26B: 'R4',
  '93C47D': 'R3',
  '9FC5E8': 'R2',
  D9D9D9: 'R1',
};
const DEFAULT_RANK: Rank = 'R3';

export interface PresetLoad {
  preset: AlliancePreset;
  /** true = fresh from the sheet; false = bundled JSON fallback */
  live: boolean;
  fetchedAt?: Date;
  error?: string;
}

export const hasLiveSource = (tag: string) => tag in LIVE_SOURCES;

type Sheet = import('xlsx').WorkSheet;
type XlsxLib = typeof import('xlsx');

function readRoster(X: XlsxLib, ws: Sheet, base: AlliancePreset): AlliancePlayer[] {
  if (!ws?.['!ref']) return [];
  const range = X.utils.decode_range(ws['!ref']);
  const cell = (r: number, c: number) => ws[X.utils.encode_cell({ r, c })] as (import('xlsx').CellObject & { s?: { fgColor?: { rgb?: string } } }) | undefined;
  const text = (r: number, c: number) => String(cell(r, c)?.v ?? '').trim();

  // Header row: the first row with a "Nama" cell; take the first column of each kind.
  let head = -1;
  const col = { name: -1, type: -1, power: -1 };
  for (let r = range.s.r; r <= Math.min(range.e.r, range.s.r + 20) && head < 0; r++) {
    for (let c = range.s.c; c <= range.e.c; c++) {
      const h = text(r, c).toLowerCase();
      if (h === 'nama' && col.name < 0) {
        head = r;
        col.name = c;
      }
    }
    if (head >= 0)
      for (let c = range.s.c; c <= range.e.c; c++) {
        const h = text(head, c).toLowerCase();
        if (col.type < 0 && h.includes('type')) col.type = c;
        if (col.power < 0 && h.includes('power')) col.power = c;
      }
  }
  if (head < 0) return [];

  const wasByName = new Map(base.players.map((p) => [normName(p.name), p.was]));
  const players: AlliancePlayer[] = [];
  for (let r = head + 1; r <= range.e.r; r++) {
    const name = text(r, col.name);
    if (!name) continue;
    const fill = cell(r, col.name)?.s?.fgColor?.rgb;
    const rank = (fill && FILL_RANK[fill.slice(-6).toUpperCase()]) || DEFAULT_RANK;
    const rawPower = col.power >= 0 ? cell(r, col.power)?.v : undefined;
    const power = typeof rawPower === 'number' ? rawPower : Number(String(rawPower ?? '').replace(',', '.'));
    players.push({
      name,
      rank,
      power: Number.isFinite(power) && power > 0 ? Math.round(power * 100) / 100 : undefined,
      type: col.type >= 0 ? text(r, col.type) || undefined : undefined,
      was: wasByName.get(normName(name)),
    });
  }
  return players;
}

/**
 * Roster for a preset button: the live Google Sheet when the alliance has one,
 * otherwise (or when the sheet can't be read) the bundled JSON.
 */
export async function loadPreset(tag: string, timeoutMs = 20000): Promise<PresetLoad> {
  const base = ALLIANCE_PRESETS.find((p) => p.tag === tag);
  if (!base) throw new Error(`Unknown alliance preset ${tag}`);
  const src = LIVE_SOURCES[tag];
  if (!src) return { preset: base, live: false };
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const url = `https://docs.google.com/spreadsheets/d/${src.sheetId}/export?format=xlsx&gid=${src.gid}`;
    const res = await fetch(url, { signal: ctrl.signal, cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const buf = new Uint8Array(await res.arrayBuffer());
    const X = await import('xlsx');
    const wb = X.read(buf, { type: 'array', cellStyles: true });
    const raw = readRoster(X, wb.Sheets[wb.SheetNames[0]], base);
    // Guard against a renamed/reorganised tab silently wiping the roster.
    if (raw.length < Math.min(10, base.players.length)) throw new Error(`only ${raw.length} players found`);
    const fetchedAt = new Date();
    const preset = clean({ tag: base.tag, server: base.server, updatedAt: fetchedAt.toISOString().slice(0, 10), players: raw });
    return { preset, live: true, fetchedAt };
  } catch (e) {
    return { preset: base, live: false, error: e instanceof Error ? e.message : String(e) };
  } finally {
    clearTimeout(timer);
  }
}
