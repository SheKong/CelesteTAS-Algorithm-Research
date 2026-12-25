"""Lift the player from a moving wall and recover a later refill.

Variable-length proposal programs. Each stage measures its own input
and clock deltas, so a longer digital input may dominate a shorter one.
"""
from collections import Counter

if __package__:
    from .motion import dash, edges, horiz, steer
    from .weft import project, valid, write
    from .search import gap, TICK
    from .loomrelay import unique
else:
    from motion import dash, edges, horiz, steer
    from weft import project, valid, write
    from search import gap, TICK
    from loomrelay import unique


def motifs(w):
    k=w.k
    es=edges(k)
    for up in es:
        if up<10 or "U" not in k[up] or not dash(k[up]):
            continue
        start=up
        while start>0 and w.fr[start-1].state=="Climb":
            start-=1
        if up-start<8 or abs(w.fr[up-1].x-w.fr[start].x)<12:
            continue
        jump=next((q for q in es if q>up and project(k[q],2)),len(k))
        down=next((q for q in es if q>jump and dash(k[q])),len(k))
        if not (5<=jump-up<=22 and 5<=down-jump<=34 and down<len(k)):
            continue
        if not ("D" in k[down] and horiz(k[down]) and
                any(abs(f.vx or 0)>335 for f in w.fr[jump:down])):
            continue
        grab=next((q for q in es if q>down and project(k[q],2) and "G" in k[q]),len(k))
        last=next((q for q in es if q>grab and dash(k[q])),len(k))
        if not (7<=grab-down<=32 and 5<=last-grab<=29 and last<len(k)):
            continue
        if valid(k,start,last):
            yield start,up,jump,down,grab,last


def grips(w,start,up,jump):
    k=w.k
    stems=[k[:start]]
    g=next((i for i in range(start-1,max(0,start-12),-1) if "G" in k[i]),None)
    if g and g>=3 and valid(k,max(0,g-4),start):
        a=g
        while a and "D" in k[a-1] and not dash(k[a-1]) and g-a<4:
            a-=1
        stems.append(k[:a]+tuple(c.replace("D","") for c in k[a:g])+("G",)+k[g+1:start])
    # Change the vertical response while keeping the takeoff clock.
    holds=up-start
    for stem in stems:
        for lead in (0,1):
            if lead and not valid(k,start-1,start):
                continue
            base=stem[:-lead] if lead else stem
            for n in (jump-up-1,jump-up):
                if n<4:
                    continue
                end=("UX",)*n
                yield base+("G",)*lead+k[start:up]+end
                for duration in (2,4,6,8,9):
                    for pos in dict.fromkeys([0,holds-duration-3,holds-duration]):
                        if 0<=pos<=holds-duration:
                            yield base+("G",)*(pos+lead)+("UG",)*duration+("G",)*(holds-pos-duration)+end


def climb(w,seq,jump,until,debug):
    base=w.fr[jump-1]
    rows={}
    for z,r in w.s.batch(unique(seq),"grip",until):
        f=r.last
        if r.stop!="done" or not f or f.state!="Dash" or not f.dashes or r.warnings or not r.time:
            continue
        gain=w.tick(jump)-r.time//TICK
        dx,dy=f.x-base.x,f.y-base.y
        if abs(dx)>7 or abs(dy)>9 or gain<0:
            continue
        key=(gain,round(dx,2),round(dy,2))
        score=abs(dx)+abs(dy)-1.15*gain
        rows.setdefault(key,(score,z))
    if debug:
        w.s.log("climb",n=len(rows),best=[k for k in sorted(rows,key=lambda k:rows[k][0])[:14]])
    return [z for _,z in sorted(rows.values(),key=lambda x:x[0])[:16]]


def rebounds(w,front,jump,down):
    k=w.k
    d=horiz(k[down])
    first=project(k[jump],2)
    alt="K" if first=="J" else "J"
    out=next((q for q in range(jump+1,down) if project(k[q],2)!=first),jump+2)
    for width in dict.fromkeys((out-jump,1,2,3)):
        if width<=0 or width>=down-jump-1:
            continue
        for z in front:
            h=z+(d+first,)*width
            for length in (1,2,3):
                for facing in (d,""):
                    segment=tuple((facing if i==0 else "")+(alt if i%2==0 else first)+"G"
                                  for i in range(length))
                    yield h+segment+(d,)*max(3,down-jump-width-length+2)


