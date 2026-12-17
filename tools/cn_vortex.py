"""360 国服 Vortex API 适配层（ApeRadar-CN）。

主机：https://vortex.wowsgame.cn
- GET /api/accounts/search/{name}/        昵称精确搜索 -> spa_id + 分模式统计
- GET /api/accounts/{id}/                 账号详情（含各模式累计）
- GET /api/accounts/{id}/ships/{mode}/    单舰统计（mode: pvp / pvp_solo / rank_solo / pve ...）

说明：外层以 spa_id 为 key；statistics 下按模式给出 battles_count / wins / exp / frags 等。
与 WG 经典 API 的字段名不同，这里统一转成 ApeRadar 内部用的 [wins, battles]。
"""
import json, os, time, urllib.request, urllib.parse, threading

HOST = 'https://vortex.wowsgame.cn'
UA = 'ApeRadar-CN/1.0'
MODES = ('pvp', 'pvp_solo', 'pvp_div2', 'pvp_div3', 'rank_solo', 'rank_div2', 'rank_div3',
         'clan', 'club', 'pve', 'rating_solo', 'rating_div')
_lock = threading.Lock()


def _get(path, tries=3, timeout=30):
    url = HOST + path
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.load(r)
            if d.get('status') == 'ok':
                return d.get('data')
            last = d.get('error') or d.get('status')
        except Exception as e:
            last = repr(e)
        time.sleep(0.8 * (i + 1))
    return None


def search(name):
    """精确搜索昵称 -> list[{spa_id,name,hidden,statistics}]"""
    if not name:
        return []
    d = _get('/api/accounts/search/%s/' % urllib.parse.quote(name, safe=''))
    return d if isinstance(d, list) else []


def find(name):
    """按昵称取单个账号（精确匹配，大小写不敏感兜底）"""
    for a in search(name):
        if a.get('name') == name:
            return a
    hits = search(name)
    return hits[0] if hits else None


def account(account_id):
    d = _get('/api/accounts/%s/' % account_id)
    if isinstance(d, dict):
        return d.get(str(account_id)) or (list(d.values())[0] if d else None)
    return None


def ships(account_id, mode='pvp'):
    d = _get('/api/accounts/%s/ships/%s/' % (account_id, mode))
    if isinstance(d, dict):
        return d.get(str(account_id)) or (list(d.values())[0] if d else None)
    return None


def wr_of(acc):
    """账号对象 -> (wins, battles)，取自 pvp 模式；隐藏/无数据返回 (0, 0)"""
    if not acc:
        return (0, 0)
    st = (acc.get('statistics') or {})
    pvp = st.get('pvp') or {}
    b = pvp.get('battles_count') or 0
    w = pvp.get('wins') or 0
    return (int(w), int(b))


def name_wr(name):
    """昵称 -> [wins, battles]（ApeRadar 内部格式）"""
    a = find(name)
    w, b = wr_of(a)
    return [w, b]


def _main():
    import sys
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == 'search':
        print(json.dumps(search(sys.argv[2]), ensure_ascii=False, indent=1))
    elif cmd == 'account':
        a = account(sys.argv[2])
        print(json.dumps({k: v for k, v in (a or {}).items() if k != 'statistics'}, ensure_ascii=False, indent=1))
        st = (a or {}).get('statistics') or {}
        for m in MODES:
            if st.get(m):
                print('  %-12s %s' % (m, json.dumps({k: st[m].get(k) for k in ('battles_count', 'wins', 'exp', 'frags')}, ensure_ascii=False)))
    elif cmd == 'ships':
        s = ships(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 'pvp')
        st = (s or {}).get('statistics') or {}
        print('ships', len(st))
        for sid, v in list(st.items())[:10]:
            p = v.get('pvp') or {}
            print(' ', sid, p.get('battles_count'), p.get('wins'), p.get('exp'))
    elif cmd == 'wr':
        print(json.dumps({n: name_wr(n) for n in sys.argv[2:]}, ensure_ascii=False))


if __name__ == '__main__':
    _main()
