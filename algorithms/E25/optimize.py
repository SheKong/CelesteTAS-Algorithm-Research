"""Event-aligned population search over a variable-length digital tape."""
from collections import defaultdict
from functools import lru_cache
from itertools import groupby,islice
from math import exp
import time

TICK = 170000
ORDER = "LRUDJKXCZVGSON"
PROTECT = frozenset("SON")


def runs(k):
    lo = 0
    for key,g in groupby(k):
        hi = lo+len(list(g))
        yield lo,hi,key
        lo = hi


@lru_cache(None)
def paint(key,track,on):
    return "".join(x for x in ORDER if x in on or x not in track and x in key)


def axis(key):
    return "R" if "R" in key else "L" if "L" in key else ""


def safe(keys):
    return all(PROTECT.isdisjoint(k) for k in keys)


def dist(f,h):
    if len(f)!=8 or len(h)!=8:
        return 1e5
    dx,dy = f[1]-h[1],f[2]-h[2]
    ux,uy = (f[3]-h[3])/60,(f[4]-h[4])/60
    return (abs(dx)+abs(dy)+.7*(abs(dx+3*ux)+abs(dy+3*uy))+
            1.7*(abs(ux)+abs(uy))+9*(f[5]!=h[5])+6*abs(f[6]-h[6])+2*(f[7]!=h[7]))


def simple(w):
    k = w.k
    for drop in (1,2,3,4,5,6):
        for a,b,x in w.blocks:
            if b-a>=drop and PROTECT.isdisjoint(x):
                yield k[:a]+k[a+drop:],b


def fall(w):
    # Fast-fall is a track rather than a key chord. Shorten the gap and
    # continue D over the remaining turn(s), including any neutral run.
    k = w.k
    for i,(a,b,x) in enumerate(w.blocks):
        if "D" in x or not set(x)<=set("LR") or w.f[b-1][4]<105:
            continue
        if not any("D" in y for _,_,y in w.blocks[max(i-2,0):i]+w.blocks[i+1:i+3]):
            continue
        for d in range(1,min(b-a,9)+1):
            for dx in (axis(x),""):
                yield k[:a]+(dx+"D",)*(b-a-d)+k[b:],b


def bridge(w):
    # In a neutral pause beside a wall, try a fresh climb-jump and steer
    # back to the old heading. Preserve the following input edge.
    k = w.k
    for i,(a,b,x) in enumerate(w.blocks):
        if x or b-a<3 or not i or i+1==len(w.blocks):
            continue
        l,r = w.blocks[i-1][2],w.blocks[i+1][2]
        if not axis(r) or not safe((l,r)) or not (set(l)&set("JK") or
                any(abs(f[3])<1 for f in w.f[a:b])):
            continue
        j = "K" if "J" in l else "J"
        for pre in ((axis(l),),(),("",), (axis(r),)):
            for key in (axis(r)+j+"G",j+"G",axis(r)+j):
                for d in reversed(range(1,min(10,b-a-len(pre)))):
                    yield k[:a]+pre+(key,)+(axis(r),)*(b-a-d-1-len(pre))+k[b:],b


def stitch(w):
    k = w.k
    for i,(a,b,x) in enumerate(w.blocks[1:-1],1):
        if b-a>16 or not safe((x,)):
            continue
        u,v = w.blocks[i-1][2],w.blocks[i+1][2]
        for track in ("JK","LR","UD","G"):
            chord = "".join(t for t in track if t in u and t in v)
            if not chord or all(t in x for t in chord):
                continue
            for d in range(min(b-a,6)+1):
                yield k[:a]+(paint(x,track,chord),)*(b-a-d)+k[b:],b


def paired(w):
    k = w.k
    for gain in (1,2,3):
        for gap in (1,2,3,4,5,6,8,10,12,16,24):
            for i,(a,b,x) in enumerate(w.blocks[:-gap]):
                c,d,y = w.blocks[i+gap]
                if not safe((x,y)):
                    continue
                for off in (1,-gain-1,2,-gain-2,3,-gain-3):
                    if b-a+off>=0 and d-c-off-gain>=0:
                        yield k[:a]+(x,)*(b-a+off)+k[b:c]+(y,)*(d-c-off-gain)+k[d:],d


