"""Fill battles that APE RADAR's own replay parser saw "without results" (left the battle early etc.)
from the battle-results section decoded by wows-toolkit's replayshark (`analyze`).
Run AFTER build_replay_import.py (which rewrites replay_import.js / rdetail) and BEFORE build_brdetail.py
(which then also picks these battles up, because they now have a result).
Decoded battles are cached in data/noresult_fill.json, so re-applying them after every import is cheap.
Usage: python3 fill_noresult.py <ApeRadar_dir> <game_dir> <replay_dir> [...]
Env: APE_BUDGET (s, default 150), APE_DAYS (only replays newer than this many days, default 30)"""
import glob, json, os, re, shutil, struct, subprocess, sys, time
from multiprocessing.pool import ThreadPool
t0 = time.time()
adir, game, rdirs = sys.argv[1], sys.argv[2], sys.argv[3:]
budget = float(os.environ.get('APE_BUDGET', '150') or 150) or 3600   # 0 = no limit
days = float(os.environ.get('APE_DAYS', '30') or 30)
if os.name == 'nt':                                   # Windows: run tools/wtk/replayshark.exe in place
    binp = os.path.join(adir, 'tools', 'wtk', 'replayshark.exe')
else:                                                # Linux: copy to a folder that allows exec
    wtk = os.path.join(os.path.expanduser('~'), 'wtk'); os.makedirs(wtk, exist_ok=True)
    binp = os.path.join(wtk, 'replayshark'); src = os.path.join(adir, 'tools', 'wtk', 'replayshark')
    if not os.path.exists(binp) or os.path.getsize(binp) != os.path.getsize(src):
        shutil.copy(src, binp); os.chmod(binp, 0o755)
def const_args(b):
    # constants_<build>.json if present; otherwise replayshark reads the build's data from the game folder (only builds still installed)
    c = os.path.join(adir, 'tools', 'wtk', 'constants_%s.json' % b)
    if os.path.exists(c): return ['-c', c]
    if b and os.path.isdir(os.path.join(game, 'bin', str(b))): return []
    return None
cachep = os.path.join(adir, 'data', 'noresult_fill.json')
cache = json.load(open(cachep, encoding='utf-8')) if os.path.exists(cachep) else {}

ip = os.path.join(adir, 'data', 'replay_import.js')
s = open(ip, encoding='utf-8').read()
R = json.loads(s[s.index('['):s.rindex(']') + 1])
def key(dt):
    m = re.match(r'(\d+)\.(\d+)\.(\d+) (\d+):(\d+):(\d+)', dt or '')
    return '%s%s%s_%s%s%s' % (m.group(3), m.group(2), m.group(1), m.group(4), m.group(5), m.group(6)) if m else None
files = {}
for d in rdirs:
    for f in glob.glob(os.path.join(d, '**', '*.wowsreplay'), recursive=True):
        b = os.path.basename(f)
        if re.match(r'\d{8}_\d{6}_', b): files.setdefault(b[:15], f)
def ver(f):
    try:
        with open(f, 'rb') as fh:
            d = fh.read(12); n = struct.unpack('<I', d[8:12])[0]; h = json.loads(fh.read(n))
        return (re.findall(r'\d+', h.get('clientVersionFromExe') or '') or [''])[-1]
    except Exception: return ''
cut = time.strftime('%Y%m%d_%H%M%S', time.localtime(time.time() - days * 86400))
miss = {key(r['dateTime']): r for r in R if not r.get('result') and r.get('rost')}
todo = []
for k in sorted(miss, reverse=True):
    if k in cache or k not in files or k < cut: continue
    c = const_args(ver(files[k]))
    if c is not None: todo.append((k, files[k], c))