def approach(w,seq,jump,down,until,debug):
    k=w.k
    ref=w.fr[down]
    d=horiz(k[down])
    back="R" if d=="L" else "L"
    sign=1 if d=="R" else -1
    speed=max(abs(f.vx or 0) for f in w.fr[jump:down])
    rows={}
    for z,r in w.s.batch(unique(seq),"rebound",until,rows=max(0,jump-3)):
        if r.warnings or not r.time or not r.frames:
            continue
        for f in r.frames:
            if f.x is None or f.vx*sign<.68*speed:
                continue
            lead=(f.x-ref.x)*sign
            dy=f.y-ref.y
            i=f.frame-w.s.start.frame-w.s.a
            if not (-16<=lead<=2 and abs(dy)<8 and i<down+2 and 0<i<=len(z)):
                continue
            score=abs(lead+4)+.5*abs(dy)+1.6*(i-down)
            sig=(i,round(lead,2),round(dy,2),round(f.vx))
            if sig not in rows:
                rows[sig]=(score,z[:i])
    if debug:
        w.s.log("approach",n=len(rows),best=sorted(rows,key=lambda k:rows[k][0])[:10])
    for score,z in sorted(rows.values(),key=lambda t:t[0])[:110]:
        for coast in (back,d,""):
            yield z[:-1]+(coast,)


def catch(w,seq,down,grab,until,debug):
    k=w.k
    upper=grab-down+9
    ref=w.fr[grab-1]
    rows={}
    def plans():
        for z in seq:
            yield z+(k[down],)*upper
    stops=Counter()
    for z,r in w.s.batch(unique(plans()),"intercept",until,rows=max(0,grab-10)):
        stops[r.stop]+=1
        if r.warnings or not r.times:
            continue
        for f,t in zip(r.frames,r.times):
            if f.x is None or f.state!=ref.state or not f.dashes:
                continue
            n=f.frame-w.s.start.frame-w.s.a
            gain=w.tick(grab)-t//TICK
            if gain<0 or n<=0 or n>len(z):
                continue
            distance=gap(f,ref)
            if distance>17:
                continue
            extra=(n-grab)+gain
            sig=(gain,n-grab,round(f.x-ref.x,2),round(f.y-ref.y,2),round(f.vx))
            score=distance-1.6*gain-1.2*min(3,extra)
            rows.setdefault(sig,(score,z[:n],gain))
    if debug:
        w.s.log("catch",stops=stops,n=len(rows),best=sorted(rows,key=lambda k:rows[k][0])[:12])
    return sorted(rows.values(),key=lambda x:x[0])


def finish(w,rows,grab,last,until,debug):
    k=w.k
    d=horiz(k[grab]) or horiz(k[last])
    incumbent=w.s.best
    def plans():
        # Sweep best states at a common gain first: reaching the first
        # positive alternative should not hide a better sibling.
        for gain in (2,3,1,4):
            for prior,z,g in rows[:24]:
                if w.s.best>incumbent:
                    return
                if gain<=w.s.best-w.start_gain:
                    break
                n=last-grab+g-gain-1
                if n<1 or n>32:
                    continue
                for hold in range(n+1):
                    for chord in (k[grab],d+("K" if "J" in k[grab] else "J")+"G"):
                        yield z+(chord,)+(d,)*hold+("",)*(n-hold)+k[last:]
    w.scan(unique(plans()),"liftjoin",until,look=44,fast=True,stop=False)


def lift(w,until,debug=False):
    s=w.s
    for a,b,c,d,e,h in motifs(w):
        if s.elapsed()>=until:
            break
        if debug:
            s.log("lift",cuts=(a,b,c,d,e,h))
        front=climb(w,grips(w,a,b,c),c,until,debug)
        if not front:
            continue
        trajectories=approach(w,rebounds(w,front,c,d),c,d,until,debug)
        rows=catch(w,trajectories,d,e,until,debug)
        finish(w,rows,e,h,until,debug)
