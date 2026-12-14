"""Account ids for every player name seen in the replay rosters -> data/player_ids.json {name: account_id or 0}.
Usage: python3 build_player_ids.py <ApeRadar_dir>   (env APE_APP_ID, APE_REALM, APE_BUDGET seconds)"""
import json, os, sys, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
adir = sys.argv[1]; t0 = time.time(); budget = float(os.environ.get('APE_BUDGET', '150') or 150) or 3600   # 0 = no limit
cfg = {}
try: cfg = json.load(open(os.path.join(adir, 'config.json'), encoding='utf-8'))
except Exception: pass
APP = os.environ.get('APE_APP_ID') or cfg.get('app_id'); REALM = os.environ.get('APE_REALM') or cfg.get('realm') or 'asia'
HOST = {'asia': 'asia', 'eu': 'eu', 'na': 'com', 'com': 'com'}.get(REALM, 'asia')
cp = os.path.join(adir, 'data', 'player_ids.json')
cache = json.load(open(cp, encoding='utf-8')) if os.path.exists(cp) else {}
s = open(os.path.join(adir, 'data', 'replay_import.js'), encoding='utf-8').read(); R = json.loads(s[s.index('['):s.rindex(']') + 1])
names = {v[1] for r in R if (os.environ.get('APE_SOLO')!='1' or r.get('div')=='SOLO') for side in ('a', 'e') for v in (r.get('rost') or {}).get(side, []) if v[1] and not v[1].startswith(':')}
rk = os.path.join(adir, 'data', 'ranked_rosters.jsonl')
if os.path.exists(rk):
    for l in open(rk, encoding='utf-8'):
        d = json.loads(l)
        for v in d.get('a', []) + d.get('e', []):
            if v[1] and not v[1].startswith(':'): names.add(v[1])
todo = sorted(n for n in names if n not in cache)
def get(batch):
    url = 'https://api.worldofwarships.%s/wows/account/list/?%s' % (HOST, urllib.parse.urlencode({'application_id': APP, 'type': 'exact', 'search': ','.join(batch), 'limit': 100}))
    for i in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r: d = json.load(r)
            if d.get('status') == 'ok': return batch, {a['nickname']: a['account_id'] for a in d['data'] or []}
        except Exception: pass
        time.sleep(1 + i)
    return batch, None
B = [todo[i:i + 100] for i in range(0, len(todo), 100)]
with ThreadPoolExecutor(10) as ex:
    for batch, got in ex.map(get, B):
        if got is None: continue
        low = {k.lower(): v for k, v in got.items()}
        for n in batch: cache[n] = low.get(n.lower(), 0)
        if budget and time.time() - t0 > budget: break
json.dump(cache, open(cp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('names', len(names), 'ids', sum(1 for v in cache.values() if v), 'not found', sum(1 for v in cache.values() if not v), 'left', len([n for n in names if n not in cache]))
