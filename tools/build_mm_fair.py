"""Matchmaking fairness tests -> data/mm_fair.json (merged into mm_stats.json by build_mm_stats.py; STATISTICS page, MATCHMAKING).
Is the team assignment random, does it depend on my recent results / ship / form, are losing streaks and runs of one-sided games
more than chance, when do destroyers and submarines die early. Players' strength = their account win rate from the server census
(tools/census/pack), with this battle's own result taken out. Only players placed by the matchmaker are compared: me, my division
and every other division (prebattle ids from the replays, data/prebattle.jsonl) are left out, and so are the mirror ships of those.
Inputs: data/replay_import.js, data/rdetail/*.js, data/player_ids.json, data/prebattle.jsonl, data/replay_cache.jsonl,
data/ranked_rosters.jsonl, tools/work/ship_premium.json.   numpy only.   Usage: python3 build_mm_fair.py <ApeRadar_dir>"""
import json, re, glob, os, sys, math, collections, datetime
import numpy as np
A = sys.argv[1] if len(sys.argv) > 1 else '.'
D = lambda *p: os.path.join(A, *p)
J = json.JSONDecoder(); rng = np.random.default_rng(7); M0 = 0.49; K = 50
def jsv(path, key):
    s = open(path, encoding='utf-8').read(); m = re.search(key, s); return J.raw_decode(s, m.end())[0]
R = jsv(D('data', 'replay_import.js'), r'APE_REPLAY_IMPORT\s*=\s*')
DET = {}
for f in glob.glob(D('data', 'rdetail', '*.js')):
    s = open(f, encoding='utf-8').read()
    for mm in re.finditer(r'Object\.assign\(window\.APE_RDETAIL,', s): DET.update(J.raw_decode(s, mm.end())[0])
SH = {k: (v.get('tier'), v.get('type')) for k, v in jsv(D('ApeRadar-Web.html'), r'const SHIPS = ').items()}
IDS = json.load(open(D('data', 'player_ids.json'), encoding='utf-8')) if os.path.exists(D('data', 'player_ids.json')) else {}
PP = D('tools', 'work', 'ship_premium.json')
if not os.path.exists(PP) and os.environ.get('APE_APP_ID'):   # premium / special flags from the WG encyclopedia
    try:
        import urllib.request
        host = {'asia': 'asia', 'eu': 'eu', 'na': 'com', 'com': 'com'}.get(os.environ.get('APE_REALM', 'asia'), 'asia'); pg = 1; prem = {}
        while True:
            d = json.load(urllib.request.urlopen('https://api.worldofwarships.%s/wows/encyclopedia/ships/?application_id=%s&fields=is_premium,is_special&page_no=%d&limit=100' % (host, os.environ['APE_APP_ID'], pg), timeout=60))
            for k, v in d['data'].items(): prem[k] = [int(bool(v['is_premium'])), int(bool(v['is_special']))]
            if pg >= d['meta']['page_total']: break
            pg += 1
        json.dump(prem, open(PP, 'w'))
    except Exception as e: print('premium flags:', e)
PREM = json.load(open(D('tools', 'work', 'ship_premium.json'))) if os.path.exists(D('tools', 'work', 'ship_premium.json')) else {}
# players' strength: the server census when there is one (tools/census, private), otherwise each player's current
# Random Battle record looked up through the WG API by build_player_wr.py (data/player_wr.json {name: [wins, battles]})
cp = D('tools', 'census', 'acc_tot.npz')
packs = sorted(glob.glob(D('tools', 'census', 'pack', 'p_*.npz')))
USE_CENSUS = bool(packs or os.path.exists(cp)) and os.environ.get('APE_NO_CENSUS') != '1'
if USE_CENSUS:
    if not os.path.exists(cp) or (packs and os.path.getmtime(packs[-1]) > os.path.getmtime(cp)):
        Aa, Bb, Ww, SB, SW = [], [], [], [], []
        for f in packs:
            d = np.load(f); acc = d['acc']; idx = np.repeat(np.arange(len(acc)), d['cnt']); v = d['v']
            for col, L in ((0, Bb), (1, Ww), (7, SB), (8, SW)): L.append(np.bincount(idx, weights=v[:, col].astype(np.float64), minlength=len(acc)))
            Aa.append(acc)
        Aa = np.concatenate(Aa); o = np.argsort(Aa)
        np.savez(cp, acc=Aa[o], b=np.concatenate(Bb)[o], w=np.concatenate(Ww)[o], sb=np.concatenate(SB)[o], sw=np.concatenate(SW)[o])
    T = np.load(cp); TA, TB, TW = T['acc'], T['b'], T['w']
    def census(name):
        a = IDS.get(name, 0)
        if not a: return None
        j = np.searchsorted(TA, a)
        return (TW[j], TB[j]) if j < len(TA) and TA[j] == a else None