def decode(item):
    k, f, c = item
    if time.time() - t0 > budget: return k, None
    try:
        p = subprocess.run([binp, '-g', game] + c + ['analyze', f], capture_output=True, timeout=150)
        d = json.loads(p.stdout)
    except Exception:
        return k, {'none': 1}
    g = d.get('game') or {}
    P = [x for x in d.get('players') or [] if x.get('results')]
    if not g.get('has_battle_results') or not P:
        return k, {'none': 1}
    out = {'res': {'win': 'W', 'loss': 'L', 'draw': 'D'}.get(g.get('outcome')),
           'bdur': (g.get('played') or {}).get('secs'), 'bstart': g.get('battle_start'), 'pl': {}}
    for x in P:
        q = x['results']
        out['pl'][x['name']] = {'d': q.get('damage'), 'x': q.get('base_xp'), 'rx': q.get('raw_xp'), 'k': q.get('kills'),
            'lt': (x.get('time_lived') or {}).get('secs'), 'sv': 1 if x.get('survived') else 0,
            'pot': q.get('potential_damage'), 'dist': q.get('distance'), 's': (x.get('ship') or {}).get('param_id')}
        if out['pl'][x['name']]['lt'] is None and x.get('survived') and out['bdur']: out['pl'][x['name']]['lt'] = out['bdur']
    return k, out

n_new = 0
with ThreadPool(max(1, min(4, os.cpu_count() or 2))) as pool:
    for k, v in pool.imap_unordered(decode, todo):
        if v is None: continue
        cache[k] = v; n_new += 1
tmp = cachep + '.tmp'
json.dump(cache, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(tmp, cachep)

# apply every cached fill to replay_import.js and data/rdetail (both are rewritten by each import run)
import calendar
filled, det = 0, {}
for r in R:
    k = key(r['dateTime']); v = cache.get(k)
    if r.get('result') or not v or v.get('none') or not v.get('res'): continue
    me = r.get('player'); pl = v['pl']; mine = pl.get(me) or {}
    for side in ('a', 'e'):
        for row in (r.get('rost') or {}).get(side) or []:
            q = pl.get(row[1])
            while len(row) < 5: row.append(None)
            if q: row[3], row[4] = q['d'], q['x']
    m = [int(x) for x in re.findall(r'\d+', r['dateTime'])]
    jst = calendar.timegm((m[2], m[1], m[0], m[3], m[4], m[5], 0, 0, 0)) - 9 * 3600   # replay names/dateTime are JST
    r.update({'result': v['res'], 'dmg': mine.get('d'), 'frags': mine.get('k'), 'exp': mine.get('x'), 'life': mine.get('lt'),
              'start': jst - 24, 'filled': 'replayshark'})   # -24 s: median offset of 'start' seen in normal imports
    if v.get('bdur'): r['bdur'] = v['bdur']
    r.pop('dmgPartial', None)
    det.setdefault(r['dateTime'][6:10] + r['dateTime'][3:5], {})[r['dateTime']] = {
        n: {'d': q['d'], 'x': q['x'], 'rx': q['rx'], 'k': q['k'], 'lt': q['lt'], 'hp': None if q['sv'] else 0,
            'pot': q['pot'], 'dist': q['dist'], 's': q['s']} for n, q in pl.items()}
    filled += 1
open(ip, 'w', encoding='utf-8').write('window.APE_REPLAY_IMPORT=' + json.dumps(R, ensure_ascii=False, separators=(',', ':')) + ';\n')
for ym, obj in det.items():
    p = os.path.join(adir, 'data', 'rdetail', ym + '.js')
    keep = [l for l in open(p, encoding='utf-8')] if os.path.exists(p) else ['window.APE_RDETAIL=window.APE_RDETAIL||{};\n']
    keep = [l for l in keep if not l.startswith('Object.assign(window.APE_RDETAIL,')]   # drop an earlier fill line
    with open(p, 'w', encoding='utf-8') as fh:      # added after the month's own block; Object.assign merges
        fh.writelines(keep)
        fh.write('Object.assign(window.APE_RDETAIL,' + json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + ');\n')
left = len(todo) - n_new
print('noresult fill new', n_new, 'left', left, 'filled', filled, 'with result', sum(1 for r in R if r.get('result')))
