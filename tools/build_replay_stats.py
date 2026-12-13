import json,os,sys,math,collections,datetime,statistics as S
H=os.path.join(sys.argv[1],'') if len(sys.argv)>1 else os.path.expanduser('~/mnt/ApeRadar/')
N=json.load(open(H+'tools/work/ship_names_en.json'));CL={int(k):int(v) for k,v in json.load(open(H+'tools/work/clones.json')).items()}
CH=json.load(open(H+'data/ship_changes.json'))['ships']
rows=collections.defaultdict(list);nb=0;d0=d1=None;vfirst={}
mate=collections.Counter()
def _me():   # my account id: APE_ACCOUNT_ID, else the id present in the most random-battle replays
    if os.environ.get('APE_ACCOUNT_ID'): return os.environ['APE_ACCOUNT_ID']
    c=collections.Counter()
    for l in open(H+'data/replay_cache.jsonl',encoding='utf-8'):
        try: r=json.loads(l)
        except Exception: continue
        if r.get('type')=='pvp' and r.get('pl'): c.update(r['pl'].keys())
    return c.most_common(1)[0][0] if c else ''
ME=_me()
for l in open(H+'data/replay_cache.jsonl',encoding='utf-8'):
    try: r=json.loads(l)
    except Exception: continue
    pl=r.get('pl')
    if not pl or r.get('type')!='pvp' or len(pl)<16 or ME not in pl: continue
    for a,p in pl.items():
        if p.get('t')==pl[ME].get('t'): mate[a]+=1
OUT={a for a,c in mate.items() if c>=100}|{ME}
for l in open(H+'data/replay_cache.jsonl',encoding='utf-8'):
    try: r=json.loads(l)
    except Exception: continue
    pl=r.get('pl')
    if not pl or r.get('type')!='pvp' or len(pl)<16: continue
    try: dt=datetime.datetime.strptime(r['dateTime'],'%d.%m.%Y %H:%M:%S');v=[int(x) for x in r['ver'].split(',')[:3]]
    except Exception: continue
    ver=(0,v[1],v[2]) if v[0]==0 else (v[0],v[1],0);day=dt.date().toordinal();nb+=1
    ty=[(N.get(str(CL.get(p.get('s'),p.get('s')))) or [0,0,''])[2] for p in pl.values()]   # battle make-up: carriers, submarines, destroyers present
    fl=(int('AirCarrier' in ty),int('Submarine' in ty),int('Destroyer' in ty))
    tiers=[(N.get(str(CL.get(p.get('s'),p.get('s')))) or [0,0,''])[1] for p in pl.values()];tiers=[t for t in tiers if t];tmax=max(tiers) if tiers else 0;tmin=min(tiers) if tiers else 0
    d0=day if d0 is None else min(d0,day);d1=day if d1 is None else max(d1,day);vfirst[ver]=min(vfirst.get(ver,day),day)
    for a_,p in pl.items():
        if a_ in OUT: continue
        s=p.get('s');rx=p.get('rx')
        if not s or not rx or p.get('d') is None: continue
        s=CL.get(s,s)
        if str(s) not in N: continue
        t_=N[str(s)][1];pos=0 if tmax==tmin else 1 if t_==tmax else 3 if t_==tmin else 2   # my tier position: 0 one tier, 1 top, 2 middle, 3 bottom
        rows[s].append((day,ver,p['d'],rx,p.get('k') or 0,1 if p.get('x',0)>rx*1.2 else 0,1 if (p.get('hp') or 0)>0 else 0)+fl+(pos,))
tot=sum(len(v) for v in rows.values());iso=lambda o:datetime.date.fromordinal(o).isoformat()
print('battles',nb,'rows',tot,'ships',len(rows),'span',iso(d0),iso(d1),'versions',sorted(vfirst)[:3],'...',sorted(vfirst)[-3:],len(vfirst))
def cv(x): m=sum(x)/len(x); return (S.pstdev(x)/m if m>0 else None)
def q(x,p): x=sorted(x); return x[min(len(x)-1,int(p*len(x)))]
def mkvol(rows):
    vol={};grp=collections.defaultdict(list)
    for s,v in rows.items():
        if len(v)<100: continue
        xs=[r[3] for r in v];ds=[r[2] for r in v];a=[len(v),round(cv(ds),3),round(cv(xs),3),q(xs,.1),q(xs,.5),q(xs,.9),round(sum(1 for x in xs if x<.5*q(xs,.5))/len(xs)*100,1)]
        vol[s]=a;grp[tuple(N[str(s)][1:])].append(a[2])
    for s,a in vol.items():
        g=grp[tuple(N[str(s)][1:])];a.append(round((a[2]/S.median(g)-1)*100,1) if len(g)>=3 else None)   # XP spread against the class, %
    return vol
vol=mkvol(rows)
# balance changes: battles on versions before the update against battles from that update on, each within 150 days
def vt(s):
    p=[int(x) for x in s.split('.')]; return (0,p[1],p[2] if len(p)>2 else 0) if p[0]==0 else (p[0],p[1],0)
cls=collections.defaultdict(list)
for s,v in rows.items():
    for r in v: cls[tuple(N[str(s)][1:])].append((r[0],r[1]))
