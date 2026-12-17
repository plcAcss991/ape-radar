# -*- coding: utf-8 -*-
"""补充规则 1：暴毙两档 / 舰种联动 / 胜率差 的对局分析（可参数化，可跳过）

默认口径：
  --early 300       暴毙 A 档：存活 <= 300 秒（5 分钟）
  --early2 420      暴毙 B 档：存活 <= 420 秒（7 分钟）
  --lowdmg 30000    且 伤害 < 30000
  --heavy 120000    高输出 / 高伤败：>= 120000

输出：data/analysis_daily.md 与 data/analysis_daily.json（已被 .gitignore 排除）
只读 replay，不上传任何东西。报告为纯文本对齐表格，不含图表、不含按日/按船统计。
"""
import argparse, collections, glob, json, os, re, statistics as st
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
CACHE = os.path.join(DATA, 'replay_players.json')
TYP = {'Battleship': '战列', 'Cruiser': '巡洋', 'Destroyer': '驱逐', 'AirCarrier': '航母', 'Submarine': '潜艇'}
CLS_ORDER = ['战列', '巡洋', '驱逐', '潜艇', '航母', '其他']


# ---------- 基础 ----------
def load_import():
    p = os.path.join(DATA, 'replay_import.js')
    if not os.path.exists(p):
        return []
    t = open(p, encoding='utf-8').read()
    i = t.find('[')
    return json.JSONDecoder().raw_decode(t, i)[0] if i >= 0 else []


def load_ships():
    p = os.path.join(ROOT, 'ApeRadar-Web.html')
    t = open(p, encoding='utf-8').read()
    m = re.search(r'const SHIPS = ', t)
    return json.JSONDecoder().raw_decode(t, m.end())[0] if m else {}


def replay_dirs(args):
    out = list(args.replays or [])
    cfg_p = os.path.join(ROOT, 'config.json')
    if os.path.exists(cfg_p):
        try:
            cfg = json.load(open(cfg_p, encoding='utf-8'))
            out += list(cfg.get('replay_dirs') or [])
            g = cfg.get('game_dir') or ''
            if g:
                out.append(os.path.join(g, 'replays'))
        except Exception:
            pass
    seen, res = set(), []
    for d in out:
        if d and os.path.isdir(d) and os.path.abspath(d) not in seen:
            seen.add(os.path.abspath(d))
            res.append(d)
    return res


# ---------- replay 解析 ----------
def parse_replays(dirs, refresh=False):
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import rpx
    old = {}
    if os.path.exists(CACHE) and not refresh:
        try:
            for b in json.load(open(CACHE, encoding='utf-8')):
                old[b['file']] = b
        except Exception:
            old = {}
    files = []
    for d in dirs:
        files += glob.glob(os.path.join(d, '**', '*.wowsreplay'), recursive=True)
    out, done = [], 0
    for p in sorted(set(files)):
        name = os.path.basename(p)
        stt = os.stat(p)
        if name in old and abs(old[name].get('mtime', 0) - stt.st_mtime) < 1:
            out.append(old[name])
            continue
        try:
            r = rpx.analyze(p)
        except Exception:
            continue
        pl = r.get('pl') or {}
        if not pl:
            continue
        rows = [{'n': v.get('n'), 's': v.get('s'), 't': v.get('t'), 'd': v.get('d'), 'x': v.get('x'),
                 'k': v.get('k'), 'lt': v.get('lt'), 'cap': v.get('cap')} for v in pl.values()]
        out.append({'file': name, 'dateTime': r.get('dateTime'), 'map': r.get('map'),
                    'type': r.get('type'), 'clock': r.get('clock'), 'mtime': stt.st_mtime, 'pl': rows})
        done += 1
    json.dump(out, open(CACHE, 'w', encoding='utf-8'), ensure_ascii=False)
    if done:
        print('解析新 replay: %d 个（缓存共 %d）' % (done, len(out)))
    return out


# ---------- 统计工具 ----------
def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else 0