else:
    PWR = json.load(open(D('data', 'player_wr.json'), encoding='utf-8')) if os.path.exists(D('data', 'player_wr.json')) else {}
    if not PWR:
        print('mm_fair: no player strength (no census, no data/player_wr.json) - skipped'); sys.exit(0)
    def census(name):
        v = PWR.get(name)
        return (float(v[0]), float(v[1])) if v and v[1] else None
def skill(c, won):               # shrunk win rate, this battle's result taken out
    if c is None: return M0
    w, b = c
    if won is not None and b >= 2: w, b = w - won, b - 1
    return (w + K * M0) / (b + K)
# division ids per battle: {dateTime: {name: prebattle}}
DV = {}
if os.path.exists(D('data', 'prebattle.jsonl')):
    pb = {}
    for l in open(D('data', 'prebattle.jsonl'), encoding='utf-8'):
        try: d = json.loads(l)
        except Exception: continue
        if d.get('pv') is not None: pb[d['file']] = d['pv']
    for l in open(D('data', 'replay_cache.jsonl'), encoding='utf-8'):
        try: r = json.loads(l)
        except Exception: continue
        if r.get('file') in pb:
            nm = {a: v.get('n') for a, v in (r.get('pl') or {}).items()}
            DV[r['dateTime']] = {nm.get(a) or a: p for a, p in pb[r['file']].items()}
ts = lambda dt: datetime.datetime.strptime(dt, '%d.%m.%Y %H:%M:%S').timestamp()
RND = ('SOLO', 'DUO', 'TRIO')
rows = []
for r in sorted(R, key=lambda r: ts(r['dateTime'])):
    if r.get('div') not in RND: continue
    res = r.get('result') if r.get('result') in ('W', 'L') else None
    me = None; P = []
    for side in 'ae':
        for v in (r.get('rost') or {}).get(side, []):
            tier, typ = SH.get(str(v[0]), (None, None))
            if v[2]: me = dict(ship=v[0], tier=tier, typ=typ); continue
            won = None if res is None else int((side == 'a') == (res == 'W'))
            c = census(v[1]) if v[1] and not v[1].startswith(':') else None
            P.append(dict(side=side, name=v[1], tier=tier, typ=typ, sk=skill(c, won), known=c is not None))
    if not me: continue
    rows.append(dict(dt=r['dateTime'], t=ts(r['dateTime']), div=r['div'], res=res, bdur=r.get('bdur'), dmg=r.get('dmg'), me=me, P=P, det=DET.get(r['dateTime']), myname=r.get('player'), dv=DV.get(r['dateTime'])))
# ---- matchmaker-placed gap: mirrored pairs, divisions and their mirrors left out
def place_gap(r):
    dv = r['dv']
    if dv is None: return None
    inD = lambda p: p['name'] in dv
    Aa = [p for p in r['P'] if p['side'] == 'a']; E = [p for p in r['P'] if p['side'] == 'e']
    Ar = [p for p in Aa if not inD(p)]; Er = [p for p in E if not inD(p)]; uE, uA = set(), set()
    for x in [r['me']] + [p for p in Aa if inD(p)]:
        for j, e in enumerate(Er):
            if j not in uE and (e['tier'], e['typ']) == (x['tier'], x['typ']): uE.add(j); break
    for x in [p for p in E if inD(p)]:
        for j, a in enumerate(Ar):
            if j not in uA and (a['tier'], a['typ']) == (x['tier'], x['typ']): uA.add(j); break
    pr = []
    for i, a in enumerate(Ar):
        if i in uA: continue
        for j, e in enumerate(Er):
            if j not in uE and (e['tier'], e['typ']) == (a['tier'], a['typ']): uE.add(j); pr.append(a['sk'] - e['sk']); break
    return np.array(pr) if len(pr) >= 5 else None
