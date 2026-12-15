// Full Season 6 map: the 3×3 warzone grid with the owners captured from the
// Faction View screen recordings (src/data/season-map.json).
// The 8 outer warzones share the #1196 layout (territory-1196.json), rotated so
// the Trade Posts face the enemy neighbour and the Consoles sit in the corner
// shown on the in-game season map. #8153 (centre) is a 20×20 grid of 50-unit
// cells: 3-deep ring of Fishing Grounds (lv 5/6/7), altars inside, capital 2×2.

import base from '../../data/territory-1196.json';
import data from '../../data/season-map.json';
import faction from '../../data/faction-reveal.json';

export type SeasonType = 'WS' | 'WA' | 'WB' | 'WV' | 'TP' | 'CON' | 'WO' | 'FG' | 'ALT' | 'CAP';

export interface SeasonArea {
  /** index inside its warzone (matches data.owners[zone]) */
  i: number;
  zone: number;
  type: SeasonType;
  level: number;
  /** global map units (season map = 3000×3000) */
  x: number;
  y: number;
  w: number;
  h: number;
  cx: number;
  cy: number;
  city: boolean;
  /** index into ALLIANCES; -1 = unclaimed, -2 = claimed but owner not read */
  owner: number;
  /** buff and influence (outer warzones, from territory-1196.json) */
  buff?: Buff;
  pct?: number;
  influence?: number;
}

export type Buff = 'coin' | 'food' | 'iron' | 'research' | 'construction' | 'march';
export const BUFFS: Buff[] = ['coin', 'food', 'iron', 'research', 'construction', 'march'];
export const SEASON_TYPES: SeasonType[] = ['WS', 'WO', 'WA', 'WB', 'WV', 'TP', 'CON', 'FG', 'ALT', 'CAP'];

/** in-game fill pattern: h/v/d = horizontal/vertical/diagonal stripes, c = diamond checker,
 *  q = square checker, dm = diamond dots, ch = chevrons, plain = solid */
export type FillPattern = 'h' | 'v' | 'd' | 'c' | 'q' | 'dm' | 'ch' | 'plain';

export interface SeasonAlliance {
  idx: number;
  server: number;
  tag: string;
  color: string;
  /** second (pattern) colour */
  color2: string;
  pattern: FillPattern;
  key: string;
}

export interface Zone {
  id: number;
  col: number;
  row: number;
  /** 'A' | 'B' faction group, null for the centre */
  group: 'A' | 'B' | null;
}

export const ZONE_SIZE = 1000;
export const MAP_SIZE = 3000;
export const SEASON_UPDATED = data.updatedAt;

export const ALLIANCES: SeasonAlliance[] = (data.alliances as { server: number; tag: string; color: string; color2?: string; pattern?: string }[]).map(
  (a, idx) => ({
    idx,
    server: a.server,
    tag: a.tag,
    color: a.color,
    color2: a.color2 ?? a.color,
    pattern: (a.pattern ?? 'plain') as FillPattern,
    key: `${a.server}:${a.tag}`,
  }),
);

const groupOf = (id: number): 'A' | 'B' | null => {
  for (const [g, v] of Object.entries(faction.groups)) if (v.servers.some((s) => s.id === id)) return g as 'A' | 'B';
  return null;
};

export const ZONES: Zone[] = data.grid.flatMap((row, r) =>
  row.map((id, c) => ({ id: Number(id), col: c, row: r, group: groupOf(Number(id)) })),
);

type Raw = { t: string; lv: number; x: number; y: number; w: number; h: number; b?: string; p?: number; inf?: number };

function rotate(a: Raw, deg: number): Raw {
  const { x, y, w, h } = a;
  if (deg === 90) return { ...a, x: ZONE_SIZE - (y + h), y: x, w: h, h: w };
  if (deg === 180) return { ...a, x: ZONE_SIZE - (x + w), y: ZONE_SIZE - (y + h) };
  if (deg === 270) return { ...a, x: y, y: ZONE_SIZE - (x + w), w: h, h: w };
  return { ...a };
}

function centreLayout(): Raw[] {
  const out: Raw[] = [];
  for (let r = 0; r < 20; r++)
    for (let c = 0; c < 20; c++) {
      if (r >= 9 && r <= 10 && c >= 9 && c <= 10) continue;
      const ring = Math.min(r, c, 19 - r, 19 - c);
      const innerCorner = (r === 3 || r === 16) && (c === 3 || c === 16);
      out.push(
        ring <= 2 || innerCorner
          ? { t: 'FG', lv: 5 + Math.min(ring, 2), x: c * 50, y: r * 50, w: 50, h: 50 }
          : { t: 'ALT', lv: 0, x: c * 50, y: r * 50, w: 50, h: 50 },
      );
    }
  out.push({ t: 'CAP', lv: 0, x: 450, y: 450, w: 100, h: 100 });
  return out;
}

const owners = data.owners as Record<string, number[]>;
const rot = data.rot as Record<string, number>;

