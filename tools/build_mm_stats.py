"""Matchmaking analysis from my recorded Random Battles -> data/mm_stats.json (read by the STATISTICS page through builds.js).
Inputs: data/replay_import.js (rosters with each player's CURRENT account win rate, my result, my division), data/rdetail/*.js (per-player end state),
tools/work/enc_modules.json (to find hybrid ships: non-carriers that carry aircraft squadrons).
Answers the points raised on NGA (tid 48049097): is the team gap different from a random split, by hour, solo vs division, one-sided games over time,
how strong hidden-stat players are, and battles with a hybrid ship on one side only.
Usage: python3 build_mm_stats.py <ApeRadar_dir>"""
import json, re, glob, os, sys, random, statistics as S, collections, datetime
A = sys.argv[1] if len(sys.argv) > 1 else '.'
J = json.JSONDecoder()
t = open(os.path.join(A, 'data', 'replay_import.js'), encoding='utf-8').read(); m = re.search(r'APE_REPLAY_IMPORT\s*=\s*', t); R = J.raw_decode(t, m.end())[0]
DET = {}
for f in glob.glob(os.path.join(A, 'data', 'rdetail', '*.js')):
    s = open(f, encoding='utf-8').read()
    for mm in re.finditer(r'Object\.assign\(window\.APE_RDETAIL,', s): DET.update(J.raw_decode(s, mm.end())[0])
EP = os.path.join(A, 'tools', 'work', 'enc_modules.json')
HY = set()
if os.path.exists(EP):
    for k, v in json.load(open(EP)).items():
        p = v.get('default_profile') or {}
        if v.get('type') != 'AirCarrier' and any(p.get(x) for x in ('torpedo_bomber', 'dive_bomber', 'fighters')): HY.add(int(k))
HP_ = os.path.join(A, 'tools', 'work', 'hybrid_ships.json')   # short list shipped with the public version
if os.path.exists(HP_): HY |= set(json.load(open(HP_))['ships'])
HY |= {3529422672}   # Amiral Lartigue: aircraft not listed in the encyclopedia profile
random.seed(7)
def when(dt):
    d, mo, y, h, mi, se = map(int, re.match(r'(\d+)\.(\d+)\.(\d+) (\d+):(\d+):(\d+)', dt).groups()); return y, mo, h
def avg(L): L = [x for x in L if x is not None]; return sum(L) / len(L) if L else None
def r1(x, n=1): return None if x is None else round(x, n)
B = []   # one row per battle with a result and a roster
for r in R:
    ro = r.get('rost'); res = r.get('result')
    if not ro or res not in ('W', 'L'): continue
    a = [v for v in ro['a'] if not v[2]]; e = ro['e']
    wa = [v[5] * 100 for v in a if len(v) > 5 and v[5] is not None]; we = [v[5] * 100 for v in e if len(v) > 5 and v[5] is not None]
    if len(wa) < 6 or len(we) < 6: continue
    y, mo, h = when(r['dateTime'])
    d = DET.get(r['dateTime']) or {}
    alive = lambda L: sum(1 for v in L if (d.get(v[1]) or {}).get('hp', 0) and d[v[1]]['hp'] > 0) if d else None
    sa, se = alive(ro['a']), alive(ro['e'])
    marg = None if sa is None else (sa - se if res == 'W' else se - sa)
    hyA = any(v[0] in HY for v in a); hyE = any(v[0] in HY for v in e)
    hid = [v for v in a + e if len(v) <= 5 or v[5] is None]
    hx = [(d.get(v[1]) or {}).get('x') for v in hid] if d else []
    B.append(dict(y=y, ym='%d-%02d' % (y, mo), h=h, solo=(r.get('div') or 'SOLO') == 'SOLO', win=res == 'W', wa=wa, we=we, gap=avg(wa) - avg(we),
                  marg=marg, dur=r.get('bdur'), hyA=hyA, hyE=hyE, myhy=False, hid=len(hid),
                  kx=[((d.get(v[1]) or {}).get('x'), v[5] * 100) for v in a + e if len(v) > 5 and v[5] is not None and d.get(v[1])] if d else [],
                  hx=[x for x in hx if x is not None]))
def null_share(rows, thr=-3, reps=20):
    """share of battles with an ally gap <= thr if the 23 other players had been split at random (11 / 12), keeping who had a known win rate"""
    k = n = 0
    for b in rows:
        P = b['wa'] + b['we']; na = len(b['wa'])
        for _ in range(reps):
            random.shuffle(P); g = avg(P[:na]) - avg(P[na:]); k += g <= thr; n += 1
    return k / n if n else None