for r in rows:
    r['pr'] = place_gap(r); r['g'] = None if r['pr'] is None else float(r['pr'].mean() * 100)
def perm(pr):
    s = rng.choice([-1, 1], size=(400, len(pr))); nl = (s * pr).sum(1); o = pr.sum()
    return (np.sum(nl < o) + .5 * np.sum(nl == o)) / 400
def ci(v):
    v = np.asarray(v, float); m = v.mean(); se = v.std() / math.sqrt(len(v)) if len(v) > 1 else 0; return m, se
def pnorm(z): return math.erfc(abs(z) / math.sqrt(2))
def r2(x, n=2): return None if x is None else round(float(x), n)
out = {'v': 1, 'made': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'src': 'census' if USE_CENSUS else 'api'}
def rand_block(G):
    if not G: return None
    g = [r['g'] for r in G]; m, se = ci(g); pp = np.array([perm(r['pr']) for r in G])
    # deciles of the percentile: flat if the assignment is random
    return dict(n=len(G), gap=r2(m, 3), lo=r2(m - 1.96 * se, 3), hi=r2(m + 1.96 * se, 3), pm=r2(pp.mean(), 3), t_lo=r2(np.mean(pp < .05) * 100, 1), t_hi=r2(np.mean(pp > .95) * 100, 1),
                dec=np.histogram(pp, bins=10, range=(0, 1))[0].tolist())
G = [r for r in rows if r['g'] is not None]
out['rand'] = {'solo': rand_block([r for r in G if r['div'] == 'SOLO']), 'div': rand_block([r for r in G if r['div'] != 'SOLO'])}
ds = [[], []]
for r in rows:
    if r['dv'] is None: continue
    for p in r['P']:
        if p['known']: ds[0 if p['name'] in r['dv'] else 1].append(p['sk'])
out['div_skill'] = [r2(np.mean(ds[0]) * 100, 1), r2(np.mean(ds[1]) * 100, 1)] if ds[0] and ds[1] else None
GW = [r for r in G if r['res']]; gg = np.array([r['g'] for r in GW]); ww = np.array([r['res'] == 'W' for r in GW])
out['wr_gap'] = [[lo, hi, int(((gg > lo) & (gg <= hi)).sum()), r2(ww[(gg > lo) & (gg <= hi)].mean() * 100, 1)] for lo, hi in [(-99, -3), (-3, -1), (-1, 1), (1, 3), (3, 99)]]
# ---- in-battle annotations
for r in rows:
    r['inb'] = False; det = r['det']
    if not (det and r['bdur'] and r['res']): continue
    bd = r['bdur']; names = {p['name']: p for p in r['P']}; info = []
    for n, d in det.items():
        if n == r['myname']: p = dict(side='a', typ=r['me']['typ'], tier=r['me']['tier'], sk=None, name=n); mine = True
        elif n in names: p = names[n]; mine = False
        else: continue
        lt = d.get('lt') or 0; dead = (d.get('hp', 1) == 0) or lt < bd - 2
        info.append((p, lt, dead, mine))
    if len(info) < 20: continue
    al = lambda s, t: sum(1 for x in info if x[0]['side'] == s and not (x[2] and x[1] <= t))
    r['endA'], r['endE'] = al('a', bd), al('e', bd); r['mid'] = al('a', .6 * bd) - al('e', .6 * bd)
    de = sorted((x[1], x[0]['side']) for x in info if x[2]); r['fb'] = de[0][1] if de else None
    r['eA'] = sum(1 for x in info if x[0]['side'] == 'a' and not x[3] and x[0]['typ'] in ('Destroyer', 'Submarine') and x[2] and x[1] <= 300)
    r['eE'] = sum(1 for x in info if x[0]['side'] == 'e' and x[0]['typ'] in ('Destroyer', 'Submarine') and x[2] and x[1] <= 300)
    r['os'] = r['res'] == 'L' and (r['endE'] - r['endA'] >= 6 or bd <= 600)
    r['cr'] = r['res'] == 'W' and (r['endA'] - r['endE'] >= 6 or bd <= 600)
    r['info'] = info; r['inb'] = True
