"""Re-time consecutive moving wall accelerations, preserving release alternatives."""
from itertools import product,islice
from collections import Counter
from special import Events,controls,err,runs


def spots(w):
    f,k=w.f,w.k
    fast=[i for i in range(2,w.end-1) if f[i].vy is not None and f[i].vy<-180 and
          f[i].state=="Normal" and f[i].vy<f[i-1].vy-80 and "G" in k[i]]
    for a,b in zip(fast,fast[1:]):
        if not 29<b-a<92:continue
        g=next((i-w.s.start.frame-w.s.a for i,t,d in w.s.record.events
                if t=="room" and b+17<i-w.s.start.frame-w.s.a<=w.end),None)
        if not g or g-b>110:continue
        climb=next((i for i in range(a+7,b-6) if f[i].state=="Climb"),None)
        origin=next((i for i in range(a-9,max(0,a-55),-1) if f[i].state=="Climb"),None)
        if not climb or not origin or not controls(k,origin,g):continue
        yield origin,a,climb,b,g


def first(w,site):
    origin,a,c,b,g=site
    k,f=w.k,w.f
    forward="R" if f[a].vx>0 else "L"
    opp="L" if forward=="R" else "R"
    end=next((i for i in range(a-1,origin,-1) if "G" not in k[i]),None)
    if end is None:return
    hold=next((i for i in range(a+2,c) if forward in k[i]),None)
    release=next((i for i in range(a+2,c) if k[i]==forward),None)
    if not hold or not release:return
    start=next((i for i in range(origin+1,a) if forward in k[i]),None)
    if not start:return
    yield k
    for early,carry,lead,flip in product((1,2,3,0,4,-1,5),(0,1,-1,2,3,-2),(1,0,2,-1),("K","J")):
        p=start-early
        q=end+1
        last=next((i for i in range(start,q) if k[i]==forward),q-4)+carry
        if not origin<p<last-1 or last>q or hold-lead<a+2:continue
        z=list(k)
        z[origin+1:p]=["JG"]*(p-origin-1)
        z[p]=forward+"J"
        z[p+1:last]=["K"]*(last-p-1)
        z[last:q]=[forward]*(q-last)
        z[a+2:hold-lead]=[opp+"JG"]*(hold-lead-a-2)
        z[hold-lead:release]=[forward+flip]*(release-hold+lead)
        yield tuple(z)


def second(w,site,z):
    origin,a,c,b,g=site
    k,f=w.k,w.f
    toward="R" if f[a].vx>0 else "L"
    away="L" if toward=="R" else "R"
    steer=next((i for i in range(c+3,b) if k[i].startswith(away) and "J" in k[i]),None)
    if not steer:return
    turn=next((i for i in range(steer,b) if k[i]=="G"),None)
    pull=next((i for i in range(b-2,steer,-1) if k[i]!=toward+"G"),None)
    if not turn or not pull:return
    prep=next((i for i in range(c,b) if k[i]==toward),None)
    if not prep:return
    for early,drag,back,tip,grip in product((2,1,0,3), (2,1,3), (1,2,0), (1,0,2), (1,0,2)):
        x=prep-early
        y=steer-back
        h=turn-early
        edge=pull+1-grip
        if not c<=x<x+drag+1<y<h<edge-4:continue
        v=list(z)
        v[x]=toward+"J"
        v[x+1:x+1+drag]=[away+"J"]*drag
        v[x+1+drag:y]=[toward+"KG"]*(y-x-drag-1)
        v[y:h]=[away+"K"]*(h-y)
        v[h]="G"
        v[h+1:edge]=[away]*(edge-h-1)
        v[edge-2-tip]=toward
        v[edge:b-1]=[toward+"G"]*(b-1-edge)
        yield tuple(v)


def third(w,site,z):
    origin,a,c,b,g=site
    k,f=w.k,w.f
    toward="R" if f[a].vx>0 else "L"
    away="L" if toward=="R" else "R"
    jump=next((i for i in range(b+3,g) if "K" in k[i]),None)
    if not jump:return
    coast=next((i for i in range(jump+2,g) if k[i]==away+"J"),None)
    if not coast:return
    kick=next((i for i in range(coast+2,g) if k[i]==away+"K"),None)
    if not kick:return
    for gain,shift,hold,dx in product((1,2),(1,0,2,-1),(1,2,0,3,-1),(2,1,0,3,4,-1)):
        x,y,l=jump-shift,coast+dx,kick-hold
        if not b<x<y<l<g-4:continue
        u=list(z)
        u[b+1:x]=[away+"J"]*(x-b-1)
        u[x]="K"
        u[x+1:y]=[toward+"JG"]*(y-x-1)
        u[y:l]=[away+"J"]*(l-y)
        u[l:kick+2]=[away+"K"]*(kick+2-l)
        for at in (g-2,g-1,kick+1):
            yield tuple(u[:at]+u[at+gain:]),g+55


def select(w,gen,t,until,stage,limit):
    s=w.s
    pool={}
    it=iter(gen)
    seen=set()
    while s.elapsed()<until and len(seen)<limit:
        batch=[]
        while len(batch)<32 and len(seen)<limit:
            k=next(it,None)
            if k is None:break
            if k[:t] in seen:continue
            seen.add(k[:t])
            batch.append(k)
        if not batch:break
        for z,(_,r) in zip(batch,s.batch((k[:t] for k in batch),stage,until,size=32)):
            if r.stop!="done" or r.warnings or r.time_reset or not r.last or r.last.x is None:continue
            f=r.last
            ref=w.f[t-1]
            if stage=="catch" and (f.state!="Normal" or f.vy>-80):continue
            if stage=="rise" and f.vy>-180:continue
            sig=(f.x,f.y,f.vx,f.vy,f.state,f.dashes,z[t-1])
            price=err(f,ref)+.6*(f.y-ref.y)
            if price<38:pool.setdefault(sig,(price,z))
    s.log(stage,mark=t,count=len(seen),kept=len(pool),top=[key[:4]for key in list(pool)[:5]])
    return [z for cost,z in sorted(pool.values())]


def streams(seq):
    while seq:
        for gen in seq[:]:
            rows=list(islice(gen,5))
            if not rows:seq.remove(gen)
            yield from rows


def solve(s):
    w=Events(s)
    start=s.elapsed()
    by=lambda q:start+(s.limit-start)*q
    for site in spots(w):
        origin,a,c,b,g=site
        s.log("site",contacts=site)
        modes=select(w,first(w,site),c+1,by(.28),"catch",510)
        heads=select(w,streams([second(w,site,z)for z in modes[:13]]),b+2,by(.64),"rise",1650)
        if w.search(streams([third(w,site,z)for z in heads[:36]]),"join",s.limit):return
        s.log("finish",stats=w.phases)
