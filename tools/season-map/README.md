# Season map pipeline (Faction View videos → `src/data/season-map.json`)

Rebuilds the owners on the full Season 6 map (`/wilayah/`) from screen recordings
that pan over each warzone in **Faction View** (one video per server, named `<server>.mp4`).
Needs `pip install opencv-python-headless numpy` and ffmpeg. Run everything from a work dir
(e.g. `work/`), with the videos in `../drive/` (or set `VIDEOS=`).

1. Frames: `ffmpeg -i ../drive/Z.mp4 -vf "fps=30,scale=960:540" -q:v 3 fZ/%04d.jpg`
   and minimap crops: `ffmpeg -i ../drive/Z.mp4 -vf "fps=30,crop=160:160:1762:0" mmZ/%04d.png`
2. `python3 -I mmtrack.py Z` — tracks the orange view box on the minimap (absolute position).
3. `python3 -I ortho.py Z` — top-down mosaic `oZ.png` (per-video zoom, lattice snapping).
4. `python3 -I sample.py Z [dx dy]` — colour samples per tile. `dx dy` shifts the zone origin
   by whole cells when the grid is off; check with `centers.py` (Sanctuary + 4 Outposts must sit
   in the boxes) and `recon.py Z` (mosaic vs. samples side by side).
   Dec 2026 run: `1297 -1 0`, `1276 0 1`, `1281 -1 0`, `8153 0 1`, others `0 0`.
5. `python3 -I classify.py Z` — colour clusters → connected territories `cZ.jpg`.
6. `python3 -I labels.py Z` — label crops `LZ.png` (one per territory); read them and write
   `tags/Z.txt` (`<component> <server> <TAG>`, `- -` = unclaimed).
7. `python3 -I build.py season-map.json` — merges everything; copy to `src/data/`.

Layouts: outer warzones = `territory-1196.json` rotated (see `ROT` in `sample.py`/`season.ts`);
#8153 = 20×20 cells of 50 units (ring of Fishing Grounds lv 5–7, altars, 2×2 capital).

## Update from screenshots (used since 16 Dec 2026)
Input: Drive folder with 135 files `<server>-b<row 1-5>-k<col 1-3>.jpg` (Faction View, 2560×1440, 15 per warzone).
`work/` needs only `s<zone>.json` + `c<zone>.json` (from sample.py / classify.py).
1. `git mv shots shotsfix archive/<date>/`, then create both again empty.
2. `shots_ocr.py <imgdir> det <zone>...` (set `OMP_THREAD_LIMIT=1`, 4 processes ≈ 10 min); #8153 also `shots_level.py <imgdir> det 8153`.
3. `shots_tags.py det` — raw spellings per matched alliance; look at any that never match exactly: a new alliance
   (→ `newtags.json`) or a wrong spelling in our data (→ `tagfix.json`).
4. `shots_place.py det <work> r<zone>.json <zone>` (for 8153 set `H0FILE=r1196.json`), then `shots_merge.py <work> . <zone>...`.
5. `shots_unread.py <imgdir> . <work> <zone> u<zone>.png` — read every tile OCR could not decide by eye → `shotsfix/<zone>.txt`.
   Repeat until 0 unread: no tile may fall back to older data. `shots_big.py` zooms one tile. A cyan label ribbon = MAAX.
6. `shots_colorcheck.py <imgdir> . <work> cc.json <zone>...` — independent check of owner vs. fill colour; explain every flag.
7. Set `updatedAt`/`source` in `build.py`, run `build.py season-map.json`, copy to `src/data/`.
