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