def auc(ys, scores):
    """AUC = 随机取一个胜局和一个负局，胜局得分更高的概率"""
    pos = [s for y, s in zip(ys, scores) if y == 1]
    neg = [s for y, s in zip(ys, scores) if y == 0]
    if not pos or not neg:
        return None
    c = 0
    for p in pos:
        for n in neg:
            c += 1 if p > n else (0.5 if p == n else 0)
    return c / (len(pos) * len(neg))


def point_biserial(ys, xs):
    """点二列相关：y 为 0/1 时的 Pearson 相关，r_pb = (M1-M0)/sigma * sqrt(p*q)"""
    a = [x for y, x in zip(ys, xs) if y == 1]
    b = [x for y, x in zip(ys, xs) if y == 0]
    if not a or not b:
        return None
    sd = st.pstdev(xs)
    if not sd:
        return None
    p = len(a) / len(xs)
    return (st.mean(a) - st.mean(b)) / sd * (p * (1 - p)) ** 0.5


def pearson(xs, ys):
    """Pearson 相关：r = cov(x,y) / (sigma_x * sigma_y)"""
    if len(xs) < 2:
        return None
    mx, my = st.mean(xs), st.mean(ys)
    cov = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / len(xs)
    sx, sy = st.pstdev(xs), st.pstdev(ys)
    return cov / (sx * sy) if sx and sy else None


# ---------- 纯文本对齐表格 ----------
def _w(s):
    return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in str(s))


def tbl(headers, rows, aligns=None):
    rows = [[('' if c is None else str(c)) for c in r] for r in rows]
    aligns = aligns or ['l'] * len(headers)
    wds = [max([_w(h)] + [_w(r[i]) for r in rows]) for i, h in enumerate(headers)]

    def line(cells):
        out = []
        for c, wd, al in zip(cells, wds, aligns):
            pad = wd - _w(c)
            out.append((' ' * pad + c) if al == 'r' else (c + ' ' * pad))
        return '  '.join(out).rstrip()

    out = [line(headers), '  '.join('-' * wd for wd in wds)]
    out += [line(r) for r in rows]
    return '```text\n' + '\n'.join(out) + '\n```'