# ---- claims: next battle's matchmaker-placed gap by condition
seq = [r for r in rows if r['res']]
ok = lambda a, b: b['t'] - a['t'] < 3600 + (a['bdur'] or 1200)
base = float(np.mean([r['g'] for r in seq if r['g'] is not None]))
C = collections.defaultdict(list)
run = 0; sess = 0; shipN = collections.Counter(); shipW = collections.Counter(); recent = []; avgd = collections.defaultdict(list)
for i, r in enumerate(seq):
    p = seq[i - 1] if i else None; cont = bool(p) and ok(p, r)
    if cont and p['me']['ship'] == r['me']['ship']: run += 1
    else:
        if cont and run >= 3: C['ship_switch3'].append(r)
        run = 0
    sess = sess + 1 if cont else 1
    if cont:
        C['after_' + p['res']].append(r)
        if i >= 3 and all(ok(seq[j - 1], seq[j]) for j in range(i - 2, i)):
            l3 = [seq[j]['res'] for j in range(i - 3, i)]
            if len(set(l3)) == 1: C['after_3' + l3[0]].append(r)
        if p['res'] == 'W' and p.get('mid') is not None and p['mid'] <= -2: C['after_comeback'].append(r)
        if p['res'] == 'W' and p['g'] is not None and p['g'] <= -2: C['after_weakwin'].append(r)
        if p['dmg'] and avgd[p['me']['ship']]:
            rel = p['dmg'] / np.mean(avgd[p['me']['ship']])
            C['prevdmg_' + ('a' if rel < .6 else 'b' if rel < 1 else 'c' if rel < 1.5 else 'd')].append(r)
    else: C['first'].append(r)
    C['run_' + ('0' if run == 0 else '1' if run == 1 else '2' if run == 2 else '3' if run <= 4 else '5' if run <= 9 else '10')].append(r)
    C['sess_' + ('1' if sess == 1 else '2' if sess <= 3 else '4' if sess <= 6 else '7' if sess <= 10 else '11')].append(r)
    n = shipN[r['me']['ship']]
    C['new_' + ('0' if n < 5 else '5' if n < 20 else '20' if n < 50 else '50' if n < 150 else '150')].append(r)
    if n >= 20:
        sw = shipW[r['me']['ship']] / n; C['shipwr_' + ('a' if sw < .55 else 'b' if sw < .65 else 'c' if sw < .75 else 'd')].append(r)
    if len(recent) >= 20:
        rw = np.mean(recent[-20:]); C['form_' + ('a' if rw <= .45 else 'b' if rw <= .6 else 'c' if rw <= .75 else 'd')].append(r)
    hr = int(r['dt'][11:13]); C['hour_' + ('0' if hr < 4 else '4' if hr < 12 else '12' if hr < 18 else '18' if hr < 21 else '21')].append(r)
    f = PREM.get(str(r['me']['ship']))
    if f: C['prem_' + ('special' if f[1] else 'premium' if f[0] else 'tech')].append(r)
    shipN[r['me']['ship']] += 1; shipW[r['me']['ship']] += r['res'] == 'W'; recent.append(r['res'] == 'W')
    if r['dmg']: avgd[r['me']['ship']].append(r['dmg'])
def cs(L):
    g = [r['g'] for r in L if r['g'] is not None]
    if len(g) < 10: return [len(g), None, None, None, r2(np.mean([r['res'] == 'W' for r in L]) * 100, 1) if L else None]
    m, se = ci(g); return [len(g), r2(m, 2), r2(se, 2), r2(pnorm((m - base) / se) if se else 1, 3), r2(np.mean([r['res'] == 'W' for r in L]) * 100, 1)]
