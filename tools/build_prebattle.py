"""Division (prebattle) id of every player in each Random Battle replay -> data/prebattle.jsonl
{"file","dateTime","pv":{account_id: prebattle_id}} (only players in a division). Incremental; env APE_BUDGET seconds.
Usage: python3 build_prebattle.py <ApeRadar_dir> <replays_dir> [more replay dirs]"""
import json, os, sys, glob, struct, collections, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpx import load, pickles, is_player_list
from multiprocessing import Pool
def divs(path):
    h, b = load(path); o = 0; recs = {}
    while o + 12 <= len(b):
        sz, t, c = struct.unpack('<IIf', b[o:o+12]); d = b[o+12:o+12+sz]; o += 12 + sz
        if b'\x80\x02' not in d: continue
        for ob in pickles(d):
            if is_player_list(ob):
                for x in ob:
                    r = dict(x); aid = r.get(0)
                    if isinstance(aid, int): recs.setdefault(aid, {}).update(r)
    me = h.get('playerName'); mine = next((r for r in recs.values() if me in r.values()), None)
    if not mine: return None
    rows = list(recs.values())
    for K in sorted(k for k in mine if isinstance(k, int)):
        rk = [r for r in rows if type(r.get(K)) is int]
        if len(rk) < 6 or type(mine.get(K)) is not int: continue
        vals = [r.get(K) for r in rk]
        if [r.get(K + 2) for r in rk] != vals: continue
        cnt = collections.Counter(v for v in vals if v)
        if all(2 <= n <= 3 and v > 1e6 for v, n in cnt.items()) and len(cnt) <= 12 and sum(1 for v in vals if v == 0) >= len(vals) / 3:
            return {str(a): r[K] for a, r in recs.items() if type(r.get(K)) is int and r.get(K)}
    return {}
def work(it):
    f, p, dt = it
    try: return f, dt, divs(p)
    except Exception: return f, dt, None
if __name__ == '__main__':
    adir = sys.argv[1]; t0 = time.time(); budget = float(os.environ.get('APE_BUDGET', '0') or 0)
    out_p = os.path.join(adir, 'data', 'prebattle.jsonl'); done = set()
    if os.path.exists(out_p):
        for l in open(out_p, encoding='utf-8'):
            try: done.add(json.loads(l)['file'])
            except Exception: pass
    paths = {}
    for d in sys.argv[2:]:
        for p in glob.glob(os.path.join(d, '**', '*.wowsreplay'), recursive=True): paths.setdefault(os.path.basename(p), p)
    todo = []
    for l in open(os.path.join(adir, 'data', 'replay_cache.jsonl'), encoding='utf-8'):
        try: r = json.loads(l)
        except Exception: continue
        if r.get('type') == 'pvp' and r['file'] in paths and r['file'] not in done: todo.append((r['file'], paths[r['file']], r.get('dateTime'))); done.add(r['file'])
    n = 0
    with open(out_p, 'a', encoding='utf-8') as out, Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for f, dt, pv in pool.imap_unordered(work, todo, chunksize=4):
            n += 1
            out.write(json.dumps({'file': f, 'dateTime': dt, 'pv': pv}) + '\n')
            if budget and time.time() - t0 > budget: break
        pool.terminate()
    print('done', n, 'left', len(todo) - n, 'sec', round(time.time() - t0))
