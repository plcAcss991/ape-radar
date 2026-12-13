"""Per battle: my team-mates of one class against the enemy players of the same class and tier (destroyers, submarines, carriers).
From data/replay_cache.jsonl (rosters with results) and data/player_wr.json (account win rates by name) -> data/matchup.js
window.APE_MATCHUP = {dateTime: {DD|SS|CV: [ally WR %, enemy WR %, ally seconds alive, enemy seconds alive, allies, enemies]}}
I am left out of my own side. Only tiers that both sides have are compared (all players of the class when no tier is shared)."""
import json,os,sys,collections
A=sys.argv[1] if len(sys.argv)>1 else '.'
N=json.load(open(os.path.join(A,'tools/work/ship_names_en_947.json')));C=json.load(open(os.path.join(A,'tools/work/clones.json')))
W=json.load(open(os.path.join(A,'data/player_wr.json')))
AB={'Destroyer':'DD','Submarine':'SS','AirCarrier':'CV'}
def info(s):
    v=N.get(str(s)) or N.get(str(C.get(str(s))))
    return (v[1],AB.get(v[2])) if v else (None,None)
def wr(n):
    v=W.get(n)
    return v[0]/v[1]*100 if v and v[1]>=100 else None
mean=lambda x:sum(x)/len(x) if x else None
out={};nb=0
for l in open(os.path.join(A,'data/replay_cache.jsonl'),encoding='utf-8'):
    try:r=json.loads(l)
    except Exception:continue
    pl=r.get('pl');me=(r.get('br') or {}).get('me')
    if not pl or not me or str(me[0]) not in pl:continue
    mt=pl[str(me[0])].get('t');G=collections.defaultdict(lambda:{0:[],1:[]})
    for a,p in pl.items():
        if a==str(me[0]):continue
        t,c=info(p.get('s'))
        if c:G[c][0 if p.get('t')==mt else 1].append((t,wr(p.get('n')),p.get('lt')))
    o={}
    for c,g in G.items():
        if not g[0] or not g[1]:continue
        ts={x[0] for x in g[0]}&{x[0] for x in g[1]};f=(lambda L:[x for x in L if x[0] in ts]) if ts else (lambda L:L)
        a,e=f(g[0]),f(g[1]);r1=lambda v,d=1:None if v is None else round(v,d)
        row=[r1(mean([x[1] for x in a if x[1] is not None])),r1(mean([x[1] for x in e if x[1] is not None])),r1(mean([x[2] for x in a if x[2] is not None]),0),r1(mean([x[2] for x in e if x[2] is not None]),0),len(a),len(e)]
        if (row[0] is not None and row[1] is not None) or (row[2] is not None and row[3] is not None):o[c]=row
    if o:out[r['dateTime']]=o;nb+=1
open(os.path.join(A,'data/matchup.js'),'w',encoding='utf-8').write('window.APE_MATCHUP='+json.dumps(out,separators=(',',':'))+';')
print('matchup battles',nb,'bytes',os.path.getsize(os.path.join(A,'data/matchup.js')),{c:sum(1 for v in out.values() if c in v) for c in ('DD','SS','CV')})