out['base'] = r2(base, 3); out['claims'] = {k: cs(v) for k, v in C.items()}
# tier position after a win / a loss (same tier ship)
tp = {'W': [0, 0], 'L': [0, 0]}
for i in range(1, len(seq)):
    p, r = seq[i - 1], seq[i]
    if not ok(p, r) or r['me']['tier'] != p['me']['tier'] or not r['me']['tier']: continue
    tt = [q['tier'] for q in r['P'] if q['tier']]
    if tt: tp[p['res']][r['me']['tier'] < max(tt)] += 1
out['tier'] = {k: [sum(v), r2(v[1] / max(1, sum(v)) * 100, 1)] for k, v in tp.items()}
pb_ = collections.defaultdict(list)
for r in seq:
    f = PREM.get(str(r['me']['ship'])); tt = [q['tier'] for q in r['P'] if q['tier']]
    if f and tt and r['me']['tier'] in (8, 9, 10): pb_[('special' if f[1] else 'premium' if f[0] else 'tech') + str(r['me']['tier'])].append(r['me']['tier'] < max(tt))
out['prem_bottom'] = {k: [len(v), r2(np.mean(v) * 100, 1)] for k, v in sorted(pb_.items())}
# ---- one-sided games and early destroyer / submarine deaths
Dd = [r for r in seq if r['inb']]
if Dd:
    L = [r for r in Dd if r['res'] == 'L']
    fr = lambda f: [r2(np.mean([f(r) for r in L if r['os']]) * 100, 1), r2(np.mean([f(r) for r in L if not r['os']]) * 100, 1)]
    out['os'] = dict(n=len(Dd), rate=r2(np.mean([r['os'] for r in Dd]) * 100, 1), crush=r2(np.mean([r['cr'] for r in Dd]) * 100, 1),
                     gap=fr(lambda r: r['g'] is not None and r['g'] <= -2), first=fr(lambda r: r['fb'] == 'a'), early=fr(lambda r: r['eA'] >= 1),
                     wr_first=[r2(np.mean([r['res'] == 'W' for r in Dd if r['fb'] == 'a']) * 100, 1), r2(np.mean([r['res'] == 'W' for r in Dd if r['fb'] == 'e']) * 100, 1)])
    inst = []
    for r in Dd:
        tt = [x[0]['tier'] for x in r['info'] if x[0]['tier']]; mx = max(tt) if tt else None
        cnt = lambda s, t: sum(1 for x in r['info'] if x[0]['side'] == s and x[0]['typ'] == t)
        for p, lt, dead, mine in r['info']:
            if mine or p['typ'] not in ('Destroyer', 'Submarine'): continue
            o = 'e' if p['side'] == 'a' else 'a'
            inst.append((dead and lt <= 300, p['typ'], p['sk'] if p.get('known') else None, p['tier'] < mx if (p['tier'] and mx) else None, cnt(o, 'Destroyer'), cnt(o, 'Submarine'), cnt(o, 'AirCarrier'), bool(r['dv'] and p['name'] in r['dv'])))
    def by(f):
        d = collections.defaultdict(list)
        for x in inst:
            k = f(x)
            if k is not None: d[k].append(x[0])
        return [[str(k), len(v), r2(np.mean(v) * 100, 1)] for k, v in sorted(d.items(), key=lambda z: str(z[0]))]
    out['early'] = dict(n=len(inst), base=r2(np.mean([x[0] for x in inst]) * 100, 1),
        type=by(lambda x: x[1]), skill=by(lambda x: None if x[2] is None else ('1 <47' if x[2] < .47 else '2 47-50' if x[2] < .5 else '3 50-53' if x[2] < .53 else '4 53-57' if x[2] < .57 else '5 57+')),
        bottom=by(lambda x: x[3]), edd=by(lambda x: min(x[4], 5)), ess=by(lambda x: min(x[5], 3)), ecv=by(lambda x: min(x[6], 2)), div=by(lambda x: x[7]))
    tg = collections.defaultdict(list)
    for r in Dd: tg[min(r['eA'], 3)].append(r)
    out['early']['team'] = [[k, len(v), r2(len(v) / len(Dd) * 100, 1), r2(np.mean([r['res'] == 'W' for r in v]) * 100, 1), r2(np.mean([r['os'] for r in v]) * 100, 1)] for k, v in sorted(tg.items())]
    tn = collections.defaultdict(list)
    for r in Dd: tn[max(-2, min(2, r['eA'] - r['eE']))].append(r['res'] == 'W')
    out['early']['net'] = [[k, len(v), r2(np.mean(v) * 100, 1)] for k, v in sorted(tn.items())]
    pt = {t: np.mean([x[0] for x in inst if x[1] == t]) for t in ('Destroyer', 'Submarine')}
    e2 = []
    for r in Dd:
        dist = np.array([1.0])
        for p in r['P']:
            if p['side'] == 'a' and p['typ'] in pt: dist = np.convolve(dist, [1 - pt[p['typ']], pt[p['typ']]])
        e2.append(dist[2:].sum())
    out['early']['two'] = [r2(np.mean([r['eA'] >= 2 for r in Dd]) * 100, 1), r2(np.mean(e2) * 100, 1)]
    out['early']['gap'] = [[k, r2(np.mean([r['g'] for r in Dd if r['g'] is not None and min(r['eA'], 2) == k]), 2)] for k in (0, 1, 2)]