# ---------- 主分析 ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--replays', nargs='*', help='replay 目录（可多个）')
    ap.add_argument('--refresh', action='store_true', help='忽略缓存重解析')
    ap.add_argument('--no-replay', action='store_true', help='跳过 replay 解析')
    ap.add_argument('--early', type=int, default=300, help='暴毙 A 档存活上限（秒），默认 300')
    ap.add_argument('--early2', type=int, default=420, help='暴毙 B 档存活上限（秒），默认 420')
    ap.add_argument('--lowdmg', type=int, default=30000, help='暴毙/低输出伤害上限')
    ap.add_argument('--heavy', type=int, default=120000, help='高输出/高伤败伤害下限')
    ap.add_argument('--out', default=os.path.join(DATA, 'analysis_daily.md'))
    args = ap.parse_args()

    IMP = load_import()
    SH = load_ships()
    if not IMP:
        print('缺少 data/replay_import.js：先在页面点 UPDATE 读取 replay')
        return 1

    def cls(sid):
        s = SH.get(str(sid)) or {}
        return TYP.get(s.get('type'), s.get('type') or '其他')

    ME = collections.Counter(b.get('player') for b in IMP if b.get('player')).most_common(1)
    ME = ME[0][0] if ME else None

    battles = []
    for b in IMP:
        if not b.get('start') or b.get('result') not in ('W', 'L', 'D'):
            continue
        wr = {}
        for side in ('a', 'e'):
            for p in (b.get('rost') or {}).get(side) or []:
                if p:
                    wr[p[1]] = p[5]
        battles.append({'b': b, 'res': b['result'], 'wr': wr})
    if not battles:
        print('没有可分析的标准战斗')
        return 1

    print('标准战斗 %d 场' % len(battles))

    PL = {}
    if not args.no_replay:
        dirs = replay_dirs(args)
        if dirs:
            for b in parse_replays(dirs, args.refresh):
                PL[b['dateTime']] = b
        else:
            print('提示：没有找到 replay 目录（config.json 的 replay_dirs 为空），跳过逐玩家分析')

    T1, T2, LOW, HEAVY = args.early, args.early2, args.lowdmg, args.heavy
    badA = lambda p: (p.get('lt') or 0) <= T1 and (p.get('d') or 0) < LOW
    badB = lambda p: (p.get('lt') or 0) <= T2 and (p.get('d') or 0) < LOW
    lowd = lambda p: (p.get('d') or 0) < LOW

    rows = []
    for x in battles:
        r = PL.get(x['b']['dateTime'])
        x['pl'] = r['pl'] if r else []
        if r:
            me = None
            for p in x['pl']:
                if p['n'] == ME:
                    me = p
            if me:
                clock = max([p.get('lt') or 0 for p in x['pl']] or [0])
                x['me'] = me
                x['clock'] = clock
                x['ally'] = [p for p in x['pl'] if p['t'] == me['t']]
                x['en'] = [p for p in x['pl'] if p['t'] != me['t']]
                x['aDDS'] = [p for p in x['ally'] if cls(p['s']) in ('驱逐', '潜艇')]
                x['eDDS'] = [p for p in x['en'] if cls(p['s']) in ('驱逐', '潜艇')]
                x['aBC'] = [p for p in x['ally'] if cls(p['s']) in ('战列', '巡洋')]
                x['aDDSbA'] = [p for p in x['aDDS'] if badA(p)]
                x['eDDSbA'] = [p for p in x['eDDS'] if badA(p)]
                x['aDDSbB'] = [p for p in x['aDDS'] if badB(p)]
                x['aBCbA'] = [p for p in x['aBC'] if badA(p)]
                x['aBCbB'] = [p for p in x['aBC'] if badB(p)]
                x['ddsAlive'] = sum(1 for p in x['aDDS'] if (p.get('lt') or 0) >= clock - 1)
                x['bcDmg'] = mean([p.get('d') or 0 for p in x['aBC']])
                x['bcLowRate'] = (sum(1 for p in x['aBC'] if lowd(p)) / len(x['aBC'])) if x['aBC'] else None
                x['bcHi'] = sum(1 for p in x['aBC'] if (p.get('d') or 0) >= HEAVY)
        rows.append(x)

    have = [x for x in rows if x.get('pl')]
    md = []
    add = md.append

    add('# 补充规则 1 分析（暴毙两档）\n')
    add('口径：暴毙 A = 存活 ≤%d 秒且伤害 <%.1f 万；暴毙 B = 存活 ≤%d 秒且伤害 <%.1f 万；'
        '低输出 = 伤害 <%.1f 万；高输出 = 伤害 ≥%.1f 万；高伤败 = 失败且 ≥%.1f 万。\n'
        % (T1, LOW / 10000, T2, LOW / 10000, LOW / 10000, HEAVY / 10000, HEAVY / 10000))
    add('样本：标准战斗 %d 场，其中 %d 场有 replay 逐玩家明细。玩家胜率取自页面抓取的随机战数据（replay_import 的 roster）。\n'
        % (len(battles), len(have)))

    def wr(g):
        return sum(1 for x in g if x['res'] == 'W') / len(g) * 100 if g else 0

    def pct(a, b):
        return a / b * 100 if b else 0

    add('## 1. 按舰种基础\n')
    agg = collections.defaultdict(list)
    for x in have:
        clock = max([p.get('lt') or 0 for p in x['pl']] or [0])
        for p in x['pl']:
            agg[cls(p['s'])].append((p, clock))
    add(tbl(['舰种', '人次', '存活率', '零输出', '<%.0f万' % (LOW / 10000), '平均输出'],
            [[k, len(agg[k]),
              '%.1f%%' % pct(sum(1 for p, c in agg[k] if (p.get('lt') or 0) >= c - 1), len(agg[k])),
              '%.1f%%' % pct(sum(1 for p, _ in agg[k] if (p.get('d') or 0) == 0), len(agg[k])),
              '%.1f%%' % pct(sum(1 for p, _ in agg[k] if lowd(p)), len(agg[k])),
              format(round(mean([p.get('d') or 0 for p, _ in agg[k]])), ',')]
             for k in CLS_ORDER if k in agg],
            ['l', 'r', 'r', 'r', 'r', 'r']))
    add('说明：人次 = 该舰种在 %d 场里出现的总人数（双方合计）；存活 = 存活时长达到该局全场最长存活时长；'
        '零输出 = 伤害正好为 0；平均输出 = 该舰种所有人伤害的算术平均。\n' % len(have))

    add('## 2. 暴毙两档分布\n')
    add(tbl(['舰种', '人次', 'A:≤%ds且<%.0f万' % (T1, LOW / 10000), 'B:≤%ds且<%.0f万' % (T2, LOW / 10000)],
            [[k, len(agg[k]),
              '%d (%.1f%%)' % (sum(1 for p, _ in agg[k] if badA(p)), pct(sum(1 for p, _ in agg[k] if badA(p)), len(agg[k]))),
              '%d (%.1f%%)' % (sum(1 for p, _ in agg[k] if badB(p)), pct(sum(1 for p, _ in agg[k] if badB(p)), len(agg[k])))]
             for k in CLS_ORDER if k in agg],
            ['l', 'r', 'r', 'r']))
    add('说明：两档是包含关系（A 的条件更严、B 更宽），所以 B 的人数一定不少于 A。括号内是该档占该舰种人次的比例。\n')

    if not have:
        add('> 没有 replay 明细，后续各节跳过。\n')
        open(args.out, 'w', encoding='utf-8').write('\n'.join(md))
        print('写入 %s' % args.out)
        return 0

    # 3 战列和巡洋
    add('## 3. 战列和巡洋：暴毙、高输出 对胜负\n')
    bA1 = [x for x in have if x['aBCbA']]
    bB1 = [x for x in have if x['aBCbB']]
    hi = [x for x in have if x['bcHi']]
    none_hi = [x for x in have if not x['bcHi']]
    low3 = [x for x in have if sum(1 for p in x['aBC'] if lowd(p)) >= 3]
    add(tbl(['情形', '场次', '胜-负', '胜率'],
            [['我方战列和巡洋 有暴毙 A（≤%ds）' % T1, len(bA1),
              '%d-%d' % (sum(1 for x in bA1 if x['res'] == 'W'), sum(1 for x in bA1 if x['res'] == 'L')), '%.1f%%' % wr(bA1)],
             ['我方战列和巡洋 无暴毙 A', len(have) - len(bA1), '-', '%.1f%%' % wr([x for x in have if not x['aBCbA']])],
             ['我方战列和巡洋 有暴毙 B（≤%ds）' % T2, len(bB1),
              '%d-%d' % (sum(1 for x in bB1 if x['res'] == 'W'), sum(1 for x in bB1 if x['res'] == 'L')), '%.1f%%' % wr(bB1)],
             ['我方战列和巡洋 暴毙 A ≥2 人', len([x for x in have if len(x['aBCbA']) >= 2]), '-',
              '%.1f%%' % wr([x for x in have if len(x['aBCbA']) >= 2])],
             ['我方战列和巡洋 有人 ≥%.0f万' % (HEAVY / 10000), len(hi),
              '%d-%d' % (sum(1 for x in hi if x['res'] == 'W'), sum(1 for x in hi if x['res'] == 'L')), '%.1f%%' % wr(hi)],
             ['我方战列和巡洋 无人 ≥%.0f万' % (HEAVY / 10000), len(none_hi), '-', '%.1f%%' % wr(none_hi)],
             ['我方战列和巡洋 低输出（<%.0f万）≥3 人' % (LOW / 10000), len(low3), '-', '%.1f%%' % wr(low3)],
             ['我方高伤败（≥%.0f万仍败）' % (HEAVY / 10000),
              sum(1 for x in have if x['res'] == 'L' and (x['b'].get('dmg') or 0) >= HEAVY), '-', '-']],
            ['l', 'r', 'r', 'r']))
    add('说明：胜率 = 该组胜场 ÷ 该组场次，场次 = 满足该情形的对局数；“-” 表示这一行不适用（如“无暴毙”组不拆胜负）。'
        '对比看“有/无”两行的胜率差，就是该情形与胜负的关联幅度。\n')
    qs = sorted(x['bcDmg'] for x in have if x.get('aBC'))
    if qs:
        q1, q2 = qs[len(qs) // 3], qs[len(qs) * 2 // 3]
        add(tbl(['我方战列和巡洋 人均输出', '场次', '胜率'],
                [['低 1/3（<%s）' % format(round(q1), ','), len([x for x in have if x.get('aBC') and x['bcDmg'] < q1]), '%.1f%%' % wr([x for x in have if x.get('aBC') and x['bcDmg'] < q1])],
                 ['中 1/3', len([x for x in have if x.get('aBC') and q1 <= x['bcDmg'] <= q2]), '%.1f%%' % wr([x for x in have if x.get('aBC') and q1 <= x['bcDmg'] <= q2])],
                 ['高 1/3（>%s）' % format(round(q2), ','), len([x for x in have if x.get('aBC') and x['bcDmg'] > q2]), '%.1f%%' % wr([x for x in have if x.get('aBC') and x['bcDmg'] > q2])]],
                ['l', 'r', 'r']))
        add('说明：把每局“我方战列和巡洋的人均输出”排序后三等分（各 1/3 场次），看输出高低与胜率是否单调。'
            '人均输出 = 我方战列和巡洋伤害总和 ÷ 我方战列和巡洋人数。\n')

    # 4 驱逐/潜艇
    add('## 4. 驱逐/潜艇：暴毙 对胜负\n')
    aA = [x for x in have if x['aDDSbA']]
    eA = [x for x in have if x['eDDSbA']]
    aB = [x for x in have if x['aDDSbB']]
    add(tbl(['情形', '场次', '胜-负', '胜率'],
            [['我方驱逐/潜艇 有暴毙 A', len(aA), '%d-%d' % (sum(1 for x in aA if x['res'] == 'W'), sum(1 for x in aA if x['res'] == 'L')), '%.1f%%' % wr(aA)],
             ['我方驱逐/潜艇 无暴毙 A', len(have) - len(aA), '-', '%.1f%%' % wr([x for x in have if not x['aDDSbA']])],
             ['敌方驱逐/潜艇 有暴毙 A', len(eA), '%d-%d' % (sum(1 for x in eA if x['res'] == 'W'), sum(1 for x in eA if x['res'] == 'L')), '%.1f%%' % wr(eA)],
             ['敌方驱逐/潜艇 无暴毙 A', len(have) - len(eA), '-', '%.1f%%' % wr([x for x in have if not x['eDDSbA']])],
             ['我方驱逐/潜艇 有暴毙 B', len(aB), '-', '%.1f%%' % wr(aB)],
             ['我方驱逐/潜艇 无暴毙 B', len(have) - len(aB), '-', '%.1f%%' % wr([x for x in have if not x['aDDSbB']])],
             ['我方驱逐/潜艇 暴毙 A ≥2 人', len([x for x in have if len(x['aDDSbA']) >= 2]), '-', '%.1f%%' % wr([x for x in have if len(x['aDDSbA']) >= 2])],
             ['敌方驱逐/潜艇 暴毙 A ≥2 人', len([x for x in have if len(x['eDDSbA']) >= 2]), '-', '%.1f%%' % wr([x for x in have if len(x['eDDSbA']) >= 2])]],
            ['l', 'r', 'r', 'r']))
    add('说明：我方/敌方分别统计，看“谁家的驱逐潜艇先死”和胜负的关系。胜率算法同上。\n')

    # 5 联动
    add('## 5. 驱逐/潜艇暴毙 与 战列和巡洋暴毙/低输出（同一局内）\n')
    def bc_rate(g, tier='A'):
        tot = sum(len(x['aBC']) for x in g)
        badn = sum(len(x['aBCbA'] if tier == 'A' else x['aBCbB']) for x in g)
        return pct(badn, tot)

    def row5(lab, g, tier):
        lr = [x['bcLowRate'] for x in g if x['bcLowRate'] is not None]
        return [lab, len(g), '%.1f%%' % bc_rate(g, tier), '%.0f' % mean([x['bcDmg'] for x in g]),
                '%.1f%%' % (mean(lr) * 100) if lr else '-']

    gA1 = [x for x in have if x['aDDSbA']]
    gA0 = [x for x in have if not x['aDDSbA']]
    gAe = [x for x in have if x['eDDSbA']]
    rows5 = [row5('我方驱逐/潜艇 有暴毙 A → 战列和巡洋暴毙率 A', gA1, 'A'),
             row5('我方驱逐/潜艇 无暴毙 A → 战列和巡洋暴毙率 A', gA0, 'A'),
             row5('我方驱逐/潜艇 有暴毙 B → 战列和巡洋暴毙率 B', [x for x in have if x['aDDSbB']], 'B'),
             row5('我方驱逐/潜艇 无暴毙 B → 战列和巡洋暴毙率 B', [x for x in have if not x['aDDSbB']], 'B'),
             row5('敌方驱逐/潜艇 有暴毙 A → 我方战列和巡洋暴毙率 A', gAe, 'A'),
             row5('敌方驱逐/潜艇 无暴毙 A → 我方战列和巡洋暴毙率 A', [x for x in have if not x['eDDSbA']], 'A')]
    add(tbl(['情形', '场次', '战列和巡洋暴毙率', '战列和巡洋人均输出', '战列和巡洋低输出占比'], rows5,
            ['l', 'r', 'r', 'r', 'r']))
    add('说明：战列和巡洋暴毙率 = 该组对局中“我方战列和巡洋暴毙人数” ÷ “我方战列和巡洋总人次”（是人数占比，不是对局占比）；'
        '人均输出 = 我方战列和巡洋伤害总和 ÷ 人数；低输出占比 = 该组每局“伤害 <%.0f 万的人数占比”再取平均。\n' % (LOW / 10000))
    lay = []
    for tag, sel in (('胜局', 'W'), ('负局', 'L')):
        g1 = [x for x in have if x['res'] == sel and x['aDDSbA']]
        g0 = [x for x in have if x['res'] == sel and not x['aDDSbA']]
        lay.append(['%s：驱逐/潜艇 有暴毙 A' % tag, len(g1), '%.1f%%' % bc_rate(g1, 'A'), '%.0f' % mean([x['bcDmg'] for x in g1])])
        lay.append(['%s：驱逐/潜艇 无暴毙 A' % tag, len(g0), '%.1f%%' % bc_rate(g0, 'A'), '%.0f' % mean([x['bcDmg'] for x in g0])])
    add(tbl(['分层', '场次', '战列和巡洋暴毙率 A', '战列和巡洋人均输出'], lay, ['l', 'r', 'r', 'r']))
    add('说明：把对局先按胜负拆开，再比“驱逐/潜艇有没有暴毙”，用来排除“反正是败局，全队数据都差”的混淆。'
        '若胜负层内两组差不多，说明第 5 节上面的差异主要由胜负本身带来。\n')

    # 6 关联
    add('## 6. 战列和巡洋输出 与 驱逐/潜艇存活 的关联\n')
    pairs = [x for x in have if x.get('aDDS') and x.get('aBC')]
    r1 = pearson([x['ddsAlive'] for x in pairs], [x['bcDmg'] for x in pairs])
    r2 = pearson([len(x['aDDSbA']) for x in pairs], [x['bcDmg'] for x in pairs])
    r3 = pearson([len(x['aDDSbB']) for x in pairs], [x['bcDmg'] for x in pairs])
    pl_d = [(x, p) for x in pairs for p in x['aBC']]
    r4 = pearson([x['ddsAlive'] for x, p in pl_d], [p.get('d') or 0 for x, p in pl_d])
    med = st.median([x['bcDmg'] for x in pairs]) if pairs else 0
    ys = [1 if x['bcDmg'] >= med else 0 for x in pairs]
    au = auc(ys, [x['ddsAlive'] for x in pairs])
    add(tbl(['指标', '数值', '样本'],
            [['我方驱逐/潜艇存活人数 ↔ 战列和巡洋人均输出（对局级）', 'r = %.3f' % (r1 or 0), '%d 场' % len(pairs)],
             ['我方驱逐/潜艇暴毙 A 人数 ↔ 战列和巡洋人均输出', 'r = %.3f' % (r2 or 0), '%d 场' % len(pairs)],
             ['我方驱逐/潜艇暴毙 B 人数 ↔ 战列和巡洋人均输出', 'r = %.3f' % (r3 or 0), '%d 场' % len(pairs)],
             ['驱逐/潜艇存活人数 ↔ 战列和巡洋单人输出（玩家级）', 'r = %.3f' % (r4 or 0), '%d 人次' % len(pl_d)],
             ['驱逐/潜艇存活人数 预测“人均输出高于中位”', 'AUC = %.3f' % (au or 0), '%d 场' % len(pairs)]],
            ['l', 'l', 'r']))
    add('说明：r 是 Pearson 相关系数，r = cov(x,y) ÷ (σx·σy)，取值 −1 到 1；0 表示没有线性关系，正数表示同向、负数表示反向。'
        '本报告采用的强弱线：|r| < 0.1 视为无关，0.1–0.3 弱，0.3–0.5 中，≥ 0.5 强（该分档是我定的，不是统计教材标准）。\n')
    grp = []
    for k in (0, 1, 2, 99):
        g = [x for x in pairs if (x['ddsAlive'] >= 3 if k == 99 else x['ddsAlive'] == k)]
        if not g:
            continue
        lab = '我方驱逐/潜艇 全灭' if k == 0 else ('存活 1 人' if k == 1 else ('存活 2 人' if k == 2 else '存活 ≥3 人'))
        grp.append([lab, len(g), '%.0f' % mean([x['bcDmg'] for x in g]), '%.1f%%' % wr(g),
                    '%.1f%%' % pct(sum(len(x['aBCbA']) for x in g), sum(len(x['aBC']) for x in g))])
    add(tbl(['驱逐/潜艇存活', '场次', '战列和巡洋人均输出', '胜率', '战列和巡洋暴毙率 A'], grp, ['l', 'r', 'r', 'r', 'r']))
    add('说明：按“我方驱逐/潜艇剩几个活人”分组，看战列和巡洋的输出、胜率、暴毙率怎么变。'
        'AUC = 随机抽一个胜局和一个负局，胜局的该指标更高的概率；0.5 等于随机猜，1.0 等于完全分得开。'
        '本报告采用的分档：< 0.6 弱，0.6–0.7 一般，0.7–0.8 可用，≥ 0.8 强（同样是我定的线）。\n')

    # 7 胜率差
    add('## 7. 双方胜率差 预测胜负：驱逐/潜艇 vs 战列和巡洋\n')
    def wr_cls(x, side, names):
        group = x['ally'] if side == 'a' else x['en']
        v = [x['wr'].get(p['n']) for p in group if cls(p['s']) in names and x['wr'].get(p['n'])]
        return sum(v) / len(v) if v else None

    table = []
    for x in have:
        a_d = wr_cls(x, 'a', ('驱逐', '潜艇'))
        e_d = wr_cls(x, 'e', ('驱逐', '潜艇'))
        a_b = wr_cls(x, 'a', ('战列', '巡洋'))
        e_b = wr_cls(x, 'e', ('战列', '巡洋'))
        if None in (a_d, e_d, a_b, e_b):
            continue
        table.append((x, 1 if x['res'] == 'W' else 0, a_d - e_d, a_b - e_b))
    if table:
        ys9 = [t[1] for t in table]
        out9 = []
        for lab, i in (('驱逐/潜艇 双方胜率差', 2), ('战列和巡洋 双方胜率差', 3)):
            xs9 = [t[i] for t in table]
            pos = [t for t in table if t[i] > 0.005]
            neg = [t for t in table if t[i] < -0.005]
            sign_acc = sum(1 for t in table if (1 if t[i] > 0 else 0) == t[1]) / len(table) * 100
            out9.append([lab, '%d 场 %.1f%%' % (len(pos), wr([t[0] for t in pos])),
                         '%d 场 %.1f%%' % (len(neg), wr([t[0] for t in neg])),
                         '%.3f' % (auc(ys9, xs9) or 0), '%.3f' % (point_biserial(ys9, xs9) or 0),
                         '%.1f%%' % sign_acc])
        add(tbl(['胜率差来源', '占优时胜率', '劣势时胜率', 'AUC', '点二列 r', '符号命中'], out9,
                ['l', 'l', 'l', 'r', 'r', 'r']))
        add('说明：胜率差 = 我方该舰种玩家的平均胜率 − 敌方该舰种玩家的平均胜率；占优/劣势 = 差值 > +0.5% / < −0.5% 的对局。'
            '点二列 r = 胜负（1/0）与该差值的 Pearson 相关，公式 r = (M₁ − M₀) ÷ σ × √(p·q)，M₁/M₀ 是胜局/负局的差值均值，'
            'σ 是差值总体标准差，p、q 是胜、负占比；它和 AUC 一样只说明“这个差值能不能分开胜负”。'
            '符号命中 = 只按差值正负猜胜负的准确率，50% 等于瞎猜。\n')
        combos = [('驱逐/潜艇 占优 & 战列和巡洋 占优', 1, 1), ('驱逐/潜艇 占优 & 战列和巡洋 劣势', 1, -1),
                  ('驱逐/潜艇 劣势 & 战列和巡洋 占优', -1, 1), ('驱逐/潜艇 劣势 & 战列和巡洋 劣势', -1, -1)]

        def sgn(v, th=0.005):
            return 1 if v > th else (-1 if v < -th else 0)
        cr = []
        for lab, sd, sb in combos:
            g = [t[0] for t in table if sgn(t[2]) == sd and sgn(t[3]) == sb]
            cr.append([lab, len(g), '%.1f%%' % wr(g) if g else '-'])
        add(tbl(['组合', '场次', '胜率'], cr, ['l', 'r', 'r']))
        add('说明：把两种胜率差同时看，交叉成 2×2 组；场次少的格子波动大，只作方向参考。\n')
    else:
        add('> 缺少双方胜率数据，第 7 节跳过。\n')

    add('## 8. 指标定义与公式（附录）\n')
    add('- 胜率 = 胜场 ÷ 场次（平局计入场次、不算胜）。')
    add('- 暴毙 A = 存活时长 ≤ %d 秒 且 伤害 < %d；暴毙 B = 存活时长 ≤ %d 秒 且 伤害 < %d。' % (T1, LOW, T2, LOW))
    add('- 存活 = 存活时长达到该局全场最长存活时长（replay 的 clock 字段含结算时间，不能当对局结束时刻）。')
    add('- 低输出 = 伤害 < %d；高输出 = 伤害 ≥ %d；高伤败 = 失败且伤害 ≥ %d。' % (LOW, HEAVY, HEAVY))
    add('- Pearson r = Σ((x−x̄)(y−ȳ)) ÷ (n·σx·σy)，衡量两个连续量的线性相关，取值 −1…1。')
    add('- 点二列 r = (M₁ − M₀) ÷ σ × √(p·q)，是其中一个量只有 0/1 时的 Pearson r。')
    add('- AUC = P(得分_胜 > 得分_负) + 0.5 × P(得分_胜 = 得分_负)，即随机一胜一负，胜局得分更高的概率。')
    add('- 以上都是相关关系，不是因果；单组样本量小的行（< 15 场）只作方向参考。')

    open(args.out, 'w', encoding='utf-8').write('\n'.join(md))
    json.dump({'battles': len(battles), 'withReplay': len(have),
               'early': T1, 'early2': T2, 'lowDmg': LOW, 'heavy': HEAVY},
              open(os.path.join(DATA, 'analysis_daily.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('写入 %s' % args.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