export const AREAS: SeasonArea[] = ZONES.flatMap((z) => {
  const raw = z.id === 8153 ? centreLayout() : (base.areas as Raw[]).map((a) => rotate(a, rot[z.id] ?? 0));
  const own = owners[z.id] ?? [];
  return raw.map((a, i) => {
    const x = z.col * ZONE_SIZE + a.x;
    const y = z.row * ZONE_SIZE + a.y;
    const type = a.t as SeasonType;
    return {
      i,
      zone: z.id,
      type,
      level: a.lv,
      x,
      y,
      w: a.w,
      h: a.h,
      cx: x + a.w / 2,
      cy: y + a.h / 2,
      city: !['FG', 'WS', 'ALT', 'CAP'].includes(type),
      owner: own[i] ?? -1,
      buff: a.b as Buff | undefined,
      pct: a.p,
      influence: a.inf,
    };
  });
});

/** Cells first, cities on top (they overlap the cell corners). */
export const DRAW_ORDER: SeasonArea[] = [...AREAS.filter((a) => !a.city), ...AREAS.filter((a) => a.city)];

export interface AllianceStats {
  total: number;
  cities: number;
  byZone: Record<number, number>;
  types: Partial<Record<SeasonType, number>>;
  buffs: Partial<Record<Buff, number>>;
  influence: number;
  /** separate territory blocks (filled in after BLOCKS is built) */
  blocks: number;
}

export const STATS: AllianceStats[] = ALLIANCES.map(() => ({ total: 0, cities: 0, byZone: {}, types: {}, buffs: {}, influence: 0, blocks: 0 }));
for (const a of AREAS) {
  if (a.owner < 0) continue;
  const s = STATS[a.owner];
  s.total++;
  if (a.city) s.cities++;
  s.byZone[a.zone] = (s.byZone[a.zone] ?? 0) + 1;
  s.types[a.type] = (s.types[a.type] ?? 0) + 1;
  if (a.buff && a.pct) s.buffs[a.buff] = (s.buffs[a.buff] ?? 0) + a.pct;
  s.influence += a.influence ?? 0;
}

export const ZONE_STATS: Record<number, { owned: number; unknown: number; total: number }> = {};
for (const a of AREAS) {
  const z = (ZONE_STATS[a.zone] ??= { owned: 0, unknown: 0, total: 0 });
  z.total++;
  if (a.owner >= 0) z.owned++;
  else if (a.owner === -2) z.unknown++;
}

// ── Territory blocks: connected tiles of one owner inside one warzone ──
// Adjacency as in-game: cells sharing an edge, a city and the cells around its
// intersection, and cities joined by a road.

export interface Block {
  owner: number;
  zone: number;
  tiles: SeasonArea[];
  /** label anchor (centre of the member tile closest to the block's centroid) */
  x: number;
  y: number;
}

function buildBlocks(): Block[] {
  const out: Block[] = [];
  for (const z of ZONES) {
    const tiles = AREAS.filter((a) => a.zone === z.id);
    const nb = tiles.map(() => [] as number[]);
    const link = (i: number, j: number) => {
      nb[i].push(j);
      nb[j].push(i);
    };
    for (let i = 0; i < tiles.length; i++)
      for (let j = i + 1; j < tiles.length; j++) {
        const a = tiles[i];
        const b = tiles[j];
        if (!a.city && !b.city) {
          const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
          const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
          if ((ox === 0 && oy > 0) || (oy === 0 && ox > 0)) link(i, j);
        } else if (a.city && b.city) {
          if (Math.abs(a.cx - b.cx) + Math.abs(a.cy - b.cy) === 100) link(i, j);
        } else {
          const c = a.city ? a : b;
          const f = a.city ? b : a;
          if (c.cx >= f.x && c.cx <= f.x + f.w && c.cy >= f.y && c.cy <= f.y + f.h) link(i, j);
        }
      }
    const seen = new Set<number>();
    for (let i = 0; i < tiles.length; i++) {
      if (seen.has(i) || tiles[i].owner < 0) continue;
      const own = tiles[i].owner;
      const mem: SeasonArea[] = [];
      const st = [i];
      seen.add(i);
      while (st.length) {
        const u = st.pop()!;
        mem.push(tiles[u]);
        for (const v of nb[u])
          if (!seen.has(v) && tiles[v].owner === own) {
            seen.add(v);
            st.push(v);
          }
      }
      const mx = mem.reduce((s, t) => s + t.cx, 0) / mem.length;
      const my = mem.reduce((s, t) => s + t.cy, 0) / mem.length;
      const anchor = mem.reduce((best, t) =>
        Math.hypot(t.cx - mx, t.cy - my) < Math.hypot(best.cx - mx, best.cy - my) ? t : best,
      );
      out.push({ owner: own, zone: z.id, tiles: mem, x: anchor.cx, y: anchor.cy });
    }
  }
  return out.sort((a, b) => b.tiles.length - a.tiles.length);
}

export const BLOCKS: Block[] = buildBlocks();
for (const b of BLOCKS) STATS[b.owner].blocks++;