# ---- streaks against chance: per-battle win / one-sided probability from the pre-battle gap (logistic), simulated
def logit_fit(X, y, it=30):
    X = np.column_stack([np.ones(len(X)), X]); w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); H = X.T @ (X * (p * (1 - p))[:, None]) + 1e-6 * np.eye(len(w)); w += np.linalg.solve(H, X.T @ (y - p))
    return lambda Z: 1 / (1 + np.exp(-np.column_stack([np.ones(len(Z)), Z]) @ w))
g = np.array([r['g'] if r['g'] is not None else np.nan for r in seq]); y = np.array([r['res'] == 'W' for r in seq], float)
dvv = np.array([r['div'] for r in seq]); yr = np.array([int(r['dt'][6:10]) for r in seq])
X = np.column_stack([np.nan_to_num(g), np.isnan(g), dvv == 'DUO', dvv == 'TRIO'] + [yr == v for v in sorted(set(yr))[1:]]).astype(float)
pw = logit_fit(X, y)(X); hos = np.array([r['inb'] for r in seq]); yo = np.array([bool(r.get('os')) for r in seq], float)
po = logit_fit(X[hos], yo[hos])(X)
brk = np.array([True] + [not ok(seq[i - 1], seq[i]) for i in range(1, len(seq))])
def runs(v, b):
    L = []; c = 0
    for i in range(len(v)):
        if b[i] and c: L.append(c); c = 0
        if v[i]: c += 1
        elif c: L.append(c); c = 0
    if c: L.append(c)
    return L
def st(w, o):
    Ls = runs(~w, brk); Os = runs(o, brk | ~hos)
    return dict(L4=sum(x >= 4 for x in Ls), L5=sum(x >= 5 for x in Ls), L6=sum(x >= 6 for x in Ls), Lmax=max(Ls) if Ls else 0, O2=sum(x >= 2 for x in Os), O3=sum(x >= 3 for x in Os), Omax=max(Os) if Os else 0)
obs = st(y.astype(bool), yo.astype(bool)); sims = collections.defaultdict(list)
for _ in range(1000):
    for k, v in st(rng.random(len(y)) < pw, (rng.random(len(y)) < po) & hos).items(): sims[k].append(v)
out['streak'] = dict(n=len(seq), rows={k: [obs[k], r2(np.mean(v), 1), float(np.percentile(v, 95)), r2(np.mean(np.array(v) >= obs[k]), 3)] for k, v in sims.items()})

