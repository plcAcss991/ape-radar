"""Scan WoWS replays -> data/replay_import.js (own result per Random Battle).
Usage: python3 build_replay_import.py <replays_dir> <ApeRadar_dir>
Incremental: parsed replays are cached in <ApeRadar>/data/replay_cache.jsonl."""
import json, os, sys, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpx import analyze
import time, struct
from multiprocessing import Pool
def header(p):
    with open(p, 'rb') as fh:
        d = fh.read(12); n = struct.unpack('<I', d[8:12])[0]; return json.loads(fh.read(n))
def work(item):
    f, p, again = item
    try:
        if not again:
            hd = header(p)
            if hd and hd.get('matchGroup') != 'pvp':   # only Random Battles need the (slow) full decode
                return f, again, {'file': f, 'dateTime': hd.get('dateTime'), 'type': hd.get('matchGroup'), 'ver': hd.get('clientVersionFromExe')}
        r = analyze(p)
        if again: r['divRetry'] = 1
        return f, again, r
    except Exception as e:
        return f, again, None

def _main():

    rdir, adir = sys.argv[1], sys.argv[2]
    rdirs = [rdir] + sys.argv[3:]          # extra replay folders (e.g. an archive of older replays)
    cache_p = os.path.join(adir, 'data', 'replay_cache.jsonl')
    cache = {}
    if os.path.exists(cache_p):
        for l in open(cache_p, encoding='utf-8'):
            try: r = json.loads(l); cache[r['file']] = r
            except Exception: pass
    stripped = 0
    for r in cache.values():
        if (r.get('br') or {}).pop('pp', None) is not None: stripped += 1   # older builds kept every player's raw row
    new = 0
    paths = {}
    for d in rdirs:
        for p in glob.glob(os.path.join(d, '**', '*.wowsreplay'), recursive=True): paths.setdefault(os.path.basename(p), p)
    budget = float(os.environ.get('APE_BUDGET', '0') or 0)   # seconds; 0 = no limit (stop early, run again to continue)
    t0 = time.time(); left = 0; retried = 0
    todo = []
    for f, r in sorted(cache.items(), reverse=True):        # older cache entries lacking per-player data / division
        if r.get('type') == 'pvp' and f in paths and ((r.get('br') and r.get('plv') != 2) or (not r.get('div') and not r.get('divRetry'))):
            todo.append((f, paths[f], True))
    for f, p in sorted(paths.items(), reverse=True):         # new replays, newest first
        if f in cache: continue
        try:
            if time.time() - os.path.getmtime(p) < 120: left += 1; continue   # still being written / copied
        except OSError: continue
        todo.append((f, p, False))
    if __name__ == '__main__' or True:
        with open(cache_p, 'a', encoding='utf-8') as out, Pool(max(1, (os.cpu_count() or 2))) as pool:
            it = pool.imap_unordered(work, todo, chunksize=4); done = 0
            for f, again, r in it:
                done += 1
                if r is None: continue
                cache[f] = r
                out.write(json.dumps(r, ensure_ascii=False) + '\n')      # appended; later lines win when loading
                if again: retried += 1
                else: new += 1
                if budget and time.time() - t0 > budget: break
            pool.terminate()
            left += len(todo) - done
    import struct
    def roster(p):
        try:
            with open(p, 'rb') as fh:
                d = fh.read(12); n = struct.unpack('<I', d[8:12])[0]; h = json.loads(fh.read(n))
            a, e = [], []
            for v in h.get('vehicles', []):
                (e if v.get('relation') == 2 else a).append([v.get('shipId'), v.get('name'), 1 if v.get('relation') == 0 else 0])
            return {'a': a, 'e': e, 'player': h.get('playerName'), 'map': (h.get('mapName') or '').replace('spaces/', '')}
        except Exception: return None
    PWR = {}
    _pw = os.path.join(adir, 'data', 'player_wr.json')
    if os.path.exists(_pw): PWR = json.load(open(_pw, encoding='utf-8'))
    rows = []
    detail = {}
    for r in cache.values():
        if r.get('type') != 'pvp': continue
        # no division id found anywhere on the roster (bot-filled low tiers etc.) -> played alone
        o = {'dateTime': r['dateTime'], 'div': r.get('div') or 'SOLO'}
        pl = {v.get('n'): v for v in (r.get('pl') or {}).values()}
        if r['file'] in paths:
            ro = roster(paths[r['file']])
            if ro:
                o['player'] = ro.pop('player'); o['map'] = ro.pop('map')
                for side in ('a', 'e'):
                    for v in ro[side]:
                        q = pl.get(v[1])
                        if q: v += [q.get('d'), q.get('x')]          # [shipId, name, me, dmg, baseXP]
                # current win rates of the players (looked up later by build_player_wr.py) -> rost[i][5], team averages
                if PWR:
                    for side in ('a', 'e'):
                        for v in ro[side]:
                            w = PWR.get(v[1])
                            while len(v) < 5: v.append(None)
                            v.append(round(w[0] / w[1], 4) if w and w[1] >= 10 else None)
                    def avg_wr(L):
                        x = [v[5] for v in L if not v[2] and len(v) > 5 and v[5] is not None]
                        return round(sum(x) / len(x), 4) if x else None
                    o['aw'], o['ew'] = avg_wr(ro['a']), avg_wr(ro['e'])
                o['rost'] = ro
        if pl:
            detail.setdefault(r['dateTime'][6:10] + r['dateTime'][3:5], {})[r['dateTime']] = {
                n: {k: q.get(k) for k in ('d', 'x', 'rx', 'k', 'lt', 'hp', 'mhp', 'pot', 'cap', 'dist', 'sp', 'up', 'sk', 'fl', 's')} for n, q in pl.items()}
        b = r.get('br')
        mine = pl.get(o.get('player') or '') or {}
        if b and b.get('melen', 0) > 120 and mine:          # result layout verified only where our own row is found (client 13.4+)
            cl, me = b['cl'], b['me']
            o.update({'start': cl[2], 'bdur': cl[8], 'dmg': mine.get('d') if mine.get('d') is not None else r.get('dmg'),
                      'frags': me[32], 'life': me[22], 'exp': b.get('exp'),
                      'result': 'W' if cl[3] == me[6] else ('L' if cl[3] in (0, 1) else 'D')})
        elif r.get('dmg') is not None:
            o['dmgPartial'] = r['dmg']   # left before the end: damage up to leaving only
        rows.append(o)
    rows.sort(key=lambda o: o['dateTime'][6:10] + o['dateTime'][3:5] + o['dateTime'][:2] + o['dateTime'][11:])
    open(os.path.join(adir, 'data', 'replay_import.js'), 'w', encoding='utf-8').write(
        'window.APE_REPLAY_IMPORT=' + json.dumps(rows, ensure_ascii=False, separators=(',', ':')) + ';\n')
    # per-battle player details, one file per month (loaded by the page on demand)
    ddir = os.path.join(adir, 'data', 'rdetail'); os.makedirs(ddir, exist_ok=True)
    for ym, obj in detail.items():
        open(os.path.join(ddir, ym + '.js'), 'w', encoding='utf-8').write(
            'window.APE_RDETAIL=window.APE_RDETAIL||{};Object.assign(window.APE_RDETAIL,' + json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + ');\n')
    # names for upgrade / skill ids (WG public API, cached)
    names_p = os.path.join(adir, 'data', 'wg_names.js')
    if not os.path.exists(names_p) or os.environ.get('APE_NAMES') or '"fl":' not in open(names_p, encoding='utf-8').read(400000):
        import urllib.request
        APP = os.environ.get('APE_APP_ID') or ''
        def wg(path, **q):
            qs = '&'.join('%s=%s' % kv for kv in dict(application_id=APP, language='en', **q).items())
            with urllib.request.urlopen('https://api.worldofwarships.' + {'asia':'asia','eu':'eu','na':'com','com':'com'}.get(os.environ.get('APE_REALM','asia'),'asia') + '/wows/%s/?%s' % (path, qs), timeout=30) as r: return json.load(r).get('data') or {}
        try:
            ups = {}
            for page in range(1, 6):
                d = wg('encyclopedia/consumables', type='Modernization', fields='name,image,description', page_no=page)
                if not d: break
                ups.update({k: [v.get('name'), v.get('image')] for k, v in d.items()})
            # skills: name, icon and their place in each class's skill table (tier = row, column)
            sk = {k: [v.get('name'), v.get('icon') or '', {c: [x.get('tier'), x.get('column')] for c, x in (v.get('customization') or {}).items()}]
                  for k, v in wg('encyclopedia/crewskills').items()}
            fl = {}
            for page in range(1, 4):
                d = wg('encyclopedia/consumables', type='Flags', fields='name,image', page_no=page)
                if not d: break
                fl.update({k: [v.get('name'), v.get('image')] for k, v in d.items()})
            open(names_p, 'w', encoding='utf-8').write('window.APE_WGNAMES=' + json.dumps({'up': ups, 'sk': sk, 'fl': fl}, ensure_ascii=False, separators=(',', ':')) + ';\n')
        except Exception as e: print('names fetch failed', e)
    nlines = sum(1 for _ in open(cache_p, encoding='utf-8'))
    if stripped or (nlines > len(cache) * 1.3 and not left):          # compact when nothing is pending
        tmp = cache_p + '.tmp'
        open(tmp, 'w', encoding='utf-8').write(''.join(json.dumps(v, ensure_ascii=False) + '\n' for v in cache.values()))
        os.replace(tmp, cache_p)
    print('replays', len(cache), 'new', new, 'left', left, 'random battles', len(rows), 'with result', sum('result' in o for o in rows))
    # skills / upgrades seen in these battles -> data/builds.js (SERVER page)
    if not left:
        import subprocess
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_builds.py'), adir], stdout=subprocess.DEVNULL)


if __name__ == "__main__":   # Windows starts pool workers by re-importing this file: keep the work out of import time
    _main()
