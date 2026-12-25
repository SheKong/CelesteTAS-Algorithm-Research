"""Optimize the last approach with progressive retiming of action boundaries.
No precomputed solution, file reads or per-level parameters.
"""
from itertools import combinations, product
from collections import Counter

from moves import dash, side, cuts


def variants(k, rng, depth):
    p = cuts(k)
    n = len(p)
    edges = list(range(n))
    edges.reverse()
    if depth==0:
        # In particular do not assume a shorter input means a faster event.
        for j in edges:
            for dt in (-1,1,-2,2,-3,3,-4):
                a = list(p)
                m,btn = p[j]
                if m+dt>=0:
                    a[j] = (m+dt,btn)
                    yield tuple(v for duration,v in a for _ in range(duration))
        for j in edges:
            m,btn = p[j]
            if not dash(btn):
                continue
            for d in ("R","L","RD","LD","D","RU","LU","U",""):
                for key in ("X","Z","C"):
                    v = d+key
                    if btn!=v:
                        a = p[:j]+[(m,v)]+p[j+1:]
                        yield tuple(u for t,u in a for _ in range(t))
    elif depth==1:
        pairs = list(combinations(edges,2))
        rng.shuffle(pairs)
        for x,y in pairs:
            if x-y>8:
                continue
            for i,j in product((-1,1,-2,2,-3,3),repeat=2):
                if i+j>2 or min(p[x][0]+i,p[y][0]+j)<0:
                    continue
                a = list(p)
                a[x],a[y] = (p[x][0]+i,p[x][1]),(p[y][0]+j,p[y][1])
                yield tuple(v for duration,v in a for _ in range(duration))
    else:
        for j in edges:
            m,btn = p[j]
            if m>2 and not dash(btn):
                for a in ("J","K","G","JG","KG","","D"):
                    for width in (1,2,4):
                        for start in range(0,m-width+1):
                            q = p[:j]+[(start,btn),(width,side(btn)+a),(m-width-start,btn)]+p[j+1:]
                            yield tuple(v for duration,v in q for _ in range(duration))


def fitness(s, r, target, point):
    if r.warnings or not r.time or r.time_reset or r.stop not in ("done","cutscene"):
        return None
    if r.stop==s.meta["terminal"][0]:
        return ((s.cost+r.time)/170000-s.meta["igt"]-20, "finish")
    g = r.last
    if g is None or g.x is None:
        return None
    dt = (s.cost+r.time-s.ref.times[point-1])/170000
    # Optimistic estimate of the remaining time to hit a moving target.
    x = target.x-g.x
    y = target.y-g.y
    forward = (x*g.vx+y*g.vy)/60
    miss = (x*x+y*y)**.5
    if miss>72:
        return None
    estimate = dt + miss/4 - .15*forward/max(1,miss)
    state = (round(g.x,2),round(g.y,2),round(g.vx),round(g.vy),g.state,g.dashes,dt)
    return estimate,state


def sweep(s, until):
    stop = min(len(s.ref.frames),s.hi)
    heart = next((t-s.origin for t,e,_ in s.ref.events if e=="heart"),None)
    point = heart or stop
    start = max([s.lo,point-88]+[t-s.origin for t,e,_ in s.ref.events
                                if e=="entered" and t-s.origin<point])
    if point-start<5:
        return
    s.focus(start,s.hi)
    f = s.ref.frames[point-1]
    if f.x is None:
        return
    k = s.base[start:point]
    orig = s.base[point:s.hi]
    pool = {}
    seen = set()
    stats = Counter()
    def batch(seq):
        def once():
            for z in seq:
                if z and z not in seen:
                    seen.add(z)
                    yield z
        for z,r in s.batch(once(),"final_search",size=64,until=until):
            res = fitness(s,r,f,point)
            if not res:
                continue
            score,state = res
            if state == "finish":
                stats["complete"] += 1
                if s.cost+r.time >= (s.meta["igt"]-s.best)*170000:
                    continue
                w = z+orig
                s.accept(w+("",)*max(0,r.count-len(w)), "endgame")
            elif score<7:
                if state not in pool or pool[state][0]>score:
                    pool[state] = (score,z)
    for depth in (0,1,2):
        batch(variants(k,s.rng,depth))
        if s.elapsed()>=until:
            break
        # Reinsert variable length terminal attacks from the leading states.
        top = sorted(pool.values())[:24]
        def complete():
            for _,z in top:
                for lag in (0,1,2,3,5):
                    for suffix in (k[-1], "RX","LX","RZ","LZ","RUX","LUX","UX","RJ","LJ","R","L"):
                        yield z[:len(z)-lag]+(suffix,)*9
        batch(complete())
        if s.elapsed()>=until:
            break
    s.log(phase="endgame", touched=stats["complete"], nearby=len(pool), trials=len(seen),
          gain=s.best)