# ---- one-sided games, solo and division apart; division games with the division mates made as strong as an average solo player
if Dd:
    def mates(r):
        dv = r['dv']
        if not dv: return []
        pb = dv.get(r['myname'])
        return [p for p in r['P'] if p['side'] == 'a' and pb is not None and dv.get(p['name']) == pb] if pb is not None else []
    sp = {}
    for tag, L0 in (('solo', [r for r in Dd if r['div'] == 'SOLO']), ('div', [r for r in Dd if r['div'] != 'SOLO'])):
        if not L0: continue
        L = [r for r in L0 if r['res'] == 'L']
        fr = lambda f: [r2(np.mean([f(r) for r in L if r['os']]) * 100, 1), r2(np.mean([f(r) for r in L if not r['os']]) * 100, 1)]
        sp[tag] = dict(n=len(L0), rate=r2(np.mean([r['os'] for r in L0]) * 100, 1), crush=r2(np.mean([r['cr'] for r in L0]) * 100, 1), wr=r2(np.mean([r['res'] == 'W' for r in L0]) * 100, 1),
                       gap=fr(lambda r: r['g'] is not None and r['g'] <= -2), first=fr(lambda r: r['fb'] == 'a'), early=fr(lambda r: r['eA'] >= 1),
                       wr_first=[r2(np.mean([r['res'] == 'W' for r in L0 if r['fb'] == 'a']) * 100, 1), r2(np.mean([r['res'] == 'W' for r in L0 if r['fb'] == 'e']) * 100, 1)])
    Am = [r for r in Dd if r['g'] is not None and r['dv'] is not None]
    if Am and sp.get('div'):
        yrs = sorted({int(r['dt'][6:10]) for r in Am}); trs = sorted({r['me']['tier'] for r in Am if r['me']['tier']})
        mk = [(len(mates(r)), np.mean([p['sk'] for p in mates(r) if p['known']]) if any(p['known'] for p in mates(r)) else 0.501) for r in Am]
        def F(r, mn, ms): return [r['g'], mn * (ms - 0.501) * 100, mn] + [int(r['dt'][6:10]) == y for y in yrs[1:]] + [r['me']['tier'] == t for t in trs[1:]]
        X = np.array([F(r, mn, ms) for r, (mn, ms) in zip(Am, mk)], float); Xa = np.array([F(r, mn, 0.501) for r, (mn, ms) in zip(Am, mk)], float)
        dm = np.array([r['div'] != 'SOLO' for r in Am])
        cf = {}
        for k, yv in (('os', np.array([r['os'] for r in Am], float)), ('win', np.array([r['res'] == 'W' for r in Am], float))):
            f = logit_fit(X, yv); cf[k] = [r2(yv[dm].mean() * 100, 1), r2(f(Xa[dm]).mean() * 100, 1)]
        ms_ = [ms for (mn, ms), r in zip(mk, Am) if r['div'] != 'SOLO' and mn]
        sp['div_avg'] = dict(rate=cf['os'][1], wr=cf['win'][1], mate_skill=r2(np.mean(ms_) * 100, 1))
    # early DD / SS deaths of the players the matchmaker placed (division mates out), division games weighted to the solo mix of year x tier
    def er(r, side):
        mm = {p['name'] for p in mates(r)}
        v = [dead and lt <= 300 for p, lt, dead, mine in r['info'] if p['side'] == side and not mine and p['name'] not in mm and p['typ'] in ('Destroyer', 'Submarine')]
        return v
    S_ = [r for r in Dd if r['div'] == 'SOLO']; D_ = [r for r in Dd if r['div'] != 'SOLO']
    if S_ and D_:
        key = lambda r: (r['dt'][6:10], r['me']['tier']); cnS = collections.Counter(map(key, S_)); cnD = collections.Counter(map(key, D_))
        wt = {k: cnS[k] / len(S_) / (cnD[k] / len(D_)) for k in cnD if k in cnS}
        def rate(L, side, w=None):
            num = den = 0.0
            for r in L:
                v = er(r, side); x = 1.0 if w is None else w.get(key(r), 0)
                num += x * sum(v); den += x * len(v)
            return r2(num / den * 100, 1) if den else None
        sp['early'] = dict(solo=[rate(S_, 'a'), rate(S_, 'e')], div=[rate(D_, 'a', wt), rate(D_, 'e', wt)])
    out['os_split'] = sp