def mutate(k,rng,hi,lo):
    p = rng.randrange(lo,hi)
    if not safe((k[p],)):
        return k
    if rng.random()<.45:
        while p>lo and k[p-1]==k[p]:
            p-=1
    n = min(hi-p,rng.choice((1,1,1,2,2,3,4,6,10)))
    if n<1 or not safe(k[p:p+n]):
        return k
    t = rng.random()
    if t<.25 and p>0 and safe((k[p-1],)):
        return k[:p]+(k[p-1],)*n+k[p+n:]
    if t<.41 and p+n<len(k) and safe((k[p+n],)):
        return k[:p]+(k[p+n],)*n+k[p+n:]
    if t<.55:
        q = rng.randrange(lo,hi)
        if not safe((k[q],)):
            return k
        r = min(2,n)
        z = k[:p]+k[p+r:]
        return z[:q]+(k[q],)*r+z[q:]
    track,on = rng.choice((("LR","R"),("LR","L"),("LR",""),("LR",""),("UD","D"),
                           ("UD",""),("JK","J"),("JK","K"),("JK",""),("JKG","JG"),("JKG","KG")))
    return k[:p]+tuple(paint(x,track,on) for x in k[p:p+n])+k[p+n:]


class Search:
    def __init__(self,s,now,log):
        self.s,self.now,self.log = s,now,log
        self.r = s.record
        self.base = s.best
        self.f = self.r["frames"]
        self.ev = [(t-s.origin,e,d) for t,e,d in self.r.get("events",[])]
        self.used = len(self.f)
        heart = next((t for t,e,d in self.ev if e=="heart"),self.used)
        self.n = min(heart,len(s.patch))
        self.k = s.patch[:self.n]
        self.end = s.patch[self.n:]
        self.tail = self.end+s.tail
        self.blocks = list(runs(self.k))
        self.dashes = [i for i,f in enumerate(self.f[:self.n]) if i and f[5]=="Dash" and self.f[i-1][5]!="Dash"]
        self.land = [i for i,f in enumerate(self.f[:self.n]) if i and f[7] and not self.f[i-1][7]]
        self.anchors = sorted(set([i+6 for i in self.dashes]+[i+5 for i in self.land]+
                                  [i+1 for i,e,d in self.ev if e=="room" and 1<i<=self.n]))
        self.final = min(self.n+62,self.used)
        self.pool = defaultdict(dict)
        self.seen,self.extended,self.full = set(),set(),set()
        self.best = {}

    def delta(self,t,r):
        return (self.r["times"][t-1]-r["time"])//TICK

    def clipped(self,gen):
        for z,c in gen:
            if z in self.seen or z==self.k or not z:
                continue
            self.seen.add(z)
            d = len(z)-self.n
            t = next((j for j in self.anchors if j>=c+4),self.n+8)
            t = min(max(t,c+7),c+70,self.n+12,self.used)
            if t+d>0:
                yield z,c,t,(z+self.tail)[:t+d]

    def add(self,z,t,c,r,room):
        if r.get("warnings") or r.get("timeReset") or not r.get("time"):
            return None
        if r["stop"]==self.s.m["terminal"][0]:
            if r["time"]<self.r["time"]:
                self.s.offer(z+self.end,"terminal")
            return None
        if r["stop"]!="done" or not r["frames"]:
            return None
        f = r["frames"][-1]
        g = self.delta(t,r)
        if g<1 or len(f)<8:
            return None
        e = dist(f,self.f[t-1])
        pool = self.pool[t]
        sig = (round(f[1],2),round(f[2],2),round(f[3]),round(f[4]),*f[5:],g)
        if sig in pool:
            return None
        val = (e-.25*min(g,6),e,z,c,g)
        if e<80:
            pool[sig] = val
        if e<self.best.get(t,1e6):
            self.best[t] = e
        if e<room and (t,sig) not in self.extended:
            self.extended.add((t,sig))
            return val

    def check(self,batch,label):
        if not batch:
            return
        rows = [(z,(z+self.tail)[:self.final+len(z)-self.n]) for _,e,z,c,g in sorted(batch)[:12]]
        shots = []
        for (z,p),r in zip(rows,self.s.batch((p for z,p in rows),"connect")):
            if not r.get("time") or r.get("warnings") or r.get("timeReset") or not r["frames"]:
                continue
            g = self.delta(self.final,r)
            if g<=0:
                continue
            if r["stop"]==self.s.m["terminal"][0]:
                shots.append((-g,0,z))
            elif r["stop"]=="done":
                f = r["frames"][-1]
                e = dist(f,self.f[self.final-1])
                sig = (tuple(f[1:]),g)
                if e<=20 and sig not in self.full:
                    self.full.add(sig)
                    shots.append((-g,e,z))
        for _,_,z in sorted(shots)[:4]:
            if self.s.offer(z+self.end,label):
                return

    def sweep(self,gen,label,until):
        it = self.clipped(gen)
        n = 0
        while self.now()<until and self.s.best==self.base:
            chunk = list(islice(it,36))
            if not chunk:
                break
            n+=len(chunk)
            tests = []
            rs = self.s.batch((p for z,c,t,p in chunk),label)
            for (z,c,t,p),r in zip(chunk,rs):
                candidate = self.add(z,t,c,r,30 if label=="kick" else 14 if label=="launch" else 10)
                if candidate:
                    tests.append(candidate)
            self.check(tests,label)
        if n:
            self.log(label,n=n,nearest={t:round(d,3) for t,d in self.best.items() if d<18},
                     pool=sum(map(len,self.pool.values())))

    def anneal(self,until):
        rng = self.s.rng
        start = self.now()
        while self.now()<until:
            goals = [t for t,items in self.pool.items() if items and self.best[t]<32]
            if not goals:
                return
            t = rng.choice(goals)
            group = sorted(self.pool[t].values())[:16]
            temp = .22+6*((until-self.now())/(until-start))**2
            weights = [exp((group[0][0]-v[0])/temp)+.035 for v in group]
            for _,e,parent,c,g in rng.choices(group,weights,k=36):
                h = min(len(parent),t+len(parent)-self.n)
                if h<=1:
                    continue
                lo = max(0,min(c,h)-rng.choice((20,44,82,h)))
                z = parent
                for j in range(rng.choice((1,1,2,3))):
                    z = mutate(z,rng,h,lo)
                if z!=parent and z not in self.seen:
                    yield z,max(c,self.n-len(z)+1+max(i for i in range(len(z)) if z[i]!=parent[i]))


