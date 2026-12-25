"""Local trajectory archive with independent real settlement validation."""
from collections import Counter
from math import hypot

TICK=170000


def extrema(keys):
    return [i for i in range(1,len(keys)) if keys[i]!=keys[i-1]]


def anchor(s):
    r=s.record
    i=next((u-s.a-s.start.frame for u,e,_ in r.events if e=="heart"),None)
    if not i or i!=len(s.initial) or len(s.tail)<135:return None
    frame=r.frames[i-1]
    if frame.x is None:return None
    return frame,r.times[i-1]//TICK


def points(keys):
    for i in extrema(keys):
        if set(keys[i])&set("XZCV") or set(keys[i-1])&set("XZCV"):
            yield i


def seeds(keys,actions):
    for pos in reversed(extrema(keys)):
        for amount in (1,2,3,4,5,6):
            if pos>=amount:yield keys[:pos-amount]+keys[pos:]
            if pos+amount<len(keys):
                yield keys[:pos]+keys[pos+amount:]
                yield keys[:pos]+(keys[pos-1],)*amount+keys[pos+amount:]
    for i in reversed(list(points(keys))):
        for k in actions:
            for span in (1,2,4,8,12,15):
                yield keys[:i]+(k,)*span+keys[i+span:]


def mutate(k,rng,actions,events):
    if len(k)<15:return k
    n=len(k)
    r=rng.randrange
    edges=events or [r(n)]
    a=rng.choice(edges) if r(4) else r(n)
    d=rng.choice((1,1,1,2,2,3,4,6,9,12))
    b=min(n,a+d)
    roll=r(13)
    if roll<=2:
        if a and r(2):return k[:a]+(k[a-1],)*(b-a)+k[b:]
        p=max(0,a-d)
        return k[:p]+(k[a],)*(a-p)+k[a:]
    if roll==3:return k[:a]+k[b:]
    if roll==4:return k[:a]+(k[a],)*min(d,3)+k[a:]
    if roll<=7:
        field=rng.choice(("J","K","D","G","U","R","L"))
        group="JK" if field in "JK" else "LR" if field in "LR" else "UD" if field in "UD" else "G"
        alt=field if field not in k[a] else ""
        patch=tuple("".join(x for x in "LRUDJKXCZVG" if x in alt or x in key and x not in group)for key in k[a:b])
        return k[:a]+patch+k[b:]
    if roll<=10:
        k0=rng.choice(actions)
        return k[:a]+(k0,)*(b-a)+k[b:]
    # Retime an entire impulse and its buffered release as a block.
    p=rng.choice(edges)
    a,b=sorted((p,a))
    if b-a<=d:return k
    if r(2):return k[:a]+k[a+d:b]+(k[b],)*d+k[b:]
    return k[:a]+(k[a-1] if a else k[a],)*d+k[a:b-d]+k[b:]


def solve(s):
    target=anchor(s)
    if target is None:
        s.log("skip",why="expected contact plus settlement")
        return
    ref,deadline=target
    original=s.initial
    rng=s.rng
    base=s.record.frames
    ax=ref.x-base[0].x
    direction="R" if ax>=0 else "L"
    lift="U" if ref.y<base[0].y else "D"
    actions=list(dict.fromkeys([direction+x for x in ("","J","K","JG","KG","G","X","Z","DX","UX","UC","DC")]+
           [lift,lift+"X","D","X","Z","J","K","G","","R","L","LJ","RJ","LK","RK"]+list(original)))
    report=s.elapsed()+20
    best=1e6
    seen=set()
    archive={}
    top=[]
    stats=Counter()
    phases=Counter()
    candidates=seeds(original,actions)
    tail=original[-1]
    def test(z,r):
        nonlocal best
        if not r.time or r.time_reset or r.warnings:return
        if r.stop not in ("done",s.m["terminal"][0]):return
        hit=next((u-s.a-s.start.frame for u,t,d in r.events if t=="heart"),None)
        if hit and 0<hit<=len(z):
            stats["hit"]+=1
            active=z[:hit]
            if hit<=len(original)+10 and s.offer(active,"heart"):return True
            return
        f=r.last
        if not f or f.x is None:return
        dx,dy=ref.x-f.x,ref.y-f.y
        dist=hypot(dx,dy)
        if dist>108:return
        remaining=deadline-r.time//TICK
        if remaining< -4:return
        approach=(dx*f.vx+dy*f.vy)/max(1.,dist)
        ready=f.state=="Dash"
        merit=dist/4.7-remaining-.003*approach-(.25 if ready else 0)-.06*f.dashes
        if merit<best:best=merit
        stats["viable"]+=1
        sig=(min(4,max(-2,remaining//2)),round(dx/5),round(dy/5),round(f.vx/55),round(f.vy/65),ready,f.dashes)
        if sig not in archive or merit<archive[sig][0]:
            archive[sig]=(merit,z)
            stats["archive"]+=1
        phases[remaining]+=1
    init=True
    round_id=0
    while s.elapsed()<s.limit:
        if round_id%12==0:
            top=sorted(archive.values())[:240]
            if len(archive)>16000:
                archive=dict(sorted(archive.items(),key=lambda item:item[1][0])[:4800])
        batch=[]
        for _ in range(700):
            z=next(candidates,None) if init else None
            if z is None:
                init=False
                z=original
                if top and rng.randrange(10)<7:
                    z=top[int(rng.random()**2*len(top))][1]
                if len(z)<len(original)-7:
                    z+=original[len(z):]
                for j in range(1+rng.randrange(1+rng.randrange(4))):
                    z=mutate(z,rng,actions,extrema(z))
            if len(z)<len(original)-21 or len(z)>len(original)+11:continue
            if len(z)<len(original)-5:z+=(tail,)*(len(original)-5-len(z))
            sig=hash(z)
            if sig in seen:continue
            seen.add(sig)
            batch.append(z)
            if len(batch)>=56:break
        if not batch:continue
        for z,r in s.batch(batch,"approach",s.limit,size=56):
            if test(z,r):return
        round_id+=1
        if round_id%5==0 and top:
            # Reinsert the unmodified post-heart tape only after measuring
            # the actual contact update; never adjust the game's clock.
            probes=[]
            for merit,z in top[:6]:
                for k in (tail,direction+"X",direction+lift+"C","UX"):
                    probes.append(z+(k,)*9)
            for z,r in s.batch(probes,"finish",s.limit,size=24):
                if test(z,r):return
        if s.elapsed()>=report:
            s.log("quality",q=s.queries,counts=stats,best=best,classes=len(archive),phases=phases.most_common(5))
            report+=45
    s.log("done",counts=stats,best=best,phases=phases)
