"""APE RADAR launcher: serves the page on http://127.0.0.1:<port>/ and runs the local data pipeline on the user's own replays.
Run:  python aperadar.py          (or the packaged ApeRadar.exe)
Endpoints (localhost only): GET/POST /api/config, GET /api/detect, GET /api/lookup?name=, POST /api/update, GET /api/status, POST /api/install-mod
Nothing is sent anywhere except the official Wargaming API (with the user's own application_id) and, if set, the ratings file URL."""
import json, os, sys, threading, time, subprocess, glob, re, shutil, urllib.request, urllib.parse, webbrowser, runpy, string
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

import multiprocessing
multiprocessing.freeze_support()   # frozen exe: pool workers of the pipeline scripts start through this exe
# frozen exe: "ApeRadar.exe --run script.py args..." runs one pipeline script with the bundled interpreter
if len(sys.argv) > 2 and sys.argv[1] == '--run':
    script = sys.argv[2]; sys.argv = [script] + sys.argv[3:]; sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    runpy.run_path(script, run_name='__main__'); sys.exit(0)

ROOT = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
CFG_P = os.path.join(ROOT, 'config.json'); T = os.path.join(ROOT, 'tools')
DEF = {'app_id': '', 'realm': 'asia', 'player': '', 'account_id': None, 'game_dir': '', 'replay_dirs': [], 'ratings_url': '', 'port': 8765, 'auto_update_on_start': False}
HOST = {'asia': 'asia', 'eu': 'eu', 'na': 'com'}
def load_cfg():
    c = dict(DEF)
    try: c.update(json.load(open(CFG_P, encoding='utf-8')))
    except Exception: pass
    return c
