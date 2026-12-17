import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { PointerEvent as RPointerEvent, ReactElement, ReactNode } from 'react';
import { ChevronDown, ChevronUp, Maximize2, Minus, Plus, Search, X } from 'lucide-react';
import type { Lang } from '../../config';
import { ALLIANCES, AREAS, BLOCKS, BUFFS, DRAW_ORDER, MAP_SIZE, SEASON_TYPES, STATS, ZONES, ZONE_SIZE, ZONE_STATS } from '../../lib/territory/season';
import type { SeasonArea, SeasonType } from '../../lib/territory/season';
import { buffNames } from './i18n';
import './season.css';

const HOME = 1196;
const HOME_TAG = 'MAAX';
const PAD = 40; // map units around the 3000×3000 map
const MAX_S = 4; // max zoom: screen px per map unit
const TILE_LABELS_AT = 0.85; // from this zoom on, every tile gets its own label

const S = {
  id: {
    zoomIn: 'Perbesar',
    zoomOut: 'Perkecil',
    fit: 'Tampilkan semua',
    allServers: 'Semua server',
    search: 'Cari tag…',
    highlightHome: 'Sorot MAAX',
    clear: 'Hapus sorotan',
    alliances: 'Aliansi',
    areas: 'petak',
    cities: 'kota',
    selected: 'Petak terpilih',
    pick: 'Klik petak di peta untuk melihat detailnya. Klik aliansi di daftar untuk menyorot dan memperbesar wilayahnya.',
    owner: 'Pemilik',
    free: 'Belum dikuasai',
    unknown: 'Dikuasai (belum terbaca)',
    zone: 'Warzone',
    type: 'Tipe',
    level: 'Lv',
    spread: 'Tersebar di',
    zonesTitle: 'Warzone',
    owned: 'dikuasai',
    legend: 'Legenda',
    legendFree: 'Belum dikuasai',
    legendUnknown: 'Dikuasai, pemilik belum terbaca',
    hint: 'Scroll / cubit untuk zoom, seret untuk menggeser. Zoom lebih dekat untuk melihat tipe, level, dan pemilik tiap petak.',
    none: 'Tidak ada aliansi yang cocok.',
    summary: 'Ringkasan aliansi',
    total: 'Total',
    influence: 'Influence',
    blocks: 'Blok',
    blocksWarn: 'Wilayah terpisah dalam satu warzone: di game wilayah harus bersambung.',
    buffNote: 'Buff & Influence: perkiraan (data peta cpt-hedge.com, belum terkonfirmasi in-game); petak #8153 belum termasuk.',
    summaryHint: 'Ikut filter server/tag di atas. Klik judul kolom untuk mengurutkan (klik lagi untuk membalik). Klik baris untuk menyorot wilayahnya di peta.',
    factionA: 'Batas warzone faksi Deepwood',
    factionB: 'Batas warzone faksi Wetland (kita)',
    centre: 'Pusat',
    names: 'Nama in-game: Wetland … di #1196 #1200 #1212 #1281, Deepwood … di #1271 #1276 #1297 #1314.',
    types: {
      WS: 'Sanctuary (ibu kota warzone)',
      WO: 'Outpost',
      WA: 'Assembly',
      WB: 'Barracks',
      WV: 'Village',
      TP: 'Trade Post',
      CON: 'Console',
      FG: 'Fishing Ground',
      ALT: 'Altar (Cobra/Echo/Gust/Feather, #8153)',
      CAP: 'Ibu kota season (#8153)',
    } as Record<SeasonType, string>,
  },
  en: {
    zoomIn: 'Zoom in',
    zoomOut: 'Zoom out',
    fit: 'Show all',
    allServers: 'All servers',
    search: 'Search tag…',
    highlightHome: 'Highlight MAAX',
    clear: 'Clear highlight',
    alliances: 'Alliances',
    areas: 'tiles',
    cities: 'cities',
    selected: 'Selected tile',
    pick: 'Click a tile on the map to see its details. Click an alliance in the list to highlight and zoom to its territory.',
    owner: 'Owner',
    free: 'Unclaimed',
    unknown: 'Claimed (owner not read)',
    zone: 'Warzone',
    type: 'Type',
    level: 'Lv',
    spread: 'Present in',
    zonesTitle: 'Warzones',
    owned: 'claimed',
    legend: 'Legend',
    legendFree: 'Unclaimed',
    legendUnknown: 'Claimed, owner not read',
    hint: 'Scroll / pinch to zoom, drag to pan. Zoom in to see the type, level and owner of every tile.',
    none: 'No matching alliance.',
    summary: 'Alliance summary',
    total: 'Total',
    influence: 'Influence',
    blocks: 'Blocks',
    blocksWarn: 'Split territory inside one warzone: in-game territory must be connected.',
    buffNote: 'Buffs & Influence: estimate (cpt-hedge.com map data, not confirmed in-game); #8153 tiles not included.',
    summaryHint: 'Follows the server/tag filter above. Click a column header to sort (click again to reverse). Click a row to highlight its territory on the map.',
    factionA: 'Deepwood faction warzone border',
    factionB: 'Wetland faction (ours) warzone border',
    centre: 'Centre',
    names: 'In-game names: Wetland … in #1196 #1200 #1212 #1281, Deepwood … in #1271 #1276 #1297 #1314.',
    types: {
      WS: 'Sanctuary (warzone capital)',
      WO: 'Outpost',
      WA: 'Assembly',
      WB: 'Barracks',
      WV: 'Village',
      TP: 'Trade Post',
      CON: 'Console',
      FG: 'Fishing Ground',
      ALT: 'Altar (Cobra/Echo/Gust/Feather, #8153)',
      CAP: 'Season capital (#8153)',
    } as Record<SeasonType, string>,
  },
};