def solve(s):
    from __main__ import now,log
    from drift import flight,launch
    from extra import bounce,takeoff,refine
    from rise import rise
    from trim import trim
    from tandem import tandem
    start = now()
    def by(q):
        return start+q*(s.limit-start)
    for _ in range(12):
        if now()>=s.limit:
            return
        w = Search(s,now,log)
        if not s.best and tandem(w,by(.92)):
            continue
        if s.best>=2 and trim(w,by(.94)):
            continue
        if s.best and rise(w,min(s.limit,now()+3.5)):
            continue
        if s.best and refine(w,islice(bounce(w),28),min(s.limit,now()+1.4),"rebound"):
            continue
        if not s.best and refine(w,islice(takeoff(w),12),min(s.limit,now()+1.2),"takeoff"):
            continue
        for name,gen,portion in (("kick",bridge,.06),("fall",fall,.10),("drop",simple,.16),
                        ("hold",stitch,.19),("launch",launch,.29)):
            if s.best>w.base:
                break
            w.sweep(gen(w),name,max(by(portion),now()+min(.4,(s.limit-now())*.1)))
        if s.best==w.base and now()<by(.68):
            flight(w,by(.68))
        if s.best==w.base:
            w.sweep(paired(w),"pair",by(.75))
        if s.best==w.base:
            w.sweep(w.anneal(s.limit),"anneal",s.limit)
        if s.best==w.base:
            return
