"""Ranked battle rosters + my result -> data/ranked_rosters.jsonl  {file,dateTime,a:[[shipId,name,me]],e:[...],res,pv:{name:prebattle}}
Usage: python3 build_ranked.py <ApeRadar_dir> <replays_dir>   (env APE_BUDGET seconds; incremental)"""
import json, os, sys, glob, struct, time, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rpx import load, pickles, is_player_list
from multiprocessing import Pool
def work(item):
    f, p = item
    try:
        h, b = load(p); o = 0; br = None
        if h.get('matchGroup') != 'ranked': return f, None
        while o + 12 <= len(b):
            sz, t, c = struct.unpack('<IIf', b[o:o+12]); d = b[o+12:o+12+sz]; o += 12 + sz
            if t == 34 and b'{' in d[:16]:
                try: br = json.loads(d[d.find(b'{'):].decode('utf-8', 'replace'))
                except Exception: br = None
        a, e = [], []
        for v in h.get('vehicles', []):
            (e if v.get('relation') == 2 else a).append([v.get('shipId'), v.get('name'), 1 if v.get('relation') == 0 else 0])
        res = None
        if br:
            cl = br.get('commonList') or []; pp = (br.get('playersPublicInfo') or {}).get(str(br.get('accountDBID'))) or []
            if len(cl) > 3 and len(pp) > 6: res = 'W' if cl[3] == pp[6] else ('L' if cl[3] in (0, 1) else 'D')
        return f, {'file': f, 'dateTime': h.get('dateTime'), 'a': a, 'e': e, 'res': res}
    except Exception: return f, None
if __name__ == '__main__':
    adir = sys.argv[1]; t0 = time.time(); budget = float(os.environ.get('APE_BUDGET', '0') or 0)
    out_p = os.path.join(adir, 'data', 'ranked_rosters.jsonl'); done = set()
    if os.path.exists(out_p):
        for l in open(out_p, encoding='utf-8'):
            try: done.add(json.loads(l)['file'])
            except Exception: pass
    want = set()
    for l in open(os.path.join(adir, 'data', 'replay_cache.jsonl'), encoding='utf-8'):
        try: r = json.loads(l)
        except Exception: continue
        if r.get('type') == 'ranked': want.add(r['file'])
    todo = []
    for d in sys.argv[2:]:
        for p in glob.glob(os.path.join(d, '**', '*.wowsreplay'), recursive=True):
            f = os.path.basename(p)
            if f in want and f not in done: todo.append((f, p)); done.add(f)
    n = 0
    with open(out_p, 'a', encoding='utf-8') as out, Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for f, r in pool.imap_unordered(work, todo, chunksize=4):
            n += 1
            out.write(json.dumps(r if r else {'file': f, 'bad': 1}, ensure_ascii=False) + '\n')
            if budget and time.time() - t0 > budget: break
        pool.terminate()
    print('done', n, 'left', len(todo) - n, 'sec', round(time.time() - t0))