const TYPE_ORDER: SeasonType[] = ['WS', 'WO', 'WA', 'WB', 'WV', 'TP', 'CON', 'FG', 'ALT', 'CAP'];
const ZONE_GROUP = new Map(ZONES.map((z) => [z.id, z.group]));
const HOME_IDX = ALLIANCES.findIndex((a) => a.server === HOME && a.tag === HOME_TAG);
const keyOf = (a: SeasonArea) => `${a.zone}:${a.i}`;
/** type columns that at least one alliance holds */
const OWNED_TYPES = SEASON_TYPES.filter((ty) => STATS.some((st) => st.types[ty]));
const AREA_BY_KEY = new Map(AREAS.map((a) => [keyOf(a), a]));

function typeName(t: SeasonType, zone: number, lang: Lang): string {
  const land = ZONE_GROUP.get(zone) === 'A' ? 'Deepwood' : 'Wetland';
  if (t === 'WS' || t === 'WA' || t === 'WB' || t === 'WV') return `${land} ${S[lang].types[t].split(' (')[0]}`;
  return S[lang].types[t];
}
const tagOf = (o: number) => (o >= 0 ? `[${ALLIANCES[o].tag}]` : '');
const fullTag = (o: number) => (o >= 0 ? `#${ALLIANCES[o].server} [${ALLIANCES[o].tag}]` : '');
const typeCode = (a: SeasonArea) => (a.level ? `${a.type}${a.level}` : a.type);

interface View {
  x: number;
  y: number;
  /** screen px per map unit */
  s: number;
}

