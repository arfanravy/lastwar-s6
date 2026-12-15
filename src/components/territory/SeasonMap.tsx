import { useMemo, useRef, useState } from 'react';
import type { PointerEvent as RPointerEvent } from 'react';
import { Minus, Plus, Search, X } from 'lucide-react';
import type { Lang } from '../../config';
import { ALLIANCES, AREAS, DRAW_ORDER, MAP_SIZE, SEASON_UPDATED, STATS, ZONES, ZONE_SIZE, ZONE_STATS } from '../../lib/territory/season';
import type { SeasonArea, SeasonType } from '../../lib/territory/season';
import './season.css';

const HOME = 1196;
const HOME_TAG = 'MAAX';
const ZOOMS = [1, 1.5, 2, 3, 4];

const S = {
  id: {
    note: `Data dari rekaman layar Faction View tiap warzone (${SEASON_UPDATED}). Pemilik dibaca dari label in-game, batas wilayah dari warna di video — perkiraan, beberapa petak bisa keliru. Abu-abu = sudah dikuasai tapi pemiliknya belum terbaca.`,
    zoom: 'Zoom',
    allServers: 'Semua server',
    search: 'Cari tag…',
    highlightHome: 'Sorot MAAX',
    clear: 'Hapus sorotan',
    alliances: 'Aliansi',
    areas: 'petak',
    cities: 'kota',
    selected: 'Petak terpilih',
    pick: 'Klik petak di peta untuk melihat detailnya. Klik aliansi di daftar untuk menyorot wilayahnya.',
    owner: 'Pemilik',
    free: 'Belum dikuasai',
    unknown: 'Dikuasai (belum terbaca)',
    zone: 'Warzone',
    level: 'Lv',
    spread: 'Tersebar di',
    zonesTitle: 'Warzone',
    owned: 'dikuasai',
    legendFree: 'Kosong',
    legendUnknown: 'Belum terbaca',
    drag: 'Seret untuk menggeser peta saat di-zoom.',
    none: 'Tidak ada aliansi yang cocok.',
    factionA: 'Faksi Deepwood',
    factionB: 'Faksi Wetland',
    centre: 'Pusat',
  },
  en: {
    note: `Data from Faction View screen recordings of each warzone (${SEASON_UPDATED}). Owners read from in-game labels, borders from the colours in the video — an estimate, some tiles may be wrong. Grey = claimed but owner not read yet.`,
    zoom: 'Zoom',
    allServers: 'All servers',
    search: 'Search tag…',
    highlightHome: 'Highlight MAAX',
    clear: 'Clear highlight',
    alliances: 'Alliances',
    areas: 'tiles',
    cities: 'cities',
    selected: 'Selected tile',
    pick: 'Click a tile on the map to see its details. Click an alliance in the list to highlight its territory.',
    owner: 'Owner',
    free: 'Unclaimed',
    unknown: 'Claimed (owner not read)',
    zone: 'Warzone',
    level: 'Lv',
    spread: 'Present in',
    zonesTitle: 'Warzones',
    owned: 'claimed',
    legendFree: 'Unclaimed',
    legendUnknown: 'Not read',
    drag: 'Drag to pan the map when zoomed in.',
    none: 'No matching alliance.',
    factionA: 'Deepwood faction',
    factionB: 'Wetland faction',
    centre: 'Centre',
  },
};

const ZONE_GROUP = new Map(ZONES.map((z) => [z.id, z.group]));

function typeName(t: SeasonType, zone: number, lang: Lang): string {
  const land = ZONE_GROUP.get(zone) === 'A' ? 'Deepwood' : 'Wetland';
  switch (t) {
    case 'WS':
      return `${land} Sanctuary`;
    case 'WA':
      return `${land} Assembly`;
    case 'WB':
      return `${land} Barracks`;
    case 'WV':
      return `${land} Village`;
    case 'WO':
      return lang === 'id' ? 'Outpost' : 'Outpost';
    case 'TP':
      return 'Trade Post';
    case 'CON':
      return 'Console';
    case 'FG':
      return 'Fishing Ground';
    case 'ALT':
      return lang === 'id' ? 'Altar (Cobra/Echo)' : 'Altar (Cobra/Echo)';
    case 'CAP':
      return lang === 'id' ? 'Ibu kota season' : 'Season capital';
  }
}

const allianceLabel = (o: number) => (o >= 0 ? `#${ALLIANCES[o].server} [${ALLIANCES[o].tag}]` : '');
const HOME_IDX = ALLIANCES.findIndex((a) => a.server === HOME && a.tag === HOME_TAG);

