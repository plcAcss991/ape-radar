"""Per-player battle-result details (damage breakdown, per-target interactions, ribbons ...) for APE RADAR,
decoded with wows-toolkit's replayshark (`battle-results --format normalized`).
Output: data/rbr/YYYYMM.js  ->  window.APE_RBR["dd.mm.yyyy hh:mm:ss"] = {playerName: {...}}
Usage: python3 build_brdetail.py <ApeRadar_dir> <game_dir> <replay_dir> [...]
Env: APE_BUDGET (s, default 150), APE_DAYS (only replays newer than this many days, default 30)"""
import glob, json, os, re, shutil, subprocess, sys, time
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
outd = os.path.join(adir, 'data', 'rbr'); os.makedirs(outd, exist_ok=True)
donep = os.path.join(outd, 'done.txt')
done = set(open(donep).read().split()) if os.path.exists(donep) else set()
bad = {k[1:] for k in done if k.startswith('!')}   # replays replayshark could not decode (not retried)
done = {k for k in done if not k.startswith('!')}

s = open(os.path.join(adir, 'data', 'replay_import.js'), encoding='utf-8').read()
R = json.loads(s[s.index('['):s.rindex(']') + 1])
def key(dt):
    m = re.match(r'(\d+)\.(\d+)\.(\d+) (\d+):(\d+):(\d+)', dt or '')
    return '%s%s%s_%s%s%s' % (m.group(3), m.group(2), m.group(1), m.group(4), m.group(5), m.group(6)) if m else None
want = {key(r['dateTime']): r['dateTime'] for r in R if r.get('rost') and r.get('result')}
files = {}
for d in rdirs:
    for f in glob.glob(os.path.join(d, '**', '*.wowsreplay'), recursive=True):
        b = os.path.basename(f)
        if re.match(r'\d{8}_\d{6}_', b): files.setdefault(b[:15], f)
cut = time.strftime('%Y%m%d_%H%M%S', time.localtime(time.time() - days * 86400))
import struct
def ver(f):
    try:
        with open(f, 'rb') as fh:
            d = fh.read(12); n = struct.unpack('<I', d[8:12])[0]; h = json.loads(fh.read(n))
        return (re.findall(r'\d+', h.get('clientVersionFromExe') or '') or [''])[-1]
    except Exception: return ''
todo = sorted((k for k in want if k in files and k not in done and k not in bad and k >= cut), reverse=True)
# each replay is decoded with the constants of its own game build (tools/wtk/constants_<build>.json);
# builds without a constants file are skipped (one wrong replay makes a whole batch fail)
vs = {k: ver(files[k]) for k in todo}
skipped = [k for k in todo if const_args(vs[k]) is None]
todo = [k for k in todo if k not in skipped]

def nz(d):
    return {k: v for k, v in (d or {}).items() if v not in (None, 0, 0.0)}
def slim(doc):
    P = doc.get('players') or []
    names = {str(p.get('db_id')): p.get('name') for p in P}
    out = {}
    for p in P:
        sr = p.get('server_results')
        if not sr: continue
        inter = {}
        for tid, v in (sr.get('damage_interactions') or {}).items():
            n = names.get(str(tid)) or str(tid)
            inter[n] = [v.get('damage_dealt') or 0, v.get('damage_received') or 0, v.get('spotting_damage') or 0,
                        nz(v.get('damage_dealt_by_type')), nz(v.get('damage_received_by_type'))]
        o = {'xp': sr.get('xp'), 'clan': p.get('clan'), 'dmg': sr.get('damage'), 'dd': nz(sr.get('damage_details')), 'hd': nz(sr.get('hits_details')),
             'spot': sr.get('spotting_damage'), 'pot': sr.get('potential_damage'), 'potd': nz(sr.get('potential_damage_details')),
             'rcv': sr.get('received_damage'), 'rcvd': nz(sr.get('received_damage_details')),
             'fires': sr.get('fires_dealt'), 'floods': sr.get('floods_dealt'), 'cits': sr.get('citadels_dealt'), 'crits': sr.get('crits_dealt'),
             'kills': sr.get('kills'), 'inter': inter,
             'rib': [[r.get('display_name'), r.get('count'), 1 if r.get('is_subribbon') else 0, r.get('icon_key')] for r in (p.get('ribbons') or []) if r.get('count')],
             'ach': [[a.get('display_name'), a.get('count'), a.get('icon_key'), a.get('description')] for a in (p.get('achievements') or [])],
             'six': p.get('ship_index'), 'nat': p.get('ship_nation'),
             'cons': [[c.get('display_name'), c.get('charges_used')] for c in (p.get('consumables') or []) if c.get('charges_used')],
             'heal': p.get('heal_count')}
        out[p.get('name')] = {k: v for k, v in o.items() if v not in (None, {}, [])}
    return out