// ── Tile layer (memoised: panning/zooming only changes the viewBox) ──
// ── fill patterns like in Faction View (same colour, different stripes/checks) ──
function PatternDef({ i }: { i: number }) {
  const a = ALLIANCES[i];
  const id = `smp${i}`;
  const P = 14; // pattern period in map units
  const c2 = a.color2;
  switch (a.pattern) {
    case 'h':
      return (
        <pattern id={id} patternUnits="userSpaceOnUse" width={P} height={P}>
          <rect width={P} height={P} fill={a.color} />
          <rect width={P} height={P / 2} fill={c2} />
        </pattern>
      );
    case 'v':
      return (
        <pattern id={id} patternUnits="userSpaceOnUse" width={P} height={P}>
          <rect width={P} height={P} fill={a.color} />
          <rect width={P / 2} height={P} fill={c2} />
        </pattern>
      );
    case 'd':
      return (
        <pattern id={id} patternUnits="userSpaceOnUse" width={P} height={P} patternTransform="rotate(-45)">
          <rect width={P} height={P} fill={a.color} />
          <rect width={P / 2} height={P} fill={c2} />
        </pattern>
      );
    case 'c':
      return (
        <pattern id={id} patternUnits="userSpaceOnUse" width={P * 1.4} height={P * 1.4} patternTransform="rotate(45)">
          <rect width={P * 1.4} height={P * 1.4} fill={a.color} />
          <rect width={P * 0.7} height={P * 0.7} fill={c2} />
          <rect x={P * 0.7} y={P * 0.7} width={P * 0.7} height={P * 0.7} fill={c2} />
        </pattern>
      );
    case 'q':
      return (
        <pattern id={id} patternUnits="userSpaceOnUse" width={P * 1.4} height={P * 1.4}>
          <rect width={P * 1.4} height={P * 1.4} fill={a.color} />
          <rect width={P * 0.7} height={P * 0.7} fill={c2} />
          <rect x={P * 0.7} y={P * 0.7} width={P * 0.7} height={P * 0.7} fill={c2} />
        </pattern>
      );
    case 'dm':
      return (
        <pattern id={id} patternUnits="userSpaceOnUse" width={P * 1.6} height={P * 1.6}>
          <rect width={P * 1.6} height={P * 1.6} fill={a.color} />
          <polygon points={`${P * 0.8},${P * 0.4} ${P * 1.2},${P * 0.8} ${P * 0.8},${P * 1.2} ${P * 0.4},${P * 0.8}`} fill={c2} />
        </pattern>
      );
    case 'ch':
      return (
        <pattern id={id} patternUnits="userSpaceOnUse" width={P * 2} height={P}>
          <rect width={P * 2} height={P} fill={a.color} />
          <polyline points={`0,${P * 0.75} ${P},${P * 0.25} ${P * 2},${P * 0.75}`} fill="none" stroke={c2} strokeWidth={P * 0.3} />
        </pattern>
      );
    default:
      return null;
  }
}
const PATTERN_DEFS = (
  <defs>
    {ALLIANCES.map((a) => (a.pattern !== 'plain' ? <PatternDef key={a.idx} i={a.idx} /> : null))}
  </defs>
);

const Tiles = memo(function Tiles({ hl, sel, lang, patterns }: { hl: number | null; sel: string | null; lang: Lang; patterns: boolean }) {
  const t = S[lang];
  return (
    <g>
      {DRAW_ORDER.map((a) => {
        const al = a.owner >= 0 ? ALLIANCES[a.owner] : null;
        const fill = al ? (patterns && al.pattern !== 'plain' ? `url(#smp${al.idx})` : al.color) : undefined;
        const pad = a.city ? 3 : a.zone === 8153 ? 2 : 1;
        const cls = [
          'sm-a',
          a.city && 'sm-city',
          (a.type === 'WS' || a.type === 'CAP') && 'sm-core',
          a.owner === -1 && 'sm-free',
          a.owner === -2 && 'sm-unknown',
          hl != null && a.owner === hl && 'sm-on',
          hl != null && a.owner !== hl && a.owner >= 0 && 'sm-off',
          sel === keyOf(a) && 'sm-sel',
        ]
          .filter(Boolean)
          .join(' ');
        return (
          <rect
            key={keyOf(a)}
            data-a={keyOf(a)}
            x={a.x + pad}
            y={a.y + pad}
            width={a.w - pad * 2}
            height={a.h - pad * 2}
            rx={a.city ? 3 : 1}
            className={cls}
            style={fill ? { fill } : undefined}
          >
            <title>{`#${a.zone} · ${typeName(a.type, a.zone, lang)}${a.level ? ` Lv. ${a.level}` : ''} · ${
              a.owner >= 0 ? fullTag(a.owner) : a.owner === -2 ? t.unknown : t.free
            }`}</title>
          </rect>
        );
      })}
    </g>
  );
});

