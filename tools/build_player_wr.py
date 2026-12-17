"""Look up current Random-battle win rates for every player seen in the replay rosters.
Usage: python3 build_player_wr.py <ApeRadar_dir>   (env APE_BUDGET = seconds)
Cache: data/player_wr.json  {name: [wins, battles]}  ([0,0] = not found / hidden)"""
import json, os, sys, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
adir = sys.argv[1]
APP = os.environ.get('APE_APP_ID') or ''
REALM = os.environ.get('APE_REALM', 'asia')
if REALM == 'cn':                      # 国服：走 360 Vortex，不需要 application_id
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
budget = float(os.environ.get('APE_BUDGET', '0') or 0); t0 = time.time()
cp = os.path.join(adir, 'data', 'player_wr.json')
cache = json.load(open(cp, encoding='utf-8')) if os.path.exists(cp) else {}
s = open(os.path.join(adir, 'data', 'replay_import.js'), encoding='utf-8').read()
R = json.loads(s[s.index('['):s.rindex(']') + 1])
names = set()
for r in R:
    for side in ('a', 'e'):
        for v in (r.get('rost') or {}).get(side, []):
            if v[1] and not v[1].startswith(':'): names.add(v[1])
rk = os.path.join(adir, 'data', 'ranked_rosters.jsonl')   # ranked rosters too (matchmaking fairness, build_mm_fair.py)
if os.path.exists(rk):
    for l in open(rk, encoding='utf-8'):
        try: d = json.loads(l)
        except Exception: continue
        for v in d.get('a', []) + d.get('e', []):
            if v[1] and not v[1].startswith(':'): names.add(v[1])
todo = sorted(n for n in names if n not in cache)
def get(path, **q):
    url = 'https://api.worldofwarships.' + {'asia':'asia','eu':'eu','na':'com','com':'com'}.get(os.environ.get('APE_REALM','asia'),'asia') + '/wows/%s/?%s' % (path, urllib.parse.urlencode(dict(application_id=APP, **q)))
    for i in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                d = json.load(r)
            if d.get('status') == 'ok': return d.get('data')
            time.sleep(1 + i)
        except Exception: time.sleep(1 + i)
    return None
def chunk(batch):
    lst = get('account/list', type='exact', search=','.join(batch), limit=100)
    if lst is None: return {}
    ids = {str(x['account_id']): x['nickname'] for x in lst}
    out = {n: [0, 0] for n in batch}
    if ids:
        info = get('account/info', account_id=','.join(ids), fields='statistics.pvp.battles,statistics.pvp.wins,hidden_profile') or {}
        for aid, v in info.items():
            n = ids.get(aid); st = ((v or {}).get('statistics') or {}).get('pvp') or {}
            if n and st.get('battles'): out[n] = [st.get('wins', 0), st['battles']]
    return out
def cn_chunk(batch):
    """国服 Vortex：昵称搜索一次即带 pvp 统计，直接得到 [wins, battles]"""
    import cn_vortex
    out = {}
    for n in batch:
        try:
            out[n] = cn_vortex.name_wr(n)
        except Exception:
            out[n] = [0, 0]
        time.sleep(0.05)
    return out

batches = [todo[i:i + 100] for i in range(0, len(todo), 100)]
done = 0
work_fn = cn_chunk if REALM == 'cn' else chunk
with ThreadPoolExecutor(6) as ex:
    futs = []
    for b in batches:
        futs.append(ex.submit(work_fn, b))
    for f in futs:
        if budget and time.time() - t0 > budget: break
        try: cache.update(f.result()); done += 1
        except Exception: pass
        if done % 50 == 0: json.dump(cache, open(cp + '.tmp', 'w', encoding='utf-8')); os.replace(cp + '.tmp', cp)
    for f in futs: f.cancel()
json.dump(cache, open(cp + '.tmp', 'w', encoding='utf-8')); os.replace(cp + '.tmp', cp)
print('players', len(names), 'cached', len(cache), 'left', max(0, len(todo) - done * 100))

# after the win rates: refresh data/matchup.js (allies against enemies of the same class, for STATISTICS and the RADAR analysis)
try:
    import subprocess as _sp, sys as _sys, os as _os
    _sp.run([_sys.executable, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'build_matchup.py'), _sys.argv[1] if len(_sys.argv) > 1 else '.'], timeout=120, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
except Exception:
    pass