export default function SeasonMap({ lang }: { lang: Lang }) {
  const t = S[lang];
  const [zoom, setZoom] = useState(1);
  const [server, setServer] = useState<number | 0>(0);
  const [query, setQuery] = useState('');
  const [hl, setHl] = useState<number | null>(null);
  const [sel, setSel] = useState<SeasonArea | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; sl: number; st: number; moved: boolean } | null>(null);

  const list = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ALLIANCES.filter((a) => (!server || a.server === server) && (!q || a.tag.toLowerCase().includes(q)))
      .map((a) => ({ a, s: STATS[a.idx] }))
      .filter((x) => x.s.total > 0)
      .sort((p, q2) => q2.s.total - p.s.total || p.a.tag.localeCompare(q2.a.tag));
  }, [server, query]);

  const servers = useMemo(() => [...new Set(ALLIANCES.map((a) => a.server))].sort((a, b) => a - b), []);

  const fillOf = (a: SeasonArea) => {
    if (a.owner >= 0) return ALLIANCES[a.owner].color;
    return a.owner === -2 ? 'var(--sm-unknown)' : undefined;
  };

  // pointer: drag to pan, click (no movement) to select
  const onDown = (e: RPointerEvent<HTMLDivElement>) => {
    const el = scrollRef.current;
    if (!el) return;
    drag.current = { x: e.clientX, y: e.clientY, sl: el.scrollLeft, st: el.scrollTop, moved: false };
  };
  const onMove = (e: RPointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    const el = scrollRef.current;
    if (!d || !el || e.pointerType === 'touch') return;
    const dx = e.clientX - d.x;
    const dy = e.clientY - d.y;
    if (!d.moved && Math.abs(dx) + Math.abs(dy) > 5) {
      d.moved = true;
      el.setPointerCapture(e.pointerId);
    }
    if (d.moved) {
      el.scrollLeft = d.sl - dx;
      el.scrollTop = d.st - dy;
    }
  };
  const onUp = (e: RPointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    drag.current = null;
    if (d?.moved) return;
    const hit = (document.elementFromPoint(e.clientX, e.clientY) as Element | null)?.closest('[data-a]');
    if (!hit) return;
    const [zone, i] = hit.getAttribute('data-a')!.split(':').map(Number);
    setSel(AREAS.find((a) => a.zone === zone && a.i === i) ?? null);
  };

  const changeZoom = (dir: 1 | -1) => {
    const el = scrollRef.current;
    const next = ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, ZOOMS.indexOf(zoom) + dir))];
    if (!el || next === zoom) return;
    // keep the view centred
    const cx = (el.scrollLeft + el.clientWidth / 2) / el.scrollWidth;
    const cy = (el.scrollTop + el.clientHeight / 2) / el.scrollHeight;
    setZoom(next);
    requestAnimationFrame(() => {
      el.scrollLeft = cx * el.scrollWidth - el.clientWidth / 2;
      el.scrollTop = cy * el.scrollHeight - el.clientHeight / 2;
    });
  };

  const selStats = hl != null ? STATS[hl] : null;

  return (
    <div className="sm">
      <p className="sm-note">{t.note}</p>

      <div className="sm-layout">
        <section className="sm-mapcol">
          <div className="sm-tools">
            <div className="sm-legend">
              <span>
                <i className="sm-sw sm-sw-free" /> {t.legendFree}
              </span>
              <span>
                <i className="sm-sw sm-sw-unknown" /> {t.legendUnknown}
              </span>
              <span>
                <i className="sm-sw sm-sw-a" /> {t.factionA}
              </span>
              <span>
                <i className="sm-sw sm-sw-b" /> {t.factionB}
              </span>
            </div>
            <div className="sm-zoom" role="group" aria-label={t.zoom}>
              <button type="button" className="sm-icon" aria-label="-" disabled={zoom <= ZOOMS[0]} onClick={() => changeZoom(-1)}>
                <Minus size={15} />
              </button>
              <span>{zoom}×</span>
              <button
                type="button"
                className="sm-icon"
                aria-label="+"
                disabled={zoom >= ZOOMS[ZOOMS.length - 1]}
                onClick={() => changeZoom(1)}
              >
                <Plus size={15} />
              </button>
            </div>
          </div>
          <div
            ref={scrollRef}
            className={`sm-scroll${zoom > 1 ? ' sm-pan' : ''}`}
            onPointerDown={onDown}
            onPointerMove={onMove}
            onPointerUp={onUp}
            onPointerCancel={() => (drag.current = null)}
          >
            <svg
              className={`sm-svg${hl != null ? ' sm-dim' : ''}`}
              style={{ width: `${zoom * 100}%` }}
              viewBox={`-10 -10 ${MAP_SIZE + 20} ${MAP_SIZE + 20}`}
              role="img"
              aria-label="Season 6 map"
            >
              <rect x={-10} y={-10} width={MAP_SIZE + 20} height={MAP_SIZE + 20} className="sm-bg" />
              {DRAW_ORDER.map((a) => {
                const fill = fillOf(a);
                const on = hl != null && a.owner === hl;
                const pad = a.city ? 4 : a.zone === 8153 ? 2.5 : 1.5;
                const title = `#${a.zone} · ${typeName(a.type, a.zone, lang)}${a.level ? ` Lv. ${a.level}` : ''}${a.owner >= 0 ? ` · ${allianceLabel(a.owner)}` : a.owner === -2 ? ` · ${t.unknown}` : ''}`;
                return (
                  <rect
                    key={`${a.zone}:${a.i}`}
                    data-a={`${a.zone}:${a.i}`}
                    x={a.x + pad}
                    y={a.y + pad}
                    width={a.w - pad * 2}
                    height={a.h - pad * 2}
                    rx={a.city ? 3 : 1}
                    className={`sm-a${a.city ? ' sm-city' : ''}${a.type === 'WS' || a.type === 'CAP' ? ' sm-core' : ''}${on ? ' sm-on' : ''}${sel === a ? ' sm-sel' : ''}${a.owner === -1 ? ' sm-free' : ''}`}
                    style={fill ? { fill } : undefined}
                  >
                    <title>{title}</title>
                  </rect>
                );
              })}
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
              {ZONES.map((z) => (
                <text key={z.id} x={z.col * ZONE_SIZE + 18} y={z.row * ZONE_SIZE + 62} className="sm-zlabel">
                  #{z.id}
                </text>
              ))}
            </svg>
          </div>
          <p className="sm-hint">{t.drag}</p>
        </section>

        <aside className="sm-side">
          <div className="card sm-card">
            <h3>{t.selected}</h3>
            {sel ? (
              <dl className="sm-dl">
                <dt>{t.zone}</dt>
                <dd>#{sel.zone}</dd>
                <dt>{lang === 'id' ? 'Tipe' : 'Type'}</dt>
                <dd>
                  {typeName(sel.type, sel.zone, lang)}
                  {sel.level ? ` · ${t.level} ${sel.level}` : ''}
                </dd>
                <dt>{t.owner}</dt>
                <dd>
                  {sel.owner >= 0 ? (
                    <button type="button" className="sm-link" onClick={() => setHl(sel.owner)}>
                      <i className="sm-sw" style={{ background: ALLIANCES[sel.owner].color }} /> {allianceLabel(sel.owner)}
                    </button>
                  ) : sel.owner === -2 ? (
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
                <button type="button" className="sm-btn" onClick={() => setHl(HOME_IDX)}>
                  {t.highlightHome}
                </button>
              )}
              {hl != null && (
                <button type="button" className="sm-btn" onClick={() => setHl(null)}>
                  <X size={14} /> {t.clear}
                </button>
              )}
            </div>
            {hl != null && selStats && (
              <p className="sm-hlinfo">
                <i className="sm-sw" style={{ background: ALLIANCES[hl].color }} /> <b>{allianceLabel(hl)}</b> · {selStats.total} {t.areas} ·{' '}
                {selStats.cities} {t.cities}
                <br />
                {t.spread}:{' '}
                {Object.entries(selStats.byZone)
                  .sort((a, b) => b[1] - a[1])
                  .map(([z, n]) => `#${z} (${n})`)
                  .join(', ')}
              </p>
            )}
            <ul className="sm-list">
              {list.map(({ a, s }) => (
                <li key={a.key}>
                  <button
                    type="button"
                    className={`sm-row${hl === a.idx ? ' sm-row-on' : ''}`}
                    onClick={() => setHl(hl === a.idx ? null : a.idx)}
                  >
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
                    <i className={`sm-sw sm-sw-${z.group === 'A' ? 'a' : z.group === 'B' ? 'b' : 'c'}`} />
                    <span>
                      #{z.id}
                      {z.group == null ? ` · ${t.centre}` : ''}
                    </span>
                    <span className="sm-num">
                      {st.owned + st.unknown}/{st.total} {t.owned}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        </aside>
      </div>
    </div>
  );
}
