"""Build a shareable copy of APE RADAR without personal data -> <out>/ApeRadar (default: ../dist/ApeRadar).
Usage: python3 make_release.py <ApeRadar_dir> [out_dir] [--with-ratings] [--with-changes] [--with-demo]
Left out: my replays and everything derived from them (replay_import, rdetail, rbr, caches, builds, matchup, mm_stats, history, player win rates),
my application_id and account, wows-numbers data (wn.js, ship_avg.js), the census raw data, extracted game pictures (data/wows), NGA lines,
backups and work files. --with-ratings adds data/server_ships.json (aggregated ship ratings only) and data/badge_lines.json (census badge lines per ship); --with-changes adds data/ship_changes.json."""
import os, re, sys, shutil, json
A = os.path.abspath(sys.argv[1]); args = [a for a in sys.argv[2:] if not a.startswith('--')]; flags = set(a for a in sys.argv[2:] if a.startswith('--'))
OUT = os.path.join(os.path.abspath(args[0]) if args else os.path.join(A, 'dist'), 'ApeRadar')
if os.path.exists(OUT):                     # never delete: write a new numbered folder instead
    i = 2
    while os.path.exists('%s_%d' % (OUT, i)): i += 1
    OUT = '%s_%d' % (OUT, i)
os.makedirs(os.path.join(OUT, 'data')); os.makedirs(os.path.join(OUT, 'tools', 'work'))
try: _C = json.load(open(os.path.join(A, 'config.json'), encoding='utf-8'))
except Exception: _C = {}
APP = _C.get('app_id') or 'no-app-id-set'                 # my own id and account, read from my config, removed from every copied file
SECRETS = [x for x in (APP, str(_C.get('account_id') or ''), _C.get('player') or '') if len(x) >= 6]
def put(rel, text=None):
    src = os.path.join(A, rel); dst = os.path.join(OUT, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
    if text is None:
        if rel.endswith(('.py', '.html', '.js', '.json', '.md', '.txt')):
            t = open(src, encoding='utf-8').read().replace(APP, '')
            open(dst, 'w', encoding='utf-8', newline='\n').write(t)
        else: shutil.copy(src, dst)
    else: open(dst, 'w', encoding='utf-8', newline='\n').write(text)
# page: blank account in the defaults
h = open(os.path.join(A, 'ApeRadar-Web.html'), encoding='utf-8').read()
h = re.sub(r'profileId:\d+, profileName:"[^"]*"', 'profileId:null, profileName:""', h, count=1)
for k in SECRETS[1:]: h = h.replace(k, '')
h = re.sub(r'const SHIP_DUAL = \{[^}]*\};', 'const SHIP_DUAL = {"3374266064": "3363780304"};', h, count=1)
put('ApeRadar-Web.html', h.replace(APP, ''))
for f in ('lang.js', 'wg_names.js'): put('data/' + f)
if '--with-ratings' in flags:
    put('data/server_ships.json')
    if os.path.exists(os.path.join(A, 'data', 'badge_lines.json')): put('data/badge_lines.json')   # census badge lines (per-ship aggregates), so build_builds.py keeps them after the user's own read
if '--with-changes' in flags: put('data/ship_changes.json')
# ship class and efficiency badge icons: links to Wargaming's own glossary pictures (wgcdn), nothing else from data/wn.js
try:
    _t = open(os.path.join(A, 'data', 'wn.js'), encoding='utf-8').read(); _W = json.loads(_t[_t.index('{'):].rstrip().rstrip(';'))
    _I = {k: _W[k] for k in ('badgeIcons', 'classIcons') if _W.get(k)}
    if _I: put('data/wn.js', 'window.APE_WN=' + json.dumps(_I, separators=(',', ':')) + ';\n')
except Exception as e: print('icons not copied:', e)
for f in ('extract_assets.py', 'rpx.py', 'build_replay_import.py', 'build_player_wr.py', 'fill_noresult.py', 'build_brdetail.py', 'build_replay_stats.py', 'build_matchup.py',
          'build_mm_stats.py', 'build_mm_fair.py', 'build_prebattle.py', 'build_ranked.py', 'build_player_ids.py', 'build_builds.py', 'launcher/aperadar.py', 'mod/ApeRadarLog/Main.py', 'release/make_release.py',
          'cn_vortex.py', 'cn_proxy.py', 'analyze_daily.py',
          'work/ship_names_en.json', 'work/clones.json', 'work/hybrid_ships.json', 'work/ship_premium.json'):
    put('tools/' + f)
# wows-toolkit (MIT, Lander Brandt): replayshark + minimap renderer for Windows, with its LICENSE and third-party notices.
# constants_*.json (generated from game scripts) are NOT copied: replayshark reads the installed game build instead.
TP = os.path.join(A, 'tools', 'third_party', 'wows-toolkit-v1.1.3')
if os.path.isdir(TP):
    for f in ('replayshark.exe', 'minimap_renderer_cpu.exe'):
        os.makedirs(os.path.join(OUT, 'tools', 'wtk'), exist_ok=True); shutil.copy(os.path.join(TP, f), os.path.join(OUT, 'tools', 'wtk', f))
    for f in ('LICENSE', 'THIRD_PARTY_NOTICES.txt'):
        os.makedirs(os.path.join(OUT, 'third_party', 'wows-toolkit'), exist_ok=True)
        shutil.copy(os.path.join(TP, f), os.path.join(OUT, 'third_party', 'wows-toolkit', f))
put('config.example.json', json.dumps({'app_id': '', 'realm': 'asia', 'player': '', 'account_id': None, 'game_dir': '', 'replay_dirs': [], 'ratings_url': '', 'port': 8765, 'auto_update_on_start': False}, indent=1))
put('SETUP.md')
put('requirements.txt', 'pycryptodome\n')
put('.gitignore', 'config.json\ndata/*\n!data/lang.js\n!data/wg_names.js\n!data/server_ships.json\n!data/badge_lines.json\n!data/wn.js\n!data/ship_changes.json\ntools/wtk/*.exe\ntools/wtk/constants_*\n__pycache__/\ndist/\nbuild/\n*.spec\n')
put('LICENSE', 'MIT License\n\nCopyright (c) 2026 APE RADAR contributors\n\nPermission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:\n\nThe above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.\n\nTHE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.\n\nWorld of Warships and related names are trademarks of Wargaming. This project is not affiliated with or endorsed by Wargaming.\n')
put('.github/workflows/build.yml', '''name: build
on: {push: {tags: ['v*']}, workflow_dispatch: {}}
permissions: {contents: write}
jobs:
  exe:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: '3.12'}
      - run: pip install pyinstaller pycryptodome numpy
      - name: wows-toolkit tools (MIT)
        shell: pwsh
        run: |
          Invoke-WebRequest https://github.com/landaire/wows-toolkit/releases/download/v1.1.3/wows_toolkit_tools_v1.1.3_win64.zip -OutFile wtk.zip
          Expand-Archive wtk.zip wtk
          New-Item -ItemType Directory -Force tools/wtk, third_party/wows-toolkit | Out-Null
          Copy-Item wtk/replayshark.exe, wtk/minimap_renderer_cpu.exe tools/wtk/
          Copy-Item wtk/LICENSE, wtk/THIRD_PARTY_NOTICES.txt third_party/wows-toolkit/
      # the pipeline scripts run inside the exe (--run), so every module they import has to be bundled
      - run: pyinstaller --onefile --name ApeRadar --hidden-import Crypto.Cipher.Blowfish --collect-submodules Crypto --hidden-import numpy --hidden-import calendar --hidden-import concurrent.futures --hidden-import datetime --hidden-import math --hidden-import multiprocessing.pool --hidden-import pickle --hidden-import random --hidden-import statistics --hidden-import zlib --hidden-import io --hidden-import csv tools/launcher/aperadar.py
      - run: |
          mkdir pkg\\ApeRadar
          copy dist\\ApeRadar.exe pkg\\ApeRadar\\
          xcopy /E /I data pkg\\ApeRadar\\data
          xcopy /E /I tools pkg\\ApeRadar\\tools
          copy ApeRadar-Web.html pkg\\ApeRadar\\
          copy README.md pkg\\ApeRadar\\
          copy LICENSE pkg\\ApeRadar\\
          xcopy /E /I third_party pkg\\ApeRadar\\third_party
          copy config.example.json pkg\\ApeRadar\\
        shell: cmd
      - run: Compress-Archive -Path pkg/ApeRadar -DestinationPath ApeRadar-windows.zip
        shell: pwsh
      - uses: actions/upload-artifact@v4
        with: {name: ApeRadar-windows, path: pkg}
      - if: startsWith(github.ref, 'refs/tags/')
        uses: softprops/action-gh-release@v2
        with: {files: ApeRadar-windows.zip}
''')
put('README.md', '''# APE RADAR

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
''')
# --with-demo: a starter data/builds.js so the SERVER page works before the first replay read. Only the parts about other players:
# census ratings (srv), badge lines and builds / results of other players in my replays (ships without my own 'me' / 'mx'), replay stats (rps),
# slot order, the per-quarter trend and my matchmaking statistics (mm: aggregates only, no names; the report's numbers). Left out: my map results (maps), wows-numbers (strend, btl), wiki change logs (chg),
# shipbuilds.com (meta). build_builds.py overwrites it on the user's first read with 100+ battles.
if '--with-demo' in flags and os.path.exists(os.path.join(A, 'data', 'builds.js')):
    _t = open(os.path.join(A, 'data', 'builds.js'), encoding='utf-8').read(); _B = json.loads(_t[_t.index('=') + 1:].rstrip().rstrip(';'))
    _S = {sid: {k: v for k, v in o.items() if k not in ('me', 'mx')} for sid, o in (_B.get('ships') or {}).items()}
    _D = {k: _B[k] for k in ('at', 'battles', 'from', 'to', 'linesAt', 'linesN', 'slot', 'srv', 'rps', 'trend', 'mm') if k in _B}
    _D.update({'demo': True, 'btl': {}, 'ships': {sid: o for sid, o in _S.items() if o}})
    put('data/builds.js', 'window.APE_BUILDS=' + json.dumps(_D, separators=(',', ':')) + ';\n')
# leak check
bad = []
for dp, dn, fn in os.walk(OUT):
    for f in fn:
        p = os.path.join(dp, f)
        try: t = open(p, encoding='utf-8', errors='ignore').read()
        except Exception: continue
        for k in SECRETS:
            if k in t: bad.append((os.path.relpath(p, OUT), k[:4] + '…'))
print('release', OUT, 'files', sum(len(f) for _, _, f in os.walk(OUT)), 'leaks', bad)
