# ApeRadarLog - for ApeRadar-Web.html
#  1) battles.jsonl: each battle result (events.onBattleStatsReceived), as before
#  2) live.json: the state of the battle in progress, written once a second:
#     damage dealt / received by every player (events.onReceiveDamagesOnShip: all damage types, fires and floods included),
#     my hits by ammo type (events.onReceiveShellInfo), my ribbons, my health / fire / flooding,
#     the last known health of every ship that has been seen (battle.getAllShips), and who is still alive.
#  Only what the game shows the player anyway. Read-only: the mod changes nothing in the battle.
API_VERSION = 'API_v1.0'
MOD_NAME = 'ApeRadarLog'

try:
	import utils, events, battle, callbacks
except:
	pass

try:
	import time as _time
except:
	_time = None

KEEP = 400
LOG = 'battles.jsonl'
LIVE = 'live.json'
SKIP_ME = ('ribbons', 'achievements', 'interactions')
QLOG = 'queue.jsonl'   # UI event names with time (no data) + battle shown: to measure the matchmaking wait
QKEEP = 3000


def _now():
	return _time.time() if _time else None


def _log(msg):
	try:
		utils.logInfo('[ApeRadarLog] ' + msg)
	except:
		pass


def _w(name, data):
	"""写 mod 目录（只写本地，不再镜像）"""
	try:
		with open(name, 'wb') as f:
			f.write(data)
	except Exception as e:
		_log('write ' + str(name) + ' ' + repr(e))


def _safe(o, d=0):
	if d > 5:
		return None
	if isinstance(o, dict):
		out = {}
		for k, v in o.items():
			out[str(k)] = _safe(v, d + 1)
		return out
	if isinstance(o, (list, tuple)):
		return [_safe(v, d + 1) for v in o[:64]]
	if o is None or isinstance(o, (bool, int, long, float)):
		return o
	if isinstance(o, basestring):
		return o
	return repr(o)


def _g(o, name, default=None):
	try:
		v = getattr(o, name)
		return v() if callable(v) and name in ('isAlive',) else v
	except:
		return default