by_month = {}
tmp = '/tmp/ape_rbr'
ok = err = 0
batches = []
for b in sorted({vs[k] for k in todo}, reverse=True):
    ks = sorted((k for k in todo if vs[k] == b), reverse=True)
    batches += [(b, ks[i:i + 12]) for i in range(0, len(ks), 12)]
for b, batch in batches:
    if time.time() - t0 > budget - 25: break
    CONST = const_args(b)
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    try:
        subprocess.run([binp, '--game', game] + CONST + ['battle-results', '--allow-approximate-constants', '--out-dir', tmp] + [files[k] for k in batch],
                       capture_output=True, timeout=max(30, budget - (time.time() - t0)))
    except subprocess.TimeoutExpired:
        break
    got = {os.path.basename(x)[:15]: x for x in glob.glob(os.path.join(tmp, '*.json'))}
    for k in batch:
        if k not in got: err += 1; bad.add(k); continue
        try:
            doc = json.load(open(got[k], encoding='utf-8'))
            by_month.setdefault(k[:6], {})[want[k]] = slim(doc); ok += 1
        except Exception: err += 1
        done.add(k)

for ym, add in by_month.items():
    p = os.path.join(outd, ym + '.js'); cur = {}
    if os.path.exists(p):
        t = open(p, encoding='utf-8').read(); cur = json.loads(t[t.index('|| {}, ') + 7:t.rindex('}') + 1])
    cur.update(add)
    open(p + '.tmp', 'w', encoding='utf-8').write('window.APE_RBR = Object.assign(window.APE_RBR || {}, ' + json.dumps(cur, separators=(',', ':'), ensure_ascii=False) + ');\n')
    os.replace(p + '.tmp', p)
open(donep, 'w').write('\n'.join(sorted(done) + sorted('!' + k for k in bad)))
# achievement dates of the main account (first / last battle it was earned in, and how often) -> data/ach_dates.js
from collections import Counter
me = Counter(r.get('player') for r in R).most_common(1)[0][0]
achd = {}; since = None
for p in sorted(glob.glob(os.path.join(outd, '[0-9]' * 6 + '.js'))):
    t = open(p, encoding='utf-8').read(); d = json.loads(t[t.index('|| {}, ') + 7:t.rindex('}') + 1])
    for dt, pl in d.items():
        o = pl.get(me) or {}
        m0 = re.match(r'(\d+)\.(\d+)\.(\d+)', dt); d0 = '%s-%s-%s' % (m0.group(3), m0.group(2), m0.group(1)); since = min(since or d0, d0)
        m = re.match(r'(\d+)\.(\d+)\.(\d+) (\d+):(\d+)', dt); iso = '%s-%s-%s %s:%s' % (m.group(3), m.group(2), m.group(1), m.group(4), m.group(5))
        for a in o.get('ach') or []:
            k = (a[0] or '').lower(); c = a[1] or 1
            e = achd.setdefault(k, [iso, iso, 0, a[2]])
            e[0] = min(e[0], iso); e[1] = max(e[1], iso); e[2] += c
open(os.path.join(adir, 'data', 'ach_dates.js'), 'w', encoding='utf-8').write('window.APE_ACHD = ' + json.dumps({'player': me, 'since': since, 'a': achd}, ensure_ascii=False) + ';\n')
print('achievement dates', len(achd))
print('battle details %d (errors %d, left %d, no constants for build skipped %d)' % (ok, err, len([k for k in todo if k not in done]), len(skipped)))
