"""ApeRadar-CN 本地 API 代理：把 360 Vortex 翻译成 WG 经典 API 的 JSON 形状。

优化版：
- 昵称搜索的响应里已经带 statistics，直接缓存，account/info 不再二次请求
- 多账号/多舰船请求用线程池并发
- 结果落盘到 data/cn_cache.json，重启后仍有效
- 补充页面会顺带调用的端点，返回空数据而不是报错
"""
import json, os, sys, threading, urllib.parse, urllib.request, time, datetime
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HOST = 'https://vortex.wowsgame.cn'
UA = 'ApeRadar-CN-proxy/1.1'
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
BASE = os.path.dirname(os.path.abspath(__file__))
CACHE_P = os.path.join(BASE, '..', 'data', 'cn_cache.json')
LOG_P = os.path.join(BASE, '..', 'data', 'cn_proxy.log')
RUNTIME = os.path.join(BASE, '..', '..', '游戏运行时数据')

_pool = ThreadPoolExecutor(max_workers=32)
_lock = threading.Lock()
_cache = {}        # path -> {'t': ts, 'd': data}
_pending = set()
_saves = [0]


def _load():
    try:
        _cache.update(json.load(open(CACHE_P, encoding='utf-8')))
    except Exception:
        pass


def _save(force=False):
    with _lock:
        _saves[0] += 1
        if not force and _saves[0] % 20:
            return
    try:
        tmp = CACHE_P + '.tmp'
        json.dump(_cache, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(tmp, CACHE_P)
    except Exception:
        pass


def _log(msg):
    try:
        with open(LOG_P, 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%H:%M:%S'), msg))
    except Exception:
        pass


def vget(path, ttl=6 * 3600):
    """Vortex GET，带缓存；返回 data 或 None"""
    c = _cache.get(path)
    if c and time.time() - c.get('t', 0) < ttl:
        return c.get('d')
    out, err = None, None
    for i in range(4):
        try:
            req = urllib.request.Request(HOST + path, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.load(r)
            if d.get('status') == 'ok':
                out = d.get('data')
                break
            err = d.get('error')
        except Exception as e:
            err = repr(e)[:120]
        time.sleep(0.4 * (i + 1))
    if out is not None:
        _cache[path] = {'t': time.time(), 'd': out}
        _save()
    else:
        _log('fail %s %s' % (path, err))
    return out


def _stat_from_search(a):
    """search 响应里的 statistics 直接转成账号统计"""
    st = (a or {}).get('statistics') or {}
    pvp = st.get('pvp') or {}
    if not pvp:
        return None
    return {'name': a.get('name'), 'statistics': st,
            'visibility_settings': bool(a.get('hidden'))}


def search(name):
    path = '/api/accounts/search/%s/' % urllib.parse.quote(name, safe='')
    d = vget(path, ttl=24 * 3600)
    return d if isinstance(d, list) else []


def search_many(names):
    """并发搜索昵称，返回 {name: account_dict}"""
    out = {}
    futs = {n: _pool.submit(search, n) for n in names}
    for n, f in futs.items():
        try:
            hits = f.result()
        except Exception:
            hits = []
        for a in hits:
            if a.get('name') == n:
                out[n] = a
                break
        else:
            if hits:
                out[n] = hits[0]
    return out


def account_data(aid):
    """账号统计：优先用搜索缓存，其次查详情"""
    v = None
    for k in list(_cache.keys()):
        if k.startswith('/api/accounts/search/'):
            d = _cache[k].get('d') or []
            for a in d:
                if str(a.get('spa_id')) == str(aid):
                    v = _stat_from_search(a) or v
                    break
    if v is None:
        d = vget('/api/accounts/%s/' % aid, ttl=3 * 3600)
        v = (d or {}).get(str(aid)) if isinstance(d, dict) else None
    if not v:
        return None
    st = v.get('statistics') or {}
    pvp = st.get('pvp') or {}
    if 'survived' not in pvp:
        # 搜索接口返回的统计是精简版，补一次账号详情
        d2 = vget('/api/accounts/%s/' % aid, ttl=3 * 3600)
        v2 = (d2 or {}).get(str(aid)) if isinstance(d2, dict) else None
        if v2:
            v = v2
            st = v.get('statistics') or {}
            pvp = st.get('pvp') or {}
    return {
        'account_id': int(aid),
        'nickname': v.get('name'),
        'hidden_profile': bool(v.get('visibility_settings')) and not pvp,
        'created_at': v.get('created_at'),
        'last_battle_time': v.get('last_battle_time'),
        'leveling_tier': v.get('leveling_tier'),
        'statistics': {'pvp': {'battles': pvp.get('battles_count') or 0,
                               'wins': pvp.get('wins') or 0,
                               'losses': pvp.get('losses') or 0,
                               'draws': pvp.get('draws') or 0,
                               'damage_dealt': pvp.get('damage_dealt') or 0,
                               'frags': pvp.get('frags') or 0,
                               'xp': pvp.get('exp') or 0,
                               'survived_battles': pvp.get('survived') or 0,
                               'ships_spotted': pvp.get('ships_spotted') or 0,
                               'damage_scouting': pvp.get('scouting_damage') or 0,
                               'planes_killed': pvp.get('planes_killed') or 0,
                               'max_damage_dealt': pvp.get('max_damage_dealt') or 0,
                               'max_damage_dealt_ship_id': pvp.get('max_damage_dealt_vehicle'),
                               'max_frags_battle': pvp.get('max_frags') or 0,
                               'max_frags_ship_id': pvp.get('max_frags_vehicle'),
                               'max_xp': pvp.get('max_exp') or 0,
                               'max_xp_ship_id': pvp.get('max_exp_vehicle'),
                               'max_planes_killed': pvp.get('max_planes_killed') or 0,
                               'max_planes_killed_ship_id': pvp.get('max_planes_killed_vehicle'),
                               'max_ships_spotted': pvp.get('max_ships_spotted') or 0,
                               'max_ships_spotted_ship_id': pvp.get('max_ships_spotted_vehicle'),
                               'max_damage_scouting': pvp.get('max_scouting_damage') or 0,
                               'max_scouting_damage_ship_id': pvp.get('max_scouting_damage_vehicle'),
                               'max_total_agro': pvp.get('max_total_agro') or 0,
                               'max_total_agro_ship_id': pvp.get('max_total_agro_vehicle')}},
    }


def ships_data(aid, mode='pvp'):
    d = vget('/api/accounts/%s/ships/%s/' % (aid, mode), ttl=3 * 3600)
    v = (d or {}).get(str(aid)) if isinstance(d, dict) else None
    if not v:
        return []
    out = []
    for sid, s in (v.get('statistics') or {}).items():
        p = s.get(mode) or s.get('pvp') or {}
        if not p:
            continue
        row = dict(p)
        row.update({'battles': p.get('battles_count') or 0, 'wins': p.get('wins') or 0,
                    'damage_dealt': p.get('damage_dealt') or 0, 'frags': p.get('frags') or 0,
                    'survived_battles': p.get('survived') or 0, 'xp': p.get('exp') or 0,
                    'max_damage_dealt': p.get('max_damage_dealt') or 0,
                    'max_frags': p.get('max_frags') or 0, 'max_xp': p.get('max_exp') or 0})
        out.append({'ship_id': int(sid), mode: row})
    return out


def _epoch(x):
    """ISO 字符串 / 数值 -> unix 秒；无效返回 None"""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return int(x)
    try:
        return int(datetime.datetime.fromisoformat(str(x).replace('Z', '+00:00')).timestamp())
    except Exception:
        return None


def clan_data(aid):
    """军团关系 -> WG clans/accountinfo 形状"""
    d = vget('/api/accounts/%s/clans/' % aid, ttl=6 * 3600)
    if not isinstance(d, dict) or not d.get('clan'):
        return {'clan': None}
    c = d['clan']
    return {'clan': {'tag': c.get('tag'), 'name': c.get('name'), 'color': c.get('color'),
                     'members_count': c.get('members_count'), 'clan_id': d.get('clan_id')},
            'joined_at': _epoch(d.get('joined_at')), 'role': d.get('role')}


def ach_data(aid):
    """成就 -> WG account/achievements 形状（battle 字典）"""
    d = vget('/api/accounts/%s/achievements/' % aid, ttl=6 * 3600)
    v = (d or {}).get(str(aid)) if isinstance(d, dict) else None
    if not v:
        return None
    st = (v.get('statistics') or {}).get('achievements') or {}
    battle = {}
    for k, x in st.items():
        battle[str(k)] = {'count': x.get('count') or 0,
                          'last_time': x.get('last_time'),
                          'ship_id': x.get('ship_id')}
    return {'name': v.get('name'), 'created_at': v.get('created_at'), 'battle': battle}


def current_player():
    """从 ApeRadarLog 镜像的运行时数据里读当前登录玩家，再回查账号 ID"""
    for fn in ('last_result.json', 'battles.jsonl'):
        p = os.path.join(RUNTIME, fn)
        if not os.path.exists(p):
            continue
        try:
            if fn.endswith('.jsonl'):
                lines = [l for l in open(p, encoding='utf-8').read().splitlines() if l.strip()]
                d = json.loads(lines[-1]) if lines else {}
            else:
                d = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        nm = ((d.get('me') or {}).get('name') or '').strip()
        if not nm:
            continue
        if nm.startswith('[') and ']' in nm:
            nm = nm.split(']', 1)[1].strip()
        for a in search(nm):
            if a.get('name') == nm:
                return {'account_id': a.get('spa_id'), 'nickname': nm}
    return None


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _j(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(b)
        self.close_connection = True

    def _ok(self, data, meta=None):
        self._j({'status': 'ok', 'data': data, 'meta': meta or {}})

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET,OPTIONS')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        p = u.path

        def one(k, d=''):
            return (q.get(k) or [d])[0]

        try:
            if p == '/wows/account/list/':
                names = [n.strip() for n in one('search').split(',') if n.strip()][:100]
                t0 = time.time()
                found = search_many(names)
                res = [{'account_id': a.get('spa_id'), 'nickname': a.get('name'),
                        'hidden_profile': bool(a.get('hidden'))} for a in found.values()]
                _log('list %d names -> %d in %.1fs' % (len(names), len(res), time.time() - t0))
                return self._ok(res, {'count': len(res)})

            if p == '/wows/account/info/':
                ids = [x.strip() for x in one('account_id').split(',') if x.strip()][:100]
                t0 = time.time()
                futs = {aid: _pool.submit(account_data, aid) for aid in ids}
                data = {}
                for aid, f in futs.items():
                    try:
                        o = f.result()
                    except Exception:
                        o = None
                    if o:
                        data[str(aid)] = o
                _log('info %d ids -> %d in %.1fs' % (len(ids), len(data), time.time() - t0))
                return self._ok(data, {'count': len(data)})

            if p == '/wows/ships/stats/':
                ids = [x.strip() for x in one('account_id').split(',') if x.strip()][:12]
                mode = one('mode', 'pvp') or 'pvp'
                futs = {aid: _pool.submit(ships_data, aid, mode) for aid in ids}
                data = {}
                for aid, f in futs.items():
                    try:
                        data[str(aid)] = f.result()
                    except Exception:
                        data[str(aid)] = []
                return self._ok(data, {'count': len(data)})

            if p == '/wows/clans/accountinfo/':
                ids = [x.strip() for x in one('account_id').split(',') if x.strip()][:100]
                futs = {aid: _pool.submit(clan_data, aid) for aid in ids}
                data = {}
                for aid, f in futs.items():
                    try:
                        data[str(aid)] = f.result()
                    except Exception:
                        data[str(aid)] = {'clan': None}
                return self._ok(data, {'count': len(data)})

            if p == '/wows/account/achievements/':
                ids = [x.strip() for x in one('account_id').split(',') if x.strip()][:20]
                futs = {aid: _pool.submit(ach_data, aid) for aid in ids}
                data = {}
                for aid, f in futs.items():
                    try:
                        o = f.result()
                    except Exception:
                        o = None
                    if o:
                        data[str(aid)] = o
                return self._ok(data, {'count': len(data)})

            if p == '/wows/account/me/':
                me = current_player()
                return self._ok(me or {}, {'found': bool(me)})

            if p == '/wows/seasons/accountinfo/':
                return self._ok({})

            if p == '/wows/clans/seasonstats/':
                return self._ok({})

            if p == '/wows/ships/badges/':
                return self._ok({})

            if p == '/wows/encyclopedia/achievements/':
                return self._ok({})

            if p == '/wows/encyclopedia/consumables/':
                return self._ok({})

            if p == '/wows/encyclopedia/ships/':
                return self._ok({}, {'page': 1, 'page_total': 1, 'limit': 0, 'count': 0})

            if p == '/wows/encyclopedia/info/':
                return self._ok({'game_version': '15.11.0.0'})

            if p in ('/', '/health'):
                return self._ok({'ok': True, 'host': HOST, 'port': PORT,
                                 'cache': len(_cache)})

            # 其余端点（clans / seasons / achievements / badges）返回空表，避免页面抛错
            _log('empty %s' % p)
            return self._ok({})
        except Exception as e:
            _log('error %s %s' % (p, repr(e)[:160]))
            self._j({'status': 'error', 'error': {'message': repr(e)[:200]}}, 200)


if __name__ == '__main__':
    _load()
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    srv.daemon_threads = True
    print('ApeRadar-CN proxy v1.1 on http://127.0.0.1:%d/  cache=%d' % (PORT, len(_cache)), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _save(True)
