# Extract own damage + division from a .wowsreplay
import struct, zlib, json, io, pickle, sys, collections, os
from Crypto.Cipher import Blowfish
KEY=b'\x29\xB7\xC9\x09\x38\x3F\x84\x88\xFA\x98\xEC\x4E\x13\x19\x79\xFB'
class _O(object):
    def __init__(s,*a,**k): pass
    def __setstate__(s,st): pass
class U(pickle.Unpickler):
    def find_class(self,m,n): return _O
CAND=(-73,-74,-77,-112,-95,-96,-97,-99,-100,-134,-135)
def load(path):
    d=open(path,'rb').read()
    n=struct.unpack('<I',d[4:8])[0]; o=8; blocks=[]
    for _ in range(n):
        sz=struct.unpack('<I',d[o:o+4])[0]; blocks.append(d[o+4:o+4+sz]); o+=4+sz
    rest=d[o:]; bf=Blowfish.new(KEY,Blowfish.MODE_ECB)
    dec=bf.decrypt(rest[8:len(rest)-(len(rest)%8)])
    out=bytearray(); prev=0
    for i in range(0,len(dec),8):
        v=struct.unpack('<q',dec[i:i+8])[0]^prev; prev=v; out+=struct.pack('<q',v)
    return json.loads(blocks[0]), zlib.decompress(bytes(out))
def pickles(d):
    i=d.find(b'\x80\x02')
    while i>=0:
        try:
            f=io.BytesIO(d[i:]); yield U(f,encoding='latin1').load(); i=d.find(b'\x80\x02',i+max(f.tell(),1))
        except Exception: i=d.find(b'\x80\x02',i+1)
def is_player_list(o):
    return isinstance(o,list) and o and all(isinstance(x,list) and len(x)>20 and all(isinstance(y,tuple) and len(y)==2 for y in x) for x in o)
def analyze(path):
    h,b=load(path); o=0; dmg={}; recs={}; last=0; br=None; ents={}
    while o+12<=len(b):
        sz,t,c=struct.unpack('<IIf',b[o:o+12]); d=b[o+12:o+12+sz]; o+=12+sz
        last=max(last,c)
        if t==5 and len(d)>8:
            ents.setdefault(struct.unpack('<I',d[:4])[0], d)
        if t==34 and b'{' in d[:16]:
            try: br=json.loads(d[d.find(b'{'):].decode('utf-8','replace'))
            except Exception: br=None
            continue
        if b'\x80\x02' not in d: continue
        for ob in pickles(d):
            if isinstance(ob,dict) and ob and all(isinstance(k,tuple) and len(k)==2 for k in ob) and all(isinstance(v,list) and len(v)==2 for v in ob.values()):
                dmg.update(ob)
            elif is_player_list(ob):
                for x in ob:
                    r=dict(x); aid=r.get(0)
                    if isinstance(aid,int): recs.setdefault(aid,{}).update(r)
    me=h.get('playerName'); mine=None
    for r in recs.values():
        if me in r.values(): mine=r
    res={'file':os.path.basename(path),'dateTime':h.get('dateTime'),'map':h.get('mapName'),'ship':h.get('playerVehicle'),
         'type':h.get('matchGroup'),'ver':h.get('clientVersionFromExe'),'clock':round(last,1),'n':len(recs),
         'dmg':round(sum(v[1] for k,v in dmg.items() if k[1]==0)) if dmg else None}
    if mine:
        # prebattle id: int key K (and K+2) whose non-zero values are shared by 2-3 players on the roster
        rows=list(recs.values()); best=None
        for K in sorted(k for k in mine if isinstance(k,int)):
            rk=[r for r in rows if type(r.get(K)) is int]   # bots carry no prebattle fields
            if len(rk)<6 or mine.get(K) is None or type(mine.get(K)) is not int: continue
            vals=[r.get(K) for r in rk]
            if [r.get(K+2) for r in rk]!=vals: continue
            cnt=collections.Counter(v for v in vals if v)
            if all(2<=n<=3 and v>1e6 for v,n in cnt.items()) and len(cnt)<=12 and sum(1 for v in vals if v==0)>=len(vals)/3:
                best=K; break
        if best is not None:
            pv=mine.get(best); n=sum(1 for r in rows if pv and r.get(best)==pv)
            res['div']='SOLO' if not pv else {2:'DUO',3:'TRIO'}.get(n,'?'); res['divKey']=best
    if br:
        try:
            cl=br.get('commonList') or []; pp=(br.get('playersPublicInfo') or {}).get(str(br.get('accountDBID'))) or []
            pd=br.get('privateDataList') or []
            res['br']={'cl':cl[:12],'me':[x if isinstance(x,(int,float)) and not isinstance(x,bool) else None for x in pp[:40]]+[None]*0,
                       'me438':pp[438] if len(pp)>438 else None,'melen':len(pp),'pd0':pd[0] if pd else None,
                       'exp':pd[7][3] if len(pd)>7 and isinstance(pd[7],list) and len(pd[7])>3 else None,
                       'num':{i:x for i,x in enumerate(pp) if isinstance(x,int) and not isinstance(x,bool) and 1000<=x<=600000}}
        except Exception as e: res['brerr']=repr(e)
    if br:
        res['plv']=2
        try: res['pl']=players_detail(br, recs, ents, res.get('dmg'))
        except Exception as e: res['plerr']=repr(e)[:120]
    return res