class Live(object):
	def __init__(self):
		self.tick = None
		self.reset()

	def reset(self):
		self.start = _now()
		self.ended = None
		self.me = None          # my player id
		self.myVeh = None       # my vehicle (entity) id
		self.myTeam = None
		self.pl = {}            # player id -> [name, team, vehicle id, ship type id, alive]
		self.veh = {}           # vehicle id -> player id
		self.dmg = {}           # attacker pid -> {victim pid: damage}
		self.ammoOut = {}       # ammo type -> [damage, hits]   (my shells and torpedoes)
		self.ammoIn = {}
		self.rib = {}           # ribbon id -> count
		self.shotOut = {}       # victim pid -> damage of my shells / torpedoes (shell events)
		self.shotIn = {}        # attacker pid -> damage of its shells / torpedoes to me
		self.oth = {'out': {}, 'in': {}}   # pid -> {'fire': x, 'flood': x, 'other': x}: damage without a shell event, by the state of the damaged ship
		self.snaps = []         # last few seconds: (my dealt per victim, received per attacker, burning / flooding flags) for the delayed sorting
		self.hp = {}            # player id -> [health, max health, time seen]
		self.mine = {}          # my health, max, burning, flooding
		self.ok = True

	# ---------- players ----------
	def players(self):
		try:
			P = battle.getPlayersInfo() or {}
		except:
			return
		for pid, p in P.items():
			si = _g(p, 'shipInfo')
			row = self.pl.get(pid) or [None, None, None, None, True]
			row[0] = _g(p, 'name', row[0])
			row[1] = _g(p, 'teamId', row[1])
			row[2] = _g(p, 'shipId', row[2])
			row[3] = _g(si, 'id', row[3]) if si is not None else row[3]
			a = _g(p, 'isAlive', None)
			if a is not None:
				row[4] = bool(a)
			self.pl[pid] = row
			if row[2] is not None:
				self.veh[row[2]] = pid
		try:
			s = battle.getSelfPlayerInfo()
			self.me = _g(s, 'id', self.me)
			self.myVeh = _g(s, 'shipId', self.myVeh)
			self.myTeam = _g(s, 'teamId', self.myTeam)
		except:
			pass

	def pid(self, vehicleId):
		if vehicleId in self.veh:
			return self.veh[vehicleId]
		try:
			p = battle.getPlayerByVehicleId(vehicleId)
			if p is not None:
				pid = _g(p, 'id')
				self.veh[vehicleId] = pid
				if pid not in self.pl:
					self.players()
				return pid
		except:
			pass
		return None

	# ---------- events ----------
	def on_damages(self, victimId, damages):
		try:
			v = self.pid(victimId)
			if v is None:
				return
			for d in damages or []:
				try:
					x = float(d['damage'])
					a = self.pid(d['vehicleID'])
				except:
					continue
				if x <= 0 or a is None:
					continue
				t = self.dmg.setdefault(a, {})
				t[v] = t.get(v, 0) + x
		except Exception as e:
			_log('damages ' + repr(e))

	def on_shell(self, victimId, shooterId, ammoId, matId, shotId, booleans, damage, *rest):
		try:
			if damage is None or damage < 1:
				return
			if self.myVeh is None:
				self.players()
			kind = '?'
			try:
				ap = battle.getAmmoParams(ammoId)
				kind = _g(ap, 'planeAmmoType') or _g(ap, 'ammoType') or '?'
			except:
				pass
			box = self.ammoIn if victimId == self.myVeh else self.ammoOut if shooterId == self.myVeh else None
			if box is None:
				return
			if box is self.ammoOut:
				v = self.pid(victimId)
				if v is not None:
					self.shotOut[v] = self.shotOut.get(v, 0) + damage
			else:
				a = self.pid(shooterId)
				if a is not None:
					self.shotIn[a] = self.shotIn.get(a, 0) + damage
			c = box.setdefault(str(kind), [0, 0])
			c[0] += damage
			c[1] += 1
		except Exception as e:
			_log('shell ' + repr(e))

	def on_ribbon(self, *args, **kw):
		try:
			k = str(args[0]) if args else '?'
			self.rib[k] = self.rib.get(k, 0) + 1
		except:
			pass

	# ---------- once a second ----------
	def ships(self):
		t = _now()
		try:
			S = battle.getAllShips() or []
		except:
			S = []
		for s in S:
			try:
				name = _g(s, 'playerName')
				pid = None
				for k, row in self.pl.items():
					if row[0] == name:
						pid = k
						break
				if pid is None:
					continue
				h = s.getHealthData()
				self.hp[pid] = [_g(h, 'health'), _g(h, 'maxHealth'), t]
				a = s.isAlive()
				if a is not None:
					self.pl[pid][4] = bool(a)
			except:
				pass
		try:
			m = battle.getSelfPlayerShip()
			h = m.getHealthData()
			self.mine = {'hp': _g(h, 'health'), 'max': _g(h, 'maxHealth'), 'regen': _g(h, 'regenerationHealth'),
						 'burn': bool(battle.isVehicleBurning(self.myVeh)) if self.myVeh is not None else None,
						 'flood': bool(battle.isVehicleFlooding(self.myVeh)) if self.myVeh is not None else None}
		except:
			pass

	# damage that came without a shell event (fire, flooding, planes, ramming...), sorted by the state of the damaged ship.
	# Done two seconds late, so the shell events of that moment have surely arrived.
	def _flags(self, pid):
		try:
			veh = self.pl[pid][2]
			return (bool(battle.isVehicleBurning(veh)), bool(battle.isVehicleFlooding(veh)))
		except:
			return (False, False)

	def sort_other(self, final=False):
		try:
			me = self.me
			if me is None:
				return
			outT = dict(self.dmg.get(me, {}))
			inT = dict((a, t.get(me, 0)) for a, t in self.dmg.items() if t.get(me, 0) > 0)
			fl = dict((v, self._flags(v)) for v in outT)
			fl[me] = self._flags(me)
			self.snaps.append((outT, inT, fl))
			self.snaps = self.snaps[-3:]
			S = self.snaps[-1] if final else (self.snaps[0] if len(self.snaps) >= 3 else None)
			if S is None:
				return
			o, i, f = S
			for side, tot, shot in (('out', o, self.shotOut), ('in', i, self.shotIn)):
				for k, x in tot.items():
					box = self.oth[side].setdefault(k, {})
					rest = x - shot.get(k, 0) - sum(box.values())
					if rest > 1:
						b, w = f.get(k if side == 'out' else me, (False, False))
						key = 'fire' if b else 'flood' if w else 'other'
						box[key] = box.get(key, 0) + rest
		except Exception as e:
			_log('other ' + repr(e))

	def write(self, *args, **kw):
		try:
			self.players()
			self.ships()
			self.sort_other(final=self.ended is not None)
			out = {
				'v': 2, 't': _now(), 'start': self.start, 'ended': self.ended,
				'me': self.me, 'team': self.myTeam, 'mine': self.mine,
				'pl': dict((str(k), v) for k, v in self.pl.items()),
				'dmg': dict((str(a), dict((str(v), int(x)) for v, x in t.items())) for a, t in self.dmg.items()),
				'out': dict((k, [int(v[0]), v[1]]) for k, v in self.ammoOut.items()),
				'in': dict((k, [int(v[0]), v[1]]) for k, v in self.ammoIn.items()),
				'rib': self.rib,
				'oth': dict((side, dict((str(k), dict((kk, int(vv)) for kk, vv in b.items())) for k, b in t.items())) for side, t in self.oth.items()),
				'hp': dict((str(k), v) for k, v in self.hp.items()),
			}
			_w(LIVE, utils.jsonEncode(out))
		except Exception as e:
			if self.ok:
				_log('live ' + repr(e))
				self.ok = False

	def begin(self, *args, **kw):
		self.stop()
		self.reset()
		self.players()
		try:
			self.tick = callbacks.callback(1.0, self.write)
		except Exception as e:
			_log('callback ' + repr(e))

	def finish(self, *args, **kw):
		self.ended = _now()
		self.write()
		self.stop()

	def stop(self):
		try:
			if self.tick is not None:
				callbacks.cancel(self.tick)
		except:
			pass
		self.tick = None