export default function SeasonMap({ lang }: { lang: Lang }) {
  const t = S[lang];
  const [server, setServer] = useState<number>(0);
  const [query, setQuery] = useState('');
  const [hl, setHl] = useState<number | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [legendOpen, setLegendOpen] = useState(true);
  const [sortKey, setSortKey] = useState<string>('total');
  const [sortDesc, setSortDesc] = useState(true);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<{ w: number; h: number } | null>(null);
  const [view, setView] = useState<View | null>(null);
  const ptrs = useRef(new Map<number, { x: number; y: number }>());
  const gesture = useRef<{ moved: number; startX: number; startY: number; multi: boolean } | null>(null);

  // ── view helpers ──
  const fitRect = useCallback((w: number, h: number, r: { x: number; y: number; w: number; h: number }, maxS = MAX_S): View => {
    const s = Math.min(w / r.w, h / r.h, maxS);
    return { s, x: r.x + r.w / 2 - w / 2 / s, y: r.y + r.h / 2 - h / 2 / s };
  }, []);
  const fitAll = useCallback(
    (w: number, h: number) => fitRect(w, h, { x: -PAD, y: -PAD, w: MAP_SIZE + 2 * PAD, h: MAP_SIZE + 2 * PAD }),
    [fitRect],
  );
  const minS = box ? fitAll(box.w, box.h).s * 0.85 : 0.1;

  const clampView = useCallback(
    (v: View): View => {
      if (!box) return v;
      const s = Math.min(MAX_S, Math.max(minS, v.s));
      const vw = box.w / s;
      const vh = box.h / s;
      const cx = Math.min(MAP_SIZE, Math.max(0, v.x + vw / 2));
      const cy = Math.min(MAP_SIZE, Math.max(0, v.y + vh / 2));
      return { s, x: cx - vw / 2, y: cy - vh / 2 };
    },
    [box, minS],
  );

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => {
      const w = Math.round(e.contentRect.width);
      const h = Math.round(e.contentRect.height);
      setBox((b) => (b && b.w === w && b.h === h ? b : { w, h }));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    if (box && !view) setView(fitAll(box.w, box.h));
  }, [box, view, fitAll]);
  useEffect(() => {
    if (box && box.w < 600) setLegendOpen(false);
  }, [box]);

  const zoomAt = useCallback(
    (px: number, py: number, f: number) =>
      setView((v) => {
        if (!v) return v;
        const s = Math.min(MAX_S, Math.max(minS, v.s * f));
        const mx = v.x + px / v.s;
        const my = v.y + py / v.s;
        return clampView({ s, x: mx - px / s, y: my - py / s });
      }),
    [clampView, minS],
  );

  // wheel zoom needs a non-passive listener to stop the page from scrolling
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      const d = e.deltaMode === 1 ? e.deltaY * 30 : e.deltaY;
      zoomAt(e.clientX - r.left, e.clientY - r.top, Math.exp(-d * 0.0018));
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [zoomAt]);

  const flyTo = (r: { x: number; y: number; w: number; h: number }, maxS = 2.6) => {
    if (box) setView(clampView(fitRect(box.w, box.h, r, maxS)));
  };
  const flyToAlliance = (o: number) => {
    const tiles = AREAS.filter((a) => a.owner === o);
    if (!tiles.length) return;
    const x0 = Math.min(...tiles.map((a) => a.x));
    const y0 = Math.min(...tiles.map((a) => a.y));
    const x1 = Math.max(...tiles.map((a) => a.x + a.w));
    const y1 = Math.max(...tiles.map((a) => a.y + a.h));
    flyTo({ x: x0 - 80, y: y0 - 80, w: x1 - x0 + 160, h: y1 - y0 + 160 });
  };
  const pickAlliance = (o: number) => {
    if (hl === o) {
      setHl(null);
      return;
    }
    setHl(o);
    flyToAlliance(o);
  };

  // ── pointer: drag to pan, pinch to zoom, tap to select ──
  const onDown = (e: RPointerEvent<HTMLDivElement>) => {
    if ((e.target as Element).closest('.sm-ctrl, .sm-legend-box')) return;
    ptrs.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    e.currentTarget.setPointerCapture(e.pointerId);
    if (ptrs.current.size === 1) gesture.current = { moved: 0, startX: e.clientX, startY: e.clientY, multi: false };
    else if (gesture.current) gesture.current.multi = true;
  };
  const onMove = (e: RPointerEvent<HTMLDivElement>) => {
    const p = ptrs.current.get(e.pointerId);
    if (!p || !wrapRef.current) return;
    const r = wrapRef.current.getBoundingClientRect();
    if (ptrs.current.size === 1) {
      const dx = e.clientX - p.x;
      const dy = e.clientY - p.y;
      if (gesture.current) gesture.current.moved += Math.abs(dx) + Math.abs(dy);
      setView((v) => (v ? clampView({ ...v, x: v.x - dx / v.s, y: v.y - dy / v.s }) : v));
    } else if (ptrs.current.size === 2) {
      const [a, b] = [...ptrs.current.entries()];
      const other = a[0] === e.pointerId ? b[1] : a[1];
      const d0 = Math.hypot(p.x - other.x, p.y - other.y);
      const d1 = Math.hypot(e.clientX - other.x, e.clientY - other.y);
      if (d0 > 0) zoomAt((e.clientX + other.x) / 2 - r.left, (e.clientY + other.y) / 2 - r.top, d1 / d0);
    }
    ptrs.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
  };
  const onUp = (e: RPointerEvent<HTMLDivElement>) => {
    const had = ptrs.current.delete(e.pointerId);
    const g = gesture.current;
    if (ptrs.current.size === 0) gesture.current = null;
    if (!had || !g || g.multi || g.moved > 6) return;
    const hit = (document.elementFromPoint(e.clientX, e.clientY) as Element | null)?.closest('[data-a]');
    setSel(hit ? hit.getAttribute('data-a') : null);
  };

  // ── labels (only what is on screen) ──
  const labels = useMemo(() => {
    if (!view || !box) return null;
    const { s } = view;
    const x0 = view.x;
    const y0 = view.y;
    const x1 = view.x + box.w / s;
    const y1 = view.y + box.h / s;
    const inView = (x: number, y: number, m = 60) => x > x0 - m && x < x1 + m && y > y0 - m && y < y1 + m;
    const fs = (px: number) => px / s;
    const out: ReactElement[] = [];
    if (s < TILE_LABELS_AT) {
      // one label per territory block, biggest first, skipping overlaps (screen space)
      const minSize = s < 0.22 ? 6 : s < 0.32 ? 3 : s < 0.55 ? 2 : 1;
      const showServer = s >= 0.32;
      const taken: { x0: number; y0: number; x1: number; y1: number }[] = [];
      for (const b of BLOCKS) {
        if (b.tiles.length < minSize || !inView(b.x, b.y)) continue;
        const al = ALLIANCES[b.owner];
        const big = b.tiles.length >= 6;
        const px = big ? 12.5 : 11;
        const w = (al.tag.length + 2) * px * 0.62 + 6;
        const h = showServer ? px * 2.1 : px * 1.2;
        const sx = (b.x - x0) * s;
        const sy = (b.y - y0) * s;
        const r = { x0: sx - w / 2, y0: sy - h / 2, x1: sx + w / 2, y1: sy + h / 2 };
        if (taken.some((q) => r.x0 < q.x1 && r.x1 > q.x0 && r.y0 < q.y1 && r.y1 > q.y0)) continue;
        taken.push(r);
        const dim = hl != null && b.owner !== hl;
        out.push(
          <text
            key={`b${b.zone}:${b.tiles[0].i}`}
            x={b.x}
            y={b.y}
            className={`sm-lbl${dim ? ' sm-lbl-dim' : ''}`}
            style={{ fontSize: fs(px), strokeWidth: fs(3) }}
          >
            {showServer && (
              <tspan x={b.x} dy={fs(-px * 0.35)} className="sm-lbl-srv" style={{ fontSize: fs(px * 0.78) }}>
                #{al.server}
              </tspan>
            )}
            <tspan x={b.x} dy={showServer ? fs(px * 1.05) : fs(px * 0.36)}>
              [{al.tag}]
            </tspan>
          </text>,
        );
      }
    } else {
      // every tile: type+level, owner tag (+ server when there is room)
      for (const a of AREAS) {
        if (!inView(a.cx, a.cy)) continue;
        const room = Math.min(a.w, a.h) * s; // tile size on screen (px)
        const px = Math.max(10, Math.min(16, room * 0.11));
        const withSrv = a.owner >= 0 && room > 105;
        const dim = hl != null && a.owner !== hl && a.owner >= 0;
        const lines: [string, string][] = [[typeCode(a), 'sm-lbl-type']];
        if (a.owner >= 0) lines.push([withSrv ? fullTag(a.owner) : tagOf(a.owner), '']);
        else if (a.owner === -2) lines.push(['?', 'sm-lbl-type']);
        const lh = px * 1.15;
        out.push(
          <text
            key={keyOf(a)}
            x={a.cx}
            y={a.cy}
            className={`sm-lbl${dim ? ' sm-lbl-dim' : ''}${a.owner === -1 ? ' sm-lbl-free' : ''}`}
            style={{ fontSize: fs(px), strokeWidth: fs(3) }}
          >
            {lines.map(([txt, cls], k) => (
              <tspan key={k} x={a.cx} dy={fs(k === 0 ? -((lines.length - 1) * lh) / 2 + px * 0.35 : lh)} className={cls}>
                {txt}
              </tspan>
            ))}
          </text>,
        );
      }
    }
    return out;
  }, [view, box, hl]);

  // ── side panel data ──
  const list = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ALLIANCES.filter((a) => (!server || a.server === server) && (!q || a.tag.toLowerCase().includes(q)))
      .map((a) => ({ a, s: STATS[a.idx] }))
      .filter((x) => x.s.total > 0)
      .sort((p, q2) => q2.s.total - p.s.total || p.a.tag.localeCompare(q2.a.tag));
  }, [server, query]);
  const sortVal = (a: (typeof ALLIANCES)[number], st: (typeof STATS)[number]): number | string => {
    if (sortKey === 'name') return a.tag.toLowerCase();
    if (sortKey === 'server') return a.server;
    if (sortKey === 'total') return st.total;
    if (sortKey === 'inf') return st.influence;
    if (sortKey === 'blocks') return st.blocks;
    if (sortKey.startsWith('t:')) return st.types[sortKey.slice(2) as SeasonType] ?? 0;
    if (sortKey.startsWith('b:')) return st.buffs[sortKey.slice(2) as (typeof BUFFS)[number]] ?? 0;
    return 0;
  };
  const rows = [...list].sort((p, q) => {
    const x = sortVal(p.a, p.s);
    const y = sortVal(q.a, q.s);
    const c = typeof x === 'string' ? x.localeCompare(y as string) : (x as number) - (y as number);
    return (sortDesc ? -c : c) || q.s.total - p.s.total || p.a.tag.localeCompare(q.a.tag);
  });
  const sortBy = (key: string) => {
    if (key === sortKey) setSortDesc((d) => !d);
    else {
      setSortKey(key);
      setSortDesc(key !== 'name');
    }
  };
  const Th = ({ k, children, title }: { k: string; children: ReactNode; title?: string }) => (
    <th title={title} aria-sort={sortKey === k ? (sortDesc ? 'descending' : 'ascending') : 'none'}>
      <button type="button" className={`sm-sort${sortKey === k ? ' sm-sort-on' : ''}`} onClick={() => sortBy(k)}>
        {children}
        <span className="sm-sort-ic">{sortKey === k ? (sortDesc ? '▼' : '▲') : '↕'}</span>
      </button>
    </th>
  );
  const servers = useMemo(() => [...new Set(ALLIANCES.map((a) => a.server))].sort((a, b) => a - b), []);
  const selA = sel ? AREA_BY_KEY.get(sel) ?? null : null;
  const hlStats = hl != null ? STATS[hl] : null;

  return (
    <div className="sm">
      <div className="sm-layout">
        <section className="sm-mapcol">
          <div
            ref={wrapRef}
            className="sm-map"
            onPointerDown={onDown}
            onPointerMove={onMove}
            onPointerUp={onUp}
            onPointerCancel={onUp}
          >
            {view && box && (
              <svg
                className="sm-svg"
                width={box.w}
                height={box.h}
                viewBox={`${view.x} ${view.y} ${box.w / view.s} ${box.h / view.s}`}
                role="img"
                aria-label="Season 6 map"
              >
                <rect x={-PAD * 4} y={-PAD * 4} width={MAP_SIZE + PAD * 8} height={MAP_SIZE + PAD * 8} className="sm-bg" />
                {PATTERN_DEFS}
                <Tiles hl={hl} sel={sel} lang={lang} patterns={view.s >= 0.3} />
                {ZONES.map((z) => (
                  <rect
                    key={z.id}
                    x={z.col * ZONE_SIZE}
                    y={z.row * ZONE_SIZE}
                    width={ZONE_SIZE}
                    height={ZONE_SIZE}
                    className={`sm-zone sm-zone-${z.group ?? 'c'}`}
                  />
                ))}
                <g className="sm-labels">{labels}</g>
                {ZONES.map((z) => (
                  <text
                    key={z.id}
                    x={z.col * ZONE_SIZE + 8 / view.s}
                    y={z.row * ZONE_SIZE + 24 / view.s}
                    className="sm-zlabel"
                    style={{ fontSize: 17 / view.s, strokeWidth: 4 / view.s }}
                  >
                    #{z.id}
                  </text>
                ))}
              </svg>
            )}

            <div className="sm-ctrl" role="group">
              <button type="button" aria-label={t.zoomIn} title={t.zoomIn} onClick={() => box && zoomAt(box.w / 2, box.h / 2, 1.6)}>
                <Plus size={17} />
              </button>
              <button type="button" aria-label={t.zoomOut} title={t.zoomOut} onClick={() => box && zoomAt(box.w / 2, box.h / 2, 1 / 1.6)}>
                <Minus size={17} />
              </button>
              <button type="button" aria-label={t.fit} title={t.fit} onClick={() => box && setView(fitAll(box.w, box.h))}>
                <Maximize2 size={15} />
              </button>
            </div>

            <div className={`sm-legend-box${legendOpen ? '' : ' sm-legend-closed'}`}>
              <button type="button" className="sm-legend-toggle" onClick={() => setLegendOpen((o) => !o)}>
                {t.legend} {legendOpen ? <ChevronDown size={14} /> : <ChevronUp size={14} />}
              </button>
              {legendOpen && (
                <>
                  <ul className="sm-types">
                    {TYPE_ORDER.map((k) => (
                      <li key={k}>
                        <b>{k}</b> {t.types[k]}
                      </li>
                    ))}
                  </ul>
                  <ul className="sm-keys">
                    <li>
                      <i className="sm-sw sm-sw-free" /> {t.legendFree}
                    </li>
                    <li>
                      <i className="sm-sw sm-sw-unknown" /> {t.legendUnknown}
                    </li>
                    <li>
                      <i className="sm-sw sm-sw-b" /> {t.factionB}
                    </li>
                    <li>
                      <i className="sm-sw sm-sw-a" /> {t.factionA}
                    </li>
                  </ul>
                  <p className="sm-names">{t.names}</p>
                </>
              )}
            </div>
          </div>
          <p className="sm-hint">{t.hint}</p>
        </section>

        <aside className="sm-side">
          <div className="card sm-card">
            <h3>{t.selected}</h3>
            {selA ? (
              <dl className="sm-dl">
                <dt>{t.zone}</dt>
                <dd>#{selA.zone}</dd>
                <dt>{t.type}</dt>
                <dd>
                  <b>{selA.type}</b> {typeName(selA.type, selA.zone, lang)}
                  {selA.level ? ` · ${t.level} ${selA.level}` : ''}
                </dd>
                <dt>{t.owner}</dt>
                <dd>
                  {selA.owner >= 0 ? (
                    <button type="button" className="sm-link" onClick={() => pickAlliance(selA.owner)}>
                      <i className="sm-sw" style={{ background: ALLIANCES[selA.owner].color }} /> {fullTag(selA.owner)}
                    </button>
                  ) : selA.owner === -2 ? (
                    t.unknown
                  ) : (
                    t.free
                  )}
                </dd>
              </dl>
            ) : (
              <p className="sm-muted">{t.pick}</p>
            )}
          </div>

          <div className="card sm-card">
            <h3>{t.alliances}</h3>
            <div className="sm-filters">
              <select value={server} onChange={(e) => setServer(Number(e.target.value))} aria-label={t.allServers}>
                <option value={0}>{t.allServers}</option>
                {servers.map((s) => (
                  <option key={s} value={s}>
                    #{s}
                  </option>
                ))}
              </select>
              <label className="sm-search">
                <Search size={14} />
                <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t.search} />
              </label>
            </div>
            <div className="sm-btns">
              {HOME_IDX >= 0 && (
                <button type="button" className="sm-btn" onClick={() => (hl === HOME_IDX ? flyToAlliance(HOME_IDX) : pickAlliance(HOME_IDX))}>
                  {t.highlightHome}
                </button>
              )}
              {hl != null && (
                <button type="button" className="sm-btn" onClick={() => setHl(null)}>
                  <X size={14} /> {t.clear}
                </button>
              )}
            </div>
            {hl != null && hlStats && (
              <p className="sm-hlinfo">
                <i className="sm-sw" style={{ background: ALLIANCES[hl].color }} /> <b>{fullTag(hl)}</b> · {hlStats.total} {t.areas} ·{' '}
                {hlStats.cities} {t.cities}
                <br />
                {t.spread}:{' '}
                {Object.entries(hlStats.byZone)
                  .sort((a, b) => b[1] - a[1])
                  .map(([z, n]) => `#${z} (${n})`)
                  .join(', ')}
              </p>
            )}
            <ul className="sm-list">
              {list.map(({ a, s }) => (
                <li key={a.key}>
                  <button type="button" className={`sm-row${hl === a.idx ? ' sm-row-on' : ''}`} onClick={() => pickAlliance(a.idx)}>
                    <i className="sm-sw" style={{ background: a.color }} />
                    <span className="sm-tag">
                      <small>#{a.server}</small> {a.tag}
                    </span>
                    <span className="sm-num">
                      {s.total}
                      <small> · {s.cities}</small>
                    </span>
                  </button>
                </li>
              ))}
              {!list.length && <li className="sm-muted">{t.none}</li>}
            </ul>
            <p className="sm-muted sm-small">
              {t.areas} · {t.cities}
            </p>
          </div>

          <div className="card sm-card">
            <h3>{t.zonesTitle}</h3>
            <ul className="sm-zones">
              {ZONES.map((z) => {
                const st = ZONE_STATS[z.id];
                return (
                  <li key={z.id}>
                    <button
                      type="button"
                      className="sm-row"
                      onClick={() => flyTo({ x: z.col * ZONE_SIZE - 20, y: z.row * ZONE_SIZE - 20, w: ZONE_SIZE + 40, h: ZONE_SIZE + 40 }, MAX_S)}
                    >
                      <i className={`sm-sw sm-sw-${z.group === 'A' ? 'a' : z.group === 'B' ? 'b' : 'c'}`} />
                      <span className="sm-tag">
                        #{z.id}
                        {z.group == null ? ` · ${t.centre}` : ''}
                      </span>
                      <span className="sm-num">
                        {st.owned + st.unknown}/{st.total} <small>{t.owned}</small>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        </aside>
      </div>

      <div className="card sm-summary">
        <h3>{t.summary}</h3>
        <p className="sm-muted sm-small">{t.summaryHint}</p>
        <div className="sm-tablewrap">
          <table>
            <thead>
              <tr>
                <Th k="name">{t.alliances}</Th>
                <Th k="total">{t.total}</Th>
                {OWNED_TYPES.map((ty) => (
                  <Th key={ty} k={`t:${ty}`} title={t.types[ty]}>
                    {ty}
                  </Th>
                ))}
                {BUFFS.map((b) => (
                  <Th key={b} k={`b:${b}`}>
                    {buffNames[lang][b]}
                  </Th>
                ))}
                <Th k="inf">{t.influence}</Th>
                <Th k="blocks">{t.blocks}</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ a, s: st }) => {
                const split = st.blocks > Object.keys(st.byZone).length;
                return (
                  <tr
                    key={a.key}
                    className={hl === a.idx ? 'sm-tr-on' : ''}
                    onClick={() => {
                      pickAlliance(a.idx);
                      wrapRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    }}
                  >
                    <td>
                      <i className="sm-sw" style={{ background: a.color }} /> <small>#{a.server}</small> <b>{a.tag}</b>
                    </td>
                    <td>
                      <b>{st.total}</b>
                    </td>
                    {OWNED_TYPES.map((ty) => (
                      <td key={ty}>{st.types[ty] ?? 0}</td>
                    ))}
                    {BUFFS.map((b) => (
                      <td key={b}>{st.buffs[b] ? `+${+st.buffs[b]!.toFixed(1)}%` : '–'}</td>
                    ))}
                    <td>{st.influence ? st.influence.toLocaleString(lang) : '–'}</td>
                    <td className={split ? 'sm-warn' : ''} title={split ? t.blocksWarn : undefined}>
                      {st.blocks}
                      {split ? ' ⚠' : ''}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="sm-muted sm-small">
          ⚠ {t.blocksWarn} {t.buffNote}
        </p>
      </div>
    </div>
  );
}