DIDX={550:438,538:426,506:429,500:426,498:424,485:411,484:411,468:401}   # 468: clients 12.7-13.x (2023), damage verified against the damage events
def _skills(pkt, cid):
    i=pkt.find(struct.pack('<I',cid)+b'\x00')
    if i<0: return None
    j=i+5; n=pkt[j]; j+=1
    if not 1<=n<=10: return None
    arrs=[]
    for _ in range(n):
        L=pkt[j]; j+=1
        if L>40: return None
        arrs.append(list(pkt[j:j+L])); j+=L
    return arrs
def _config(cfg):
    """shipConfigDump -> (selected upgrades, exterior ids [signals, camo, ...])"""
    u=[struct.unpack('<I',cfg[i:i+4])[0] for i in range(0,len(cfg)-3,4)]
    def ext_at(p):
        try:
            n=u[p]
            if 0<=n<=40: return [x for x in u[p+1:p+1+n] if x]
        except Exception: pass
        return []
    # newer clients: m slots of [selected, count, option ids...]
    for k in range(4, min(len(u)-2, 60)):
        m=u[k]
        if not 1<=m<=8: continue
        p=k+1; sel=[]; ok=True
        for _ in range(m):
            if p+1>=len(u): ok=False; break
            sv,c=u[p],u[p+1]
            if not 1<=c<=8 or p+2+c>len(u): ok=False; break
            opts=u[p+2:p+2+c]
            if not all(o>1000000000 for o in opts) or (sv and sv not in opts): ok=False; break
            sel.append(sv); p+=2+c
        if ok and sel: return [x for x in sel if x], ext_at(p)
    # older clients: units, one u32, then m selected upgrade ids, then exteriors
    try:
        k=3+1+u[3]+1; m=u[k]
        if 1<=m<=8 and all(x==0 or x>1000000000 for x in u[k+1:k+1+m]): return [x for x in u[k+1:k+1+m] if x], ext_at(k+1+m)
    except Exception: pass
    return None, []
def _upgrades(cfg): return _config(cfg)[0]
def players_detail(br, recs, ents, pdmg=None):
    pub=br.get('playersPublicInfo') or {}
    out={}
    # locate the damage column from our own entry: base exp (privateDataList) sits 22 columns before damage
    pd=br.get('privateDataList') or []; mine=pub.get(str(br.get('accountDBID'))) or []
    myexp=pd[7][3] if len(pd)>7 and isinstance(pd[7],list) and len(pd[7])>3 else None
    D0=None; E0=None; base=DIDX.get(len(mine)) or (len(mine)-74)
    num=lambda x: isinstance(x,(int,float)) and not isinstance(x,bool)
    if pdmg and pdmg>0:
        c=[i for i in range(max(0,base-8),min(len(mine),base+8)) if num(mine[i]) and abs(mine[i]-pdmg)<=max(3,pdmg*0.03)]
        if c: D0=min(c,key=lambda i:(abs(mine[i]-pdmg),abs(i-base)))
    if myexp:
        c=[i for i in range(max(0,base-30),min(len(mine),base)) if num(mine[i]) and mine[i]==myexp]
        if c: E0=min(c,key=lambda i:abs(i-(base-22)))
    if D0 is None and E0 is not None and pdmg==0: D0=E0+22
    if D0 is None: D0=DIDX.get(len(mine))
    if E0 is None and D0 is not None: E0=D0-22
    for aid, pp in pub.items():
        L=len(pp); sh=L-len(mine); D=D0+sh if D0 is not None else None; E=E0+sh if E0 is not None else None
        if D is None: continue
        g=lambda i: pp[i] if 0<=i<L and isinstance(pp[i],(int,float)) and not isinstance(pp[i],bool) else None
        row={'n':pp[1],'s':g(7),'t':g(6),'d':g(D),'x':g(E),'rx':g(E-1),'k':g(32),'lt':g(22),'hp':g(20),'mhp':g(15),
             'pot':sum(v or 0 for v in (g(D-10),g(D-9),g(D-8))),'cap':g(D-12),'dist':g(23),'sp':g(26)}
        r=recs.get(int(aid))
        if r:
            ship=row['s']
            for v in r.values():
                if isinstance(v,str) and len(v)>40:
                    bb=v.encode('latin1')
                    if ship and bb[4:8]==struct.pack('<I',ship):
                        try: row['up'], row['fl'] = _config(bb)
                        except Exception: pass
            cid=next((v[0] for v in r.values() if isinstance(v,list) and len(v)==2 and type(v[0]) is int and isinstance(v[1],list)), None)
            pkt=next((ents[v] for v in r.values() if type(v) is int and v in ents), None)
            if cid and pkt:
                sk=_skills(pkt,cid)
                if sk: row['sk']=sk
        out[aid]=row
    return out
if __name__=='__main__':
    for p in sys.argv[1:]:
        try: print(json.dumps(analyze(p),ensure_ascii=False))
        except Exception as e: print(json.dumps({'file':os.path.basename(p),'err':repr(e)}))