chg={};WIN=150
def agg(v): n=len(v); return [n,round(sum(r[5] for r in v)/n*100,1),round(sum(r[2] for r in v)/n),round(sum(r[3] for r in v)/n),round(sum(r[4] for r in v)/n,2),round(sum(r[6] for r in v)/n*100,1),round(cv([r[3] for r in v]),3)]
for k,E in CH.items():
    s=int(k)
    if s not in rows: continue
    o={}
    for e in E:
        V=vt(e[0]);later=[d for vv,d in vfirst.items() if vv>=V]
        if not later or not any(vv<V for vv in vfirst): continue
        t=min(later);b=[r for r in rows[s] if r[1]<V and r[0]>=t-WIN];a=[r for r in rows[s] if r[1]>=V and r[0]<=t+WIN]
        if len(b)<30 or len(a)<30: continue
        c=cls[tuple(N[k][1:])];cb=sum(1 for d,vv in c if vv<V and d>=t-WIN);ca=sum(1 for d,vv in c if vv>=V and d<=t+WIN)
        o[e[0]]=[agg(b)+[round(len(b)/cb*100,2)],agg(a)+[round(len(a)/ca*100,2)],iso(t)]
    if o: chg[k]=o
def mkser(rows):
    # half-year series per ship: results, share in its tier and class, win rate, damage, bare XP
    half=lambda o:(lambda d:(d.year,0 if d.month<7 else 1))(datetime.date.fromordinal(o))
    PER=sorted({half(r[0]) for v in rows.values() for r in v});PI={h:i for i,h in enumerate(PER)}
    ctot=collections.defaultdict(lambda:[0]*len(PER));sb=collections.defaultdict(lambda:[[] for _ in PER])
    for s_,v in rows.items():
        g=tuple(N[str(s_)][1:])
        for r in v: i=PI[half(r[0])];ctot[g][i]+=1;sb[s_][i].append(r)
    ser={}
    def sd(x): return S.pstdev(x) if len(x)>1 else None
    for s_,v in rows.items():
        if len(v)<100: continue
        g=tuple(N[str(s_)][1:]);line=[];sh=[];xp=[]
        for i in range(len(PER)):
            b=sb[s_][i];c=ctot[g][i]
            if c<100: line.append(None);continue
            n=len(b);share=round(n/c*100,2)
            if n==0 and not sh: line.append(None);continue   # not in the game yet
            sh.append(share)
            if n>=30: m=round(sum(r[3] for r in b)/n);xp.append(m);line.append([n,share,round(sum(r[5] for r in b)/n*100,1),round(sum(r[2] for r in b)/n),m,round(cv([r[3] for r in b]),3)])
            else: line.append([n,share,None,None,None,None])
        allc=sum(ctot[g]);mx=sum(xp)/len(xp) if xp else 0
        ser[str(s_)]=[round(len(v)/allc*100,2),round(sd(sh),2) if len(sh)>=3 else None,round(sd(xp)/mx*100,1) if len(xp)>=3 else None,line]
    return ser,PER
ser,PER=mkser(rows)
# ROOM EFFECT: how each ship does by its tier position and by the battle make-up, against its own average
# [battles, XP% top, XP% bottom, top-bottom, top-bottom against the class median, WR top, WR bottom, XP% with-without CV, SS, DD, n top, n bottom]
room={};rg=collections.defaultdict(list)
def xm(v): return sum(r[3] for r in v)/len(v) if v else None
for s_,v in rows.items():
    if len(v)<150: continue
    m=xm(v);top=[r for r in v if r[10]==1];bot=[r for r in v if r[10]==3]
    if len(top)<30 or len(bot)<30 or not m: continue
    pc=lambda a:round((xm(a)/m-1)*100,1) if len(a)>=30 else None
    def dd(i):
        a=[r for r in v if r[i]==1];b=[r for r in v if r[i]==0]
        return round((xm(a)-xm(b))/m*100,1) if len(a)>=30 and len(b)>=30 else None
    tb=round((xm(top)-xm(bot))/m*100,1)
    room[str(s_)]=[len(v),pc(top),pc(bot),tb,None,round(sum(r[5] for r in top)/len(top)*100,1),round(sum(r[5] for r in bot)/len(bot)*100,1),dd(7),dd(8),dd(9),len(top),len(bot)]
    rg[tuple(N[str(s_)][1:])].append(tb)
for s_,a in room.items():
    g=rg[tuple(N[s_][1:])]
    if len(g)>=3: a[4]=round(a[3]-S.median(g),1)
# the same series and swing for battles with / without a carrier, a submarine, a destroyer (filters on the PATCH CHANGES page)
cond={}
for key,i,want in (('cv',7,1),('nocv',7,0),('ss',8,1),('noss',8,0),('dd',9,1),('nodd',9,0)):
    sub={s_:[r for r in v if r[i]==want] for s_,v in rows.items()}; sub={s_:v for s_,v in sub.items() if v}
    sr,pr_=mkser(sub);cond[key]={'ser':sr,'vol':{str(k):v for k,v in mkvol(sub).items()},'per':[f"{y} H{h+1}" for y,h in pr_],'rows':sum(len(v) for v in sub.values())}
json.dump({'out':len(OUT),'per':[f"{y} H{h+1}" for y,h in PER],'ser':ser,'at':datetime.date.today().isoformat(),'battles':nb,'rows':tot,'span':[iso(d0),iso(d1)],'win':WIN,'vol':{str(k):v for k,v in vol.items()},'chg':chg,'cond':cond,'room':room},open(H+'data/replay_stats.json','w'),separators=(',',':'))
print('vol ships',len(vol),'chg ships',len(chg),'chg entries',sum(len(v) for v in chg.values()),os.path.getsize(H+'data/replay_stats.json'))
nm=lambda s:N[str(s)][0]
for ty in ('Battleship','Cruiser','Destroyer'):
    t=sorted([(a[7],nm(s),a[0],a[2]) for s,a in vol.items() if N[str(s)][1]==10 and N[str(s)][2]==ty and a[7] is not None and a[0]>=300]);print(ty,len(t),'steady',t[:4],'swingy',t[-4:])
ex=[(nm(int(k)),v) for k,v in chg.items()][:3];print(ex)
