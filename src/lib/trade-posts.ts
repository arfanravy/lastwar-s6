// Trade Post owners (src/data/trade-posts.json): rankings, border pairs and
// formatting. Everything on /trade-post/ is derived from the data file, so an
// update only needs new JSON.
import data from '../data/trade-posts.json';
import reveal from '../data/faction-reveal.json';
import type { Lang } from '../config';

export interface TradePost {
  zone: number;
  x: number;
  y: number;
  lv: number;
  /** server, alliance and governor holding the post */
  server: number;
  tag: string;
  gov: string;
  /** millions */
  power: number;
  kills: number;
}

export interface Holder {
  tag: string;
  server: number;
  name: string;
  power: number;
  leader: string;
  members: string;
  posts: TradePost[];
}

export const UPDATED = data.updatedAt;
export const HELD_SINCE = data.heldSince;
export const NEXT_BATTLE = data.nextBattle;
export const POSTS = data.posts as TradePost[];

/** 3×3 season grid, row by row; null = the centre (#8153, no Trade Posts). */
export const GRID = reveal.grid.flat() as (number | null)[];

/** Posts touching the enemy neighbour: which way they point into their own zone. */
export const INWARD: Record<number, readonly [number, number]> = {
  1314: [-1, 0],
  1196: [1, 0],
  1297: [0, -1],
  1212: [0, 1],
  1200: [0, -1],
  1271: [0, 1],
  1281: [-1, 0],
  1276: [1, 0],
};

const byPower = (a: { power: number }, b: { power: number }) => b.power - a.power;
export const sameGov = (a: TradePost, b: TradePost) => a.gov === b.gov && a.tag === b.tag;

export const BY_POWER: Holder[] = data.alliances
  .map((a) => ({ ...a, posts: POSTS.filter((p) => p.tag === a.tag && p.server === a.server).sort(byPower) }))
  .filter((a) => a.posts.length)
  .sort(byPower);
export const BY_POSTS: Holder[] = [...BY_POWER].sort((a, b) => b.posts.length - a.posts.length || b.power - a.power);

/** One row per governor (some hold two posts), strongest first. */
export const GOVERNORS = [...POSTS]
  .sort(byPower)
  .filter((p, i, all) => all.findIndex((q) => sameGov(p, q)) === i)
  .map((p) => ({ ...p, held: POSTS.filter((q) => sameGov(p, q)).length }));

/** [server, posts held], most first; servers without any post are left out. */
export const BY_SERVER = Object.entries(
  POSTS.reduce<Record<number, number>>((n, p) => ({ ...n, [p.server]: (n[p.server] ?? 0) + 1 }), {}),
)
  .map(([s, n]) => [Number(s), n] as const)
  .sort((a, b) => b[1] - a[1]);
export const heldBy = (server: number) => BY_SERVER.find(([s]) => s === server)?.[1] ?? 0;
export const EMPTY_SERVERS = Object.keys(INWARD).map(Number).filter((s) => !heldBy(s));

export const holderOf = (p: TradePost) => BY_POWER.find((a) => a.tag === p.tag && a.server === p.server)!;

/** The four borders; both sides mirror each other in position and level. */
export const BORDERS = ([[1314, 1196, 'y'], [1297, 1212, 'x'], [1200, 1271, 'x'], [1281, 1276, 'y']] as const).map(
  ([a, b, axis]) => ({
    a,
    b,
    axis,
    rows: POSTS.filter((p) => p.zone === a)
      .sort((p, q) => p[axis] - q[axis])
      .map((p) => ({ pos: p[axis], lv: p.lv, a: p, b: POSTS.find((q) => q.zone === b && q[axis] === p[axis])! })),
  }),
);

const dec = (n: number, digits: number, lang: Lang) =>
  n.toLocaleString(lang === 'id' ? 'id-ID' : 'en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits });
/** Player power and kills, already in millions. */
export const fmtM = (n: number, lang: Lang) => `${dec(n, 1, lang)}M`;
/** Alliance power, in units. */
export const fmtB = (n: number, lang: Lang) => `${dec(n / 1e9, 2, lang)}B`;
export const spot = (p: TradePost) => `Lv${p.lv}, #${p.zone} (${p.x}, ${p.y})`;