def save_cfg(c): json.dump(c, open(CFG_P, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
CFG = load_cfg()
STATE = {'running': False, 'step': '', 'log': [], 'done_at': None, 'error': None}
def log(m):
    STATE['log'] = (STATE['log'] + [time.strftime('%H:%M:%S ') + m])[-80:]

def wg(path, **q):
    q['application_id'] = CFG['app_id']
    u = 'https://api.worldofwarships.%s/wows/%s/?%s' % (HOST.get(CFG['realm'], 'asia'), path, urllib.parse.urlencode(q))
    return json.load(urllib.request.urlopen(u, timeout=30))

def detect():
    """likely game folders: the ones holding WorldOfWarships.exe or a bin folder with numbered builds"""
    names = ['World_of_Warships', 'World_of_Warships_ASIA', 'World_of_Warships_EU', 'World_of_Warships_NA', 'Games/World_of_Warships', 'Games/World_of_Warships_ASIA',
             'Program Files (x86)/Steam/steamapps/common/World of Warships', 'Program Files/Steam/steamapps/common/World of Warships', 'SteamLibrary/steamapps/common/World of Warships',
             'Wargaming.net/World_of_Warships', 'Games/Wargaming.net/World_of_Warships', 'Program Files/Wargaming.net/World_of_Warships']
    roots = ['%s:/' % d for d in string.ascii_uppercase if os.path.exists('%s:/' % d)] if os.name == 'nt' else [os.path.expanduser('~/')]
    out = []
    for r in roots:
        for n in names:
            p = os.path.join(r, n)
            if os.path.isdir(os.path.join(p, 'bin')) and p not in out: out.append(os.path.normpath(p))
    return [{'game_dir': p, 'replays': os.path.join(p, 'replays') if os.path.isdir(os.path.join(p, 'replays')) else None,
             'build': max((b for b in os.listdir(os.path.join(p, 'bin')) if b.isdigit()), key=int, default=None)} for p in out]

def install_mod():
    g = CFG.get('game_dir'); src = os.path.join(T, 'mod', 'ApeRadarLog', 'Main.py')
    if not g or not os.path.isdir(os.path.join(g, 'bin')): return {'ok': False, 'msg': 'game folder not set'}
    b = max((x for x in os.listdir(os.path.join(g, 'bin')) if x.isdigit()), key=int)
    rm = os.path.join(g, 'bin', b, 'res_mods')
    if not os.path.exists(os.path.join(rm, 'PnFModsLoader.py')): return {'ok': False, 'msg': 'mod loader missing: install any PnFMods mod (e.g. with the official Mod Station) first', 'build': b}
    d = os.path.join(rm, 'PnFMods', 'ApeRadarLog'); os.makedirs(d, exist_ok=True); shutil.copy(src, os.path.join(d, 'Main.py'))
    return {'ok': True, 'build': b, 'msg': 'installed; restart the game'}

def run(script, *args, env=None):
    cmd = ([sys.executable, '--run'] if getattr(sys, 'frozen', False) else [sys.executable]) + [os.path.join(T, script)] + list(args)
    p = subprocess.run(cmd, cwd=T, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env,
                       creationflags=0x08000000 if os.name == 'nt' else 0)
    last = [l for l in (p.stdout or '').splitlines() if l.strip()][-1:] or [(p.stderr or '').strip().splitlines()[-1] if (p.stderr or '').strip() else '']
    log('%s: %s' % (script, last[0][:200])); return p.returncode, (p.stdout or '')

def pipeline():
    STATE.update(running=True, error=None, log=[]); env = dict(os.environ, APE_APP_ID=CFG['app_id'], APE_REALM=CFG['realm'], APE_BUDGET='0', PYTHONIOENCODING='utf-8', PYTHONUTF8='1')   # UTF-8 files on Chinese/Japanese Windows too
    if CFG.get('account_id'): env['APE_ACCOUNT_ID'] = str(CFG['account_id'])
    try:
        reps = [d for d in (CFG.get('replay_dirs') or []) if os.path.isdir(d)] or ([os.path.join(CFG['game_dir'], 'replays')] if CFG.get('game_dir') else [])
        if not reps: raise RuntimeError('no replay folder set')
        g = CFG.get('game_dir')   # game pictures from the user's own install, once per game build (nothing from the game is shipped)
        if g and os.path.isdir(os.path.join(g, 'bin')):
            b = max((x for x in os.listdir(os.path.join(g, 'bin')) if x.isdigit()), key=int, default=None)
            try: have = json.load(open(os.path.join(ROOT, 'data', 'wows', 'build.json'))).get('build')
            except Exception: have = None
            if b and b != have:
                STATE['step'] = 'game pictures'; run('extract_assets.py', ROOT, g, env=env)
        steps = [('replays', 'build_replay_import.py', [reps[0], ROOT] + reps[1:]), ('players', 'build_player_wr.py', [ROOT]), ('team win rates', 'build_replay_import.py', [reps[0], ROOT] + reps[1:])]
        rs = os.path.join(T, 'wtk', 'replayshark.exe' if os.name == 'nt' else 'replayshark')
        if os.path.exists(rs) and CFG.get('game_dir'):
            steps += [('left battles', 'fill_noresult.py', [ROOT, CFG['game_dir']] + reps), ('battle details', 'build_brdetail.py', [ROOT, CFG['game_dir']] + reps)]
        steps += [('patch overlay', 'build_replay_stats.py', [ROOT]), ('class match-ups', 'build_matchup.py', [ROOT]), ('division ids', 'build_prebattle.py', [ROOT] + reps), ('ranked rosters', 'build_ranked.py', [ROOT] + reps), ('player ids', 'build_player_ids.py', [ROOT]), ('matchmaking fairness', 'build_mm_fair.py', [ROOT]), ('matchmaking', 'build_mm_stats.py', [ROOT])]
        newrep = None
        for name, sc, a in steps:
            if name == 'team win rates' and newrep == 0: continue   # nothing new: the first import already wrote the team win rates
            STATE['step'] = name; prev = None
            for _ in range(20):            # resumable scripts print "left N"; stop when a run makes no progress
                rc, out = run(sc, *a, env=env)
                m = re.findall(r'left (\d+)', out)
                if name == 'replays': nm = re.findall(r'new (\d+)', out); newrep = int(nm[-1]) if nm else None
                if rc or not m or m[-1] == '0' or out == prev: break
                prev = out
        if CFG.get('ratings_url'):
            STATE['step'] = 'ratings'; p = os.path.join(ROOT, 'data', 'server_ships.json')
            if not os.path.exists(p) or time.time() - os.path.getmtime(p) > 3 * 86400:
                try: urllib.request.urlretrieve(CFG['ratings_url'], p + '.tmp'); json.load(open(p + '.tmp')); os.replace(p + '.tmp', p); log('ratings downloaded')
                except Exception as e: log('ratings download failed: %r' % e)
        STATE['step'] = 'page data'; run('build_builds.py', ROOT, env=env)
        STATE['done_at'] = time.time()
    except Exception as e:
        STATE['error'] = repr(e); log('error: %r' % e)
    finally:
        STATE.update(running=False, step='')

class H(SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory=ROOT, **k)
    def log_message(s, *a): pass
    def _j(s, o, code=200):
        b = json.dumps(o, ensure_ascii=False).encode(); s.send_response(code); s.send_header('Content-Type', 'application/json; charset=utf-8'); s.send_header('Content-Length', str(len(b))); s.end_headers(); s.wfile.write(b)
    def _body(s):
        n = int(s.headers.get('Content-Length') or 0); return json.loads(s.rfile.read(n) or b'{}')
    def _local(s): return s.client_address[0] in ('127.0.0.1', '::1')
    def do_GET(s):
        if not s._local(): return s.send_error(403)
        u = urllib.parse.urlparse(s.path); q = urllib.parse.parse_qs(u.query)
        if u.path == '/api/config': return s._j(dict(CFG, launcher=1, root=ROOT))
        if u.path == '/api/detect': return s._j(detect())
        if u.path == '/api/status': return s._j(STATE)
        if u.path == '/api/lookup':
            try:
                d = wg('account/list', search=(q.get('name') or [''])[0], type='exact').get('data') or []
                return s._j({'ok': bool(d), 'account': d[0] if d else None})
            except Exception as e: return s._j({'ok': False, 'error': repr(e)})
        if u.path == '/': s.path = '/ApeRadar-Web.html'
        return super().do_GET()
    def do_POST(s):
        if not s._local() or s.headers.get('X-Ape') != '1': return s.send_error(403)   # page-only: a plain cross-site form cannot set this header
        if s.path == '/api/config':
            b = s._body(); CFG.update({k: v for k, v in b.items() if k in DEF}); save_cfg(CFG); return s._j({'ok': True})
        if s.path == '/api/update':
            if not STATE['running']: threading.Thread(target=pipeline, daemon=True).start()
            return s._j({'ok': True})
        if s.path == '/api/install-mod': return s._j(install_mod())
        s.send_error(404)

def update_once(status_path):
    """'--update <status.json>': one full update without the web server, for the page opened as a file.
    The minimap watcher starts it when the page asks (game folder/aperadar_update_request.json); progress goes to status_path."""
    def put(final=False):
        try:
            d = {'running': not final, 'step': STATE.get('step') or '', 'log': STATE.get('log', [])[-40:], 'error': STATE.get('error'), 'done_at': STATE.get('done_at'), 'at': time.time()}
            with open(status_path + '.tmp', 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False)
            os.replace(status_path + '.tmp', status_path)
        except Exception: pass
    STATE['running'] = True; put()
    t = threading.Thread(target=pipeline, daemon=True); t.start()
    while t.is_alive(): put(); t.join(2)
    put(final=True)

if __name__ == '__main__' and '--update' in sys.argv:
    i = sys.argv.index('--update')
    update_once(sys.argv[i + 1] if len(sys.argv) > i + 1 else os.path.join(ROOT, 'data', 'update_status.json')); sys.exit(0)

if __name__ == '__main__':
    port = int(CFG.get('port') or 8765)
    srv = ThreadingHTTPServer(('127.0.0.1', port), H)
    url = 'http://127.0.0.1:%d/ApeRadar-Web.html' % port
    print('APE RADAR running at', url, '(close this window to stop)')
    if CFG.get('auto_update_on_start') and CFG.get('app_id'): threading.Thread(target=pipeline, daemon=True).start()
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    srv.serve_forever()
