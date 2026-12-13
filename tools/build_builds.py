"""Commander skills / upgrades used by the other players in my recorded Random Battles -> data/builds.js  (SERVER page)
Usage: python3 build_builds.py <ApeRadar_dir>
Reads data/rdetail/*.js (per-player results), data/replay_import.js (teams, result, account win rates), data/ship_btl.json.
Per ship, rows are split by age (0: last 90 days, 1: 91-365 days, 2: older) and by player (0: account WR < 55% or unknown, 1: >= 55%)."""
import collections, glob, json, os, re, sys, time, datetime
adir = sys.argv[1]
D = lambda *p: os.path.join(adir, 'data', *p)
J = json.JSONDecoder()
def load(p, pat):
    t = open(p, encoding='utf-8').read(); m = re.search(pat, t); return J.raw_decode(t, m.end())[0]
ships = load(os.path.join(adir, 'ApeRadar-Web.html'), r'(?m)^const SHIPS = ')
IDX = {'AirCarrier': 0, 'Battleship': 1, 'Cruiser': 2, 'Destroyer': 3, 'Submarine': 5}
teams = {r['dateTime']: r for r in load(D('replay_import.js'), r'APE_REPLAY_IMPORT\s*=\s*')}
now = time.time(); JST = datetime.timezone(datetime.timedelta(hours=9))
C = collections.Counter
new = lambda: {'n': 0, 'w': 0, 'r': 0, 'd': 0, 'x': 0, 'f': 0, 'sn': 0, 'un': 0, 's': C(), 'u': C(), 'sv': 0, 'pot': 0, 'pw': 0, 'pn': 0, 'rx': 0, 'ex': 0, 'lt': 0}
# I win more than half of my battles, so allies win too often and enemies too rarely: count wins relative to the side's own average
_res = C(r.get('result') for r in teams.values() if r.get('result')); _tot = max(1, sum(_res.values()))
MAIN = C(r.get('player') for r in teams.values()).most_common(1)[0][0]
BASE = {'a': _res['W'] / _tot, 'e': _res['L'] / _tot}
KEY = {'AirCarrier': 'cv', 'Battleship': 'bb', 'Cruiser': 'ca', 'Destroyer': 'dd', 'Submarine': 'ss'}
wb = lambda w: 0 if w is None else 1 + sum(w >= x for x in (.45, .48, .5, .52, .55, .6))
BL = json.load(open(D('badge_lines.json'))) if os.path.exists(D('badge_lines.json')) else {'lines': {}}; lines = BL['lines']
cells, myxp, maps, trend = {}, {}, {}, {}
agg, full, mine, slot, battles, span = {}, {}, {}, {}, 0, [1e12, 0]
seen = set()
for f in sorted(glob.glob(D('rdetail', '*.js'))):
    t = open(f, encoding='utf-8').read()
    for m in re.finditer(r'Object\.assign\(window\.APE_RDETAIL,', t):
        for dt, pl in J.raw_decode(t, m.end())[0].items():
            r = teams.get(dt)
            if not r or not r.get('rost') or dt in seen: continue
            seen.add(dt)
            ts = datetime.datetime.strptime(dt, '%d.%m.%Y %H:%M:%S').replace(tzinfo=JST).timestamp()
            age = (now - ts) / 86400; per = 0 if age <= 90 else 1 if age <= 365 else 2
            side = {v[1]: (k, v) for k in 'ae' for v in r['rost'].get(k) or []}
            battles += 1; span = [min(span[0], ts), max(span[1], ts)]
            rtyp = {(ships.get(str(v[0])) or {}).get('type') for k in 'ae' for v in r['rost'].get(k) or []}
            for name, q in pl.items():
                sid = str(q.get('s')); si = ships.get(sid)
                if not si or name not in side: continue
                k, v = side[name]
                up = q.get('up') or []; sk = q.get('sk') or []
                sk = sorted(sk[IDX[si['type']]]) if len(sk) > IDX[si['type']] else []
                nslot = 1 if si['tier'] < 3 else 2 if si['tier'] < 5 else 3 if si['tier'] == 5 else 4 if si['tier'] < 8 else 5 if si['tier'] == 8 else 6
                if len(up) == nslot:   # every slot filled: position = slot
                    for i, u in enumerate(up): slot.setdefault(u, C())[i + 1] += 1
                ym = dt[6:10] + dt[3:5]; y = KEY[si['type']]; rx = q.get('x') or 0; alive = (q.get('hp') or 0) > 0
                won = (r.get('result') == 'W' and k == 'a') or (r.get('result') == 'L' and k == 'e'); isme = bool(v[2] or name == r.get('player'))
                mp = maps.setdefault(r.get('map') or '?', {}).setdefault(per, {'n': 0, 'W': 0, 'L': 0, 'D': 0, 'dur': 0, 'c': {}, 'me': {}})
                if isme:
                    mp['n'] += 1; mp[r.get('result') if r.get('result') in ('W', 'L', 'D') else 'D'] += 1; mp['dur'] += r.get('bdur') or 0
                    x = mp.setdefault('x', {'tw': [0, 0], 'dv': {}, 'cv': [0, 0], 'ss': [0, 0], 'sh': {}})   # team WR gap, solo/division, battles with a CV / a submarine, my ships: [n, wins] each
                    if r.get('aw') and r.get('ew'): x['tw'][0] += 1; x['tw'][1] += r['aw'] - r['ew']
                    for cell in (x['dv'].setdefault('solo' if (r.get('div') or 'SOLO') == 'SOLO' else 'div', [0, 0]), x['sh'].setdefault(sid, [0, 0])) + ((x['cv'],) if 'AirCarrier' in rtyp else ()) + ((x['ss'],) if 'Submarine' in rtyp else ()):
                        cell[0] += 1; cell[1] += won
                mc = mp['me' if isme else 'c'].setdefault(y, [0, 0, 0, 0, 0, 0, 0, 0, 0, 0])          # n, wins, damage, frags, survived, base XP, potential damage, capture points, distance, seconds alive
                for i, x in enumerate((1, won, q.get('d') or 0, q.get('k') or 0, alive, rx, q.get('pot') or 0, q.get('cap') or 0, q.get('dist') or 0, q.get('lt') or 0)): mc[i] += x
                if isme and rx and ym >= '202504' and r.get('player') == MAIN: myxp[sid] = max(myxp.get(sid, 0), rx)   # since the badges exist, main account
                if v[2] or name == r.get('player'):              # my own ship: keep my latest build, leave it out of the sample
                    if (sk or up) and ts > mine.get(sid, (0,))[0]: mine[sid] = (ts, sk, up)
                    continue
                wr = v[5] if len(v) > 5 else None
                a = agg.setdefault(sid, {}).setdefault((per, 1 if wr is not None and wr >= .55 else 0), new())
                a['n'] += 1; a['d'] += q.get('d') or 0; a['x'] += q.get('x') or 0; a['f'] += q.get('k') or 0
                if r.get('result') in ('W', 'L', 'D'):
                    a['r'] += 1; a['w'] += won - BASE[k] + .5
                a['sv'] += alive; a['pot'] += q.get('pot') or 0; a['rx'] += rx; a['lt'] += q.get('lt') or 0
                if wr is not None: a['pw'] += wr; a['pn'] += 1
                ck = (si['tier'], y, won, wb(wr), ym >= '202411');   # recent and older battles apart: XP levels drift
                c = cells.setdefault(ck, [0, 0]); c[0] += 1; c[1] += rx; a.setdefault('ck', C())[ck] += 1
                qt = '%sQ%d' % (dt[6:10], (int(dt[3:5]) + 2) // 3)
                for who in (sid, y + str(si['tier'])):
                    tr = trend.setdefault(who, {}).setdefault(qt, [0, 0, 0, 0, 0, 0, 0])   # n, wins (side-adjusted), damage, base XP, frags, survived, potential
                    for i, x in enumerate((1, won - BASE[k] + .5, q.get('d') or 0, rx, q.get('k') or 0, alive, q.get('pot') or 0)): tr[i] += x
                if sk: a['sn'] += 1; a['s'].update(sk); fb = full.setdefault(sid, {}).setdefault(tuple(sk), [0, 0, C()]); fb[0] += 1; fb[1] += won - BASE[k] + .5; fb[2].update([tuple(up)] if len(up) == nslot else [])
                if up: a['un'] += 1; a['u'].update(up)
def chg_fixed():
    """Balance-change history. A clone whose English name is shared with a ship of another tier (X Vrijheid, a Gouden Leeuw clone, against the VIII premium
    Vrijheid) got the other ship's changes by name matching: it takes its base ship's history instead."""
    if not os.path.exists(D('ship_changes.json')): return None
    c = json.load(open(D('ship_changes.json'))); S = c.get('ships', {})
    cp = os.path.join(adir, 'tools', 'work', 'clones.json'); CLm = json.load(open(cp)) if os.path.exists(cp) else {}
    byn = {}
    for i, si in ships.items(): byn.setdefault(si.get('name_en-us'), set()).add((i, si.get('tier')))
    for cid, base in CLm.items():
        si = ships.get(str(cid))
        if si and any(t != si.get('tier') for i, t in byn.get(si.get('name_en-us'), ())): S[str(cid)] = S.get(str(base), [])
    return c
out = {}
for sid, g in agg.items():
    for a in g.values():          # expected base XP: same tier, class, result, player win-rate band and era
        a['ex'] = sum(n * cells[ck][1] / cells[ck][0] for ck, n in a['ck'].items())
    o = {'p': [[p, h, a['n'], a['r'], round(a['w'], 1), a['d'], a['x'], a['f'], a['sn'], a['un'], dict(a['s']), dict(a['u']), a['sv'], round(a['pot']), round(a['pw'], 2), a['pn'], a['rx'], round(a['ex']), round(a['lt'])] for (p, h), a in sorted(g.items())]}
    # exact skill sets with the upgrade set most often used with them: top 3 by use and top 3 by win rate (pulled toward the ship's own win rate, 20+ uses)
    fl = full.get(sid, {}); tn = sum(v[0] for v in fl.values()); tw = sum(v[1] for v in fl.values()) / tn if tn else .5
    pack = lambda b: [fl[b][0], round(fl[b][1] / fl[b][0], 4), list(b), list(fl[b][2].most_common(1)[0][0]) if fl[b][2] else [], fl[b][2].most_common(1)[0][1] if fl[b][2] else 0, sum(fl[b][2].values())]
    use = sorted((b for b in fl if fl[b][0] >= 3), key=lambda b: -fl[b][0])[:3]
    win = sorted((b for b in fl if fl[b][0] >= 20), key=lambda b: -(fl[b][1] + 50 * tw) / (fl[b][0] + 50))[:3]
    if use: o['b'] = [tn, [pack(b) for b in use], [pack(b) for b in win]]
    if sid in lines: o['tn'], o['t'] = lines[sid]          # efficiency badge lines: players compared, [3rd, 2nd, 1st, Expert] as [base XP, +- %]
    out[sid] = o
for sid, (ts, sk, up) in mine.items(): out.setdefault(sid, {'p': []})['me'] = [int(ts), sk, up]
for sid, x in myxp.items(): out.setdefault(sid, {'p': []})['mx'] = x
trend = {w: {q: [v[0], round(v[1], 1)] + [round(x) for x in v[2:]] for q, v in g.items() if v[0] >= 20} for w, g in trend.items()}
trend = {w: g for w, g in trend.items() if g}
btl = json.load(open(D('ship_btl.json'))) if os.path.exists(D('ship_btl.json')) else {}
day = lambda s: datetime.datetime.fromtimestamp(s, JST).strftime('%Y-%m-%d')
res = {'at': day(now), 'battles': battles, 'from': day(span[0]), 'to': day(span[1]), 'btlAt': btl.get('at'), 'linesAt': BL.get('at'), 'linesN': BL.get('players'), 'btl': btl.get('btl') or {},
       'slot': {str(u): c.most_common(1)[0][0] for u, c in slot.items()}, 'srv': json.load(open(D('server_ships.json'))) if os.path.exists(D('server_ships.json')) else None, 'strend': json.load(open(D('server_trend.json'))) if os.path.exists(D('server_trend.json')) else None, 'chg': chg_fixed(), 'rps': json.load(open(D('replay_stats.json'))) if os.path.exists(D('replay_stats.json')) else None, 'mm': json.load(open(D('mm_stats.json'))) if os.path.exists(D('mm_stats.json')) else None, 'meta': json.load(open(D('meta_builds.json'))) if os.path.exists(D('meta_builds.json')) else None, 'maps': maps, 'trend': trend, 'ships': out}
if battles < 100: raise SystemExit('too few battles: %d' % battles)
open(D('builds.js.tmp'), 'w', encoding='utf-8').write('window.APE_BUILDS=' + json.dumps(res, separators=(',', ':')) + ';\n')
os.replace(D('builds.js.tmp'), D('builds.js'))
print('builds', battles, 'battles', sum(p[2] for o in out.values() for p in o['p']), 'players', len(out), 'ships', os.path.getsize(D('builds.js')), 'bytes')
