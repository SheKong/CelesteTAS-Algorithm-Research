"""One-episode linear response control. Fit the columns by real button probes."""
from itertools import groupby
from random import Random
from search import TICK
from motion import steer


def safe(k):
    return not any(set(x)&set("SON") for x in k)


def apply(keys,edits):
    for a,b,body in sorted(edits,reverse=True):
        keys=keys[:a]+body+keys[b:]
    return keys


def atoms(k,lo,hi):
    a=lo
    for key,g in groupby(k[lo:hi]):
        b=a+sum(1 for _ in g)
        if safe((key,)):
            for drop in (1,2,3):
                if b-a>=drop:
                    yield a,a+drop,()
            options=[steer(key,d) for d in ("","L","R")]
            if a>lo:options.append(k[a-1])
            if b<hi:options.append(k[b])
            if not set(key)&set("XZVC"):
                options.append(key.replace("D","") if "D" in key else
                               "".join(c for c in "LRDJKG" if c in key or c=="D"))
                options.append(key.replace("J","").replace("K",""))
            for x in dict.fromkeys(options):
                if x==key or not safe((x,)):continue
                for n in dict.fromkeys((1,min(2,b-a),b-a)):
                    yield a,a+n,(x,)*n
                    if n<b-a:yield b-n,b,(x,)*n
        a=b


def residual(f,h):
    return (f.x-h.x,f.y-h.y,(f.vx-h.vx)/60,(f.vy-h.vy)/60,
            7*(f.state!=h.state),6*(f.dashes-h.dashes),2*(int(f.on_ground)-int(h.on_ground)))


def norm(v):
    x,y,u,w,mode,dash,ground=v
    return (abs(x)+abs(y)+.5*(abs(x+3*u)+abs(y+3*w))+
            1.6*(abs(u)+abs(w))+abs(mode)+abs(dash)+abs(ground))


def response(w,mark,edits,until,stage):
    rows=[]
    ref=w.fr[mark-1]
    if ref.x is None:return rows
    def plans():
        for z in edits:
            yield apply(w.mother[:mark],z)
    for z,(_,r) in zip(edits,w.s.batch(plans(),stage,until,size=48)):
        if r.stop!="done" or r.warnings or r.time_reset or not r.time or not r.last or r.last.x is None:
            continue
        delta=residual(r.last,ref)
        gain=w.tick(mark)-r.time//TICK
        rows.append((z,gain,delta))
    return rows


def intercepts(w):
    f=w.fr
    stops=[i+6 for i in range(1,w.end-7) if f[i].state=="Dash" and f[i-1].state!="Dash"]
    stops.extend(i+3 for i in range(1,w.end-4) if f[i].on_ground and not f[i-1].on_ground)
    # Include a short original continuation, even for short authorized windows.
    stops.append(min(w.used-1,w.end+7))
    last=w.used+100
    for h in sorted(set(stops),reverse=True):
        if h<16 or h>last-20 or f[h-1].x is None:continue
        last=h
        yield h


def estimate(w,mark,until,seed):
    rng=Random(seed)
    hi=min(w.end,mark-4)
    lo=max(0,hi-65)
    candidates=list(atoms(w.k,lo,hi))
    rng.shuffle(candidates)
    probes=[]
    for fixed,cap in ((False,42),(True,88)):
        group=[(p,) for p in candidates if bool(p[2])==fixed]
        probes+=group[:cap]
    measured=response(w,mark,probes,until,"probe")
    starts=[(z[0],g,v) for z,g,v in measured if g>=1 and .002<norm(v)<65]
    actions=[(z[0],v) for z,g,v in measured if g==0 and .002<norm(v)<65]
    estimated={}
    for e,g,u in starts:
        for a,v in actions:
            if not (e[1]<=a[0] or a[1]<=e[0]):continue
            z=(e,a)
            sig=apply(w.k,z)
            delta=tuple(i+j for i,j in zip(u,v))
            score=norm(delta)+.025*(norm(u)+norm(v))-.12*min(g,4)
            if sig not in estimated or score<estimated[sig][0]:
                estimated[sig]=(score,z)
    order=[p for _,p in sorted(estimated.values())]
    uniform=rng.sample(order,len(order))
    return len(probes),len(measured),order,uniform


def solve(s):
    from search import Wave
    from loom import Screen
    w=Wave(s)
    start=s.elapsed()
    screen=Screen(w)
    for n,mark in enumerate(intercepts(w)):
        if s.elapsed()>=s.limit or s.best>w.start_gain:return
        total,good,order,_=estimate(w,mark,s.limit,151+n)
        s.log("response",mark=mark,probes=total,good=good,pairs=len(order))
        screen.search(((apply(w.k,p),("residual",)) for p in order[:52]),s.limit,"pair")
        if s.best>w.start_gain:return
    if s.elapsed()<s.limit:
        from relaybase import solve as standard
        standard(s)
