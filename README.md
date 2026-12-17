# APE RADAR

> 配置、启动与国服说明见 [SETUP.md](SETUP.md)。国服比亚服多一层本地代理（8766），原因写在 SETUP.md 第 4.1 节。

A World of Warships stats page that runs on your own PC: pre-battle radar of both teams, live in-battle numbers (with the ApeRadarLog mod),
your history and statistics read from **your own replays**, ship ratings, builds and matchmaking analysis.

## Start
1. Download `ApeRadar-windows.zip` from Releases, unzip it and run `ApeRadar.exe` inside (or run `python tools/launcher/aperadar.py`, Python 3.10+, `pip install pycryptodome`).
2. Start it. The page opens at `http://127.0.0.1:8765/`. The first time a SETUP window asks for:
   - server (ASIA / EU / NA),
   - your own **application_id** (free, https://developers.wargaming.net → *Standalone*); it stays in `config.json` on your PC,
   - your player name, the game folder and the replay folders (found automatically when possible),
   - whether to install the ApeRadarLog game mod (needs a PnFMods loader, e.g. from the official Mod Station; restart the game afterwards).
3. **SAVE & READ MY REPLAYS** reads your replays and builds the statistics. Later use **UPDATE** at the top of the profile pages.
4. On the RADAR tab click anywhere and pick the game folder so the page can watch for new battles (browser permission).

Turn on replay recording in the game settings to collect data.

## Data
- Your own replays, read on your PC only.
- The official Wargaming public API, with your own application_id: player records, ship encyclopedia (names, tiers, premium / special flags).
- Detailed battle results of every player and battles you left early are decoded with `replayshark`
  (bundled in the Windows build under `tools/wtk/`). It reads the game build that is installed now, so only replays of the current
  game version can be decoded; read new replays before the next game update.
- Ship ratings (`data/server_ships.json`, ASIA): aggregated per ship from a census of about 600,000 ASIA accounts (Wargaming API, 2026-12-11).
  Ship-level totals only; no data of any single player is included.
  The last-90-days part comes from 舰队雷达 V2 / ShipTool, used with the author's permission.
  To use a newer file, set `ratings_url` in `config.json`.
- Badge lines (`data/badge_lines.json`): the base XP needed for each efficiency badge, estimated per ship from the same census.
- Sample data (`data/builds.js` in the download): builds, patch changes and room effect from the other players in the author's replays
  (no names, none of the author's own battles), so the SERVER page works before your first read. Reading 100 or more of your own
  replays replaces it with yours.
- Matchmaking fairness statistics compare the players in your replays by their current account win rate, looked up through the API
  (`tools/build_player_wr.py`), with your own battle taken out.

## Privacy
Everything is read and kept on your PC. Network use: the official Wargaming API with your own application_id, and the ratings file if you set one.

## License
MIT. Not affiliated with Wargaming.

### Third-party
- `tools/wtk/replayshark.exe`, `tools/wtk/minimap_renderer_cpu.exe`: from [wows-toolkit](https://github.com/landaire/wows-toolkit)
  v1.1.3 by Lander Brandt and contributors, MIT License, see `third_party/wows-toolkit/LICENSE` and
  `third_party/wows-toolkit/THIRD_PARTY_NOTICES.txt`.