def block(rows):
    if not rows: return None
    g = [b['gap'] for b in rows]; win = lambda L: r1(100 * sum(b['win'] for b in L) / len(L)) if L else None
    lo = [b for b in rows if b['gap'] <= -3]; mid = [b for b in rows if -3 < b['gap'] < 3]; hi = [b for b in rows if b['gap'] >= 3]
    M = [b['marg'] for b in rows if b['marg'] is not None]
    return {'n': len(rows), 'gap': r1(S.mean(g), 2), 'sd': r1(S.pstdev(g), 2), 'lo': r1(100 * len(lo) / len(rows)), 'hi': r1(100 * len(hi) / len(rows)),
            'wlo': win(lo), 'wmid': win(mid), 'whi': win(hi), 'w': win(rows),
            'stomp': r1(100 * sum(x >= 6 for x in M) / len(M)) if M else None, 'nm': len(M),
            'uni': r1(100 * avg([sum(x >= 60 for x in b['wa'] + b['we']) / len(b['wa'] + b['we']) for b in rows])),
            'pwr': r1(avg([avg(b['wa'] + b['we']) for b in rows]), 2), 'spread': r1(avg([S.pstdev(b['wa'] + b['we']) for b in rows]), 2),
            'hid': r1(avg([b['hid'] for b in rows]), 2)}
out = {'at': datetime.date.today().isoformat(), 'battles': len(B), 'note': 'player win rates are their account win rates when looked up (late 2026), not at battle time'}
out['year'] = {str(y): {'all': block([b for b in B if b['y'] == y]), 'solo': block([b for b in B if b['y'] == y and b['solo']]), 'div': block([b for b in B if b['y'] == y and not b['solo']])} for y in sorted({b['y'] for b in B})}
out['total'] = {'all': block(B), 'solo': block([b for b in B if b['solo']]), 'div': block([b for b in B if not b['solo']])}
out['null_lo'] = r1(100 * null_share([b for b in B if b['solo']]))
HB = [(0, 3), (3, 6), (6, 9), (9, 12), (12, 15), (15, 18), (18, 21), (21, 24)]
out['hour'] = [dict(b=f'{a:02d}–{c:02d}', all=block([x for x in B if a <= x['h'] < c]), solo=block([x for x in B if a <= x['h'] < c and x['solo']]),
                    sh=r1(100 * sum(x['solo'] for x in B if a <= x['h'] < c) / max(1, sum(1 for x in B if a <= x['h'] < c)))) for a, c in HB]
yms = sorted({b['ym'] for b in B})[-24:]
out['month'] = [dict(m=ym, **(block([b for b in B if b['ym'] == ym]) or {})) for ym in yms]
# one-sided games against the gap, and against the spread of skill in the battle
def band(rows, key, cuts):
    o = []
    for lo, hi in cuts:
        L = [b for b in rows if b['marg'] is not None and lo <= key(b) < hi]
        o.append({'b': [lo, hi], 'n': len(L), 'stomp': r1(100 * sum(b['marg'] >= 6 for b in L) / len(L)) if L else None})
    return o
out['stomp_gap'] = band(B, lambda b: abs(b['gap']), [(0, 1), (1, 2), (2, 3), (3, 5), (5, 99)])
out['stomp_spread'] = band(B, lambda b: S.pstdev(b['wa'] + b['we']), [(0, 4), (4, 5), (5, 6), (6, 7), (7, 99)])
# hidden-stat players: base XP rank in the battle, against players whose win rate is known
def pct_rank(x, L): return sum(v < x for v in L) / len(L) if L else None
kr, hr = [], []
for b in B:
    xs = [x for x, w in b['kx'] if x is not None] + b['hx']
    if len(xs) < 10: continue
    kr += [(pct_rank(x, xs), w) for x, w in b['kx'] if x is not None]; hr += [pct_rank(x, xs) for x in b['hx']]
if kr and hr:
    bins = collections.defaultdict(list)
    for q, w in kr: bins[min(9, int(q * 10))].append(w)
    curve = {k: S.mean(v) for k, v in bins.items()}
    est = S.mean(curve[min(9, int(q * 10))] for q in hr)
    out['hidden'] = {'n': len(hr), 'rank': r1(100 * S.mean(hr)), 'rank_known': r1(100 * S.mean(q for q, w in kr)), 'wr_est': r1(est), 'per_battle': r1(avg([b['hid'] for b in B]), 2)}
# hybrid ship (a non-carrier with squadrons) on one side only, my own ship left out
one = [b for b in B if b['hyA'] != b['hyE']]
if one:
    wa_ = [b for b in one if b['hyA']]; we_ = [b for b in one if b['hyE']]
    out['hybrid'] = {'ships': len(HY), 'n': len(one), 'ally_n': len(wa_), 'ally_w': r1(100 * sum(b['win'] for b in wa_) / len(wa_)) if wa_ else None,
                     'enemy_n': len(we_), 'enemy_w': r1(100 * sum(b['win'] for b in we_) / len(we_)) if we_ else None, 'base_w': r1(100 * sum(b['win'] for b in B) / len(B))}
_fp = os.path.join(A, 'data', 'mm_fair.json')   # matchmaking fairness tests (build_mm_fair.py)
if os.path.exists(_fp): out['fair'] = json.load(open(_fp, encoding='utf-8'))
json.dump(out, open(os.path.join(A, 'data', 'mm_stats.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('mm battles', len(B), 'bytes', os.path.getsize(os.path.join(A, 'data', 'mm_stats.json')))