# ---- one-sided losses by month, hour and my tier (with the matchmaker-placed gap and the strength of the room)
if Dd:
    def lob(r):
        k = [p['sk'] for p in r['P'] if p['known']]
        return np.mean(k) * 100 if k else None
    def grp(keyf, order=None):
        d = collections.defaultdict(list)
        for r in Dd: d[keyf(r)].append(r)
        ks = order or sorted(d)
        res = []
        for k in ks:
            L = d.get(k)
            if not L: continue
            g = [r['g'] for r in L if r['g'] is not None]; lb = [x for x in map(lob, L) if x is not None]; so = [r['os'] for r in L if r['div'] == 'SOLO']
            res.append([k, len(L), r2(np.mean([r['os'] for r in L]) * 100, 1), r2(np.mean(so) * 100, 1) if len(so) >= 30 else None, len(so),
                        r2(np.mean([r['res'] == 'W' for r in L]) * 100, 1), r2(np.mean(g), 2) if len(g) >= 20 else None, r2(np.mean(lb), 1) if lb else None])
        return res
    hb = lambda h: '00-04' if h < 4 else '04-12' if h < 12 else '12-18' if h < 18 else '18-21' if h < 21 else '21-24'
    tb_ = lambda t: 'VI-' if (t or 0) <= 6 else {7: 'VII', 8: 'VIII', 9: 'IX', 10: 'X', 11: 'XI'}.get(t, '?')
    by = {'month': grp(lambda r: r['dt'][6:10] + '-' + r['dt'][3:5]), 'hour': grp(lambda r: hb(int(r['dt'][11:13])), ['00-04', '04-12', '12-18', '18-21', '21-24']),
          'tier': grp(lambda r: tb_(r['me']['tier']), ['VI-', 'VII', 'VIII', 'IX', 'X', 'XI'])}
    ms = [x for x in by['month'] if x[1] >= 80]
    if len(ms) > 2:
        n_ = np.array([x[1] for x in ms], float); r_ = np.array([x[2] for x in ms]) / 100; p_ = np.average(r_, weights=n_)
        chi = float(np.sum((r_ - p_) ** 2 / (p_ * (1 - p_) / n_))); df = len(ms) - 1
        # chi-square upper tail via Wilson-Hilferty (no scipy)
        z = ((chi / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
        by['month_test'] = [r2(chi, 1), df, r2(0.5 * math.erfc(z / math.sqrt(2)), 3), r2(p_ * 100, 1)]
    out['by'] = by
# ---- ranked (no divisions; all players placed by the matchmaker)
RKp = D('data', 'ranked_rosters.jsonl')
if os.path.exists(RKp):
    RK = []
    for l in open(RKp, encoding='utf-8'):
        d = json.loads(l)
        if d.get('a') and d.get('res') in ('W', 'L'): d['t'] = ts(d['dateTime']); RK.append(d)
    RK.sort(key=lambda d: d['t'])
    for d in RK:
        me = [v for v in d['a'] if v[2]]; d['g'] = None
        if not me: continue
        mt = SH.get(str(me[0][0]), (None, None))
        Aa = [(SH.get(str(v[0]), (None, None)), skill(census(v[1]), None)) for v in d['a'] if not v[2]]
        E = [(SH.get(str(v[0]), (None, None)), skill(census(v[1]), None)) for v in d['e']]
        u = set()
        for j, (c, s) in enumerate(E):
            if c == mt: u.add(j); break
        pr = []
        for c, s in Aa:
            for j, (c2, s2) in enumerate(E):
                if j not in u and c2 == c: u.add(j); pr.append(s - s2); break
        if len(pr) >= 4: d['pr'] = np.array(pr); d['g'] = float(d['pr'].mean() * 100)
    GR = [d for d in RK if d['g'] is not None]
    if GR:
        out['rand']['ranked'] = rand_block(GR)
        c = collections.defaultdict(list)
        for i in range(1, len(RK)):
            p, r = RK[i - 1], RK[i]
            if r['g'] is not None and r['t'] - p['t'] < 3600 + 1200: c['after_' + p['res']].append(r)
        out['ranked_claims'] = {k: cs(v) for k, v in c.items()}
json.dump(out, open(D('data', 'mm_fair.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('mm_fair: random battles', len(seq), 'placed-gap', len(G), 'detail', len(Dd), 'bytes', os.path.getsize(D('data', 'mm_fair.json')))