class ApeRadarLog:
	def __init__(self):
		self.live = Live()
		self.q = []
		for name, fn in (('onSFMEvent', self.on_sfm), ('onBattleShown', self.on_shown)):
			try:
				getattr(events, name)(fn)
			except Exception as e:
				_log('subscribe %s %r' % (name, e))
		events.onBattleStatsReceived(self.on_result)
		for name, fn in (('onBattleShown', self.live.begin), ('onBattleEnd', self.live.finish), ('onBattleQuit', self.live.finish),
						 ('onReceiveDamagesOnShip', self.live.on_damages), ('onReceiveShellInfo', self.live.on_shell), ('onGotRibbon', self.live.on_ribbon)):
			try:
				getattr(events, name)(fn)
			except Exception as e:
				_log('subscribe %s %r' % (name, e))

	def qlog(self, kind, name):
		try:
			self.q.append(utils.jsonEncode({'t': _now(), 'k': kind, 'e': str(name)[:80]}))
			if len(self.q) >= 20 or kind == 'shown':
				old = []
				if utils.isPathExists(utils.getModDir() + '/' + QLOG):
					with open(QLOG, 'rb') as f:
						old = [x for x in f.read().split('\n') if x.strip()]
				old = (old + self.q)[-QKEEP:]
				self.q = []
				_w(QLOG, '\n'.join(old) + '\n')
		except Exception as e:
			_log('qlog ' + repr(e))

	def on_sfm(self, name, *args, **kw):
		self.qlog('sfm', name)

	def on_shown(self, *args, **kw):
		self.qlog('shown', 'battle')

	def on_result(self, res):
		try:
			me = res.get('me') or {}
			common = res.get('common') or {}
			rec = {
				'v': 1,
				't': _now(),
				'battle_type': common.get('battle_type'),
				'ship_id': me.get('vehicle_type_id'),
				'team_id': me.get('team_id'),
				'winner_team_id': common.get('winner_team_id'),
				'damage': me.get('damage_sum'),
				'kills': me.get('ships_killed'),
				'life_time_sec': me.get('life_time_sec'),
				'common': _safe(common),
				'me': _safe(dict((k, v) for k, v in me.items() if k not in SKIP_ME)),
			}
			line = utils.jsonEncode(rec)
			old = []
			if utils.isPathExists(utils.getModDir() + '/' + LOG):
				with open(LOG, 'rb') as f:
					old = [x for x in f.read().split('\n') if x.strip()]
			old = old[-(KEEP - 1):] + [line]
			_w(LOG, '\n'.join(old) + '\n')
			# full dump of the latest result, for field discovery
			_w('last_result.json', utils.jsonEncode(_safe(res)))
		except Exception as e:
			_log(repr(e))


ape_radar_log = ApeRadarLog()
