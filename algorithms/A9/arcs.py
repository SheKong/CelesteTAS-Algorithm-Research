"""A small edit beam on contact arcs. Synchronize on actions, not raw keys."""
from motion import edges, spans, steer, dash, horiz
from search import gap, fingerprint, TICK


def alternatives(k, level=0):
    # Delay, shorten, or advance an action. Simultaneous edge shifts are
    # generated even if neither shift improves a clock independently.
    yield k
    e = list(spans(k))
    for delta in (-1,1,-2,2):
        for i,j,c in e:
            if i==0 and j==len(k) and not level and abs(delta)==2:
                continue
            if j-i+delta>0:
                yield k[:i]+(c,)*(j-i+delta)+k[j:]
            if i and 0<=i+delta<len(k):
                a,b=sorted((i,i+delta))
                yield k[:a]+(c if delta<0 else k[i-1],)*(b-a)+k[b:]
    for i,j,c in e:
        for d in ("","L","R"):
            if d==horiz(c):
                continue
            yield k[:i]+(steer(c,d),)+k[i+1:]
            if j-i>1:
                yield k[:j-1]+(steer(c,d),)+k[j:]
        if "G" in c:
            yield k[:i]+(c.replace("G",""),)*(j-i)+k[j:]
        elif "J" in c or "K" in c:
            yield k[:i]+(c+"G",)+k[i+1:]
        if level and j-i>2:
            for delta in (-3,3,-4):
                if j-i+delta>0:
                    yield k[:i]+(c,)*(j-i+delta)+k[j:]
            if "G" in c:
                for m in (1,2,3,5):
                    if m<j-i:
                        yield k[:i]+("UG",)*m+k[i+m:]
                        yield k[:j-m]+("UG",)*m+k[j:]
    for h in range(len(e)-1):
        i,j,c=e[h]
        _,l,v=e[h+1]
        for a,b in ((1,-2),(-2,1),(2,-1),(-1,2)):
            if j-i+a>0 and l-j+b>0:
                yield k[:i]+(c,)*(j-i+a)+(v,)*(l-j+b)+k[l:]


def endpoints(w,a,b):
    k=w.k
    # Protect a few frames on each side of a wall jump / dash before
    # scoring. A one-frame offset in contacting the wall can be caught up.
    e=[q for q in edges(k) if a<=q<b]
    out=[a]
    for i,t in enumerate(e):
        if b-t<14:
            break
        if t-out[-1]<9:
            continue
        if (t-out[-1]>=23 or dash(k[t]) or
                ("J" in k[t] or "K" in k[t]) and len([v for v in e[:i] if v>=out[-1]])>=3):
            out.append(t)
    return out+[b]


def choose(batch,width):
    slots={}
    # Round-robin between nearest state, clock lead and signed progress.
    order=[sorted(batch.values(),key=lambda x:x[i]) for i in range(4)]
    for row in zip(*order):
        for item in row:
            slots.setdefault(item[4],item[5])
            if len(slots)>=width:
                return list(slots.values())
    return list(slots.values())


def arc(w,a,b,until,width,tag,level=0):
    s=w.s
    cut = endpoints(w,a,b)
    if len(cut)<2:
        return
    last = any(t==b for t,d in w.gates[:1]) and not any(e=="room" and t<b for t,e,d in w.ev)
    beam = [w.k[:a]]
    stats=[]
    checked=set()
    for j,(u,v) in enumerate(zip(cut,cut[1:])):
        if s.elapsed()>=until or not beam:
            break
        core = w.k[u:v]
        variants = list(dict.fromkeys(alternatives(core,level)))
        finish = last and v==b
        extra = (core[-1],)*3 if finish else ()
        pool = {}
        target=w.fr[v-1]
        if target.x is None or w.fr[u].x is None:
            return
        dx=target.x-w.fr[u].x
        dy=target.y-w.fr[u].y
        scale=max(1.,(dx*dx+dy*dy)**.5)
        dx/=scale
        dy/=scale
        count=0
        hits=[]
        def paths():
            seen=set()
            for prefix in beam:
                for q in variants:
                    p=prefix+q+extra
                    if len(p)>v+5+len(extra) or len(p)<v-12 or p in seen:
                        continue
                    seen.add(p)
                    yield p
        for p,r in s.batch(paths(),tag,until,size=56,gate=finish):
            count+=1
            if not r.time or not r.last or r.last.x is None or r.warnings:
                continue
            f=r.last
            gain=w.tick(v)-r.time//TICK
            if r.stop==s.m["terminal"][0]:
                if r.time<s.initial_time-s.best*TICK and s.offer(p+w.root[v:],tag,pad=True):
                    return
                continue
            if finish and r.stop=="room":
                if gain>0 and r.detail==w.gates[0][1]:
                    hits.append((gap(f,target)-gain,p[:r.count]+w.root[v:]))
                continue
            if r.stop!="done" or finish:
                continue
            dist=gap(f,target)
            if dist>52:
                continue
            fast=(f.vx-target.vx)*dx+(f.vy-target.vy)*dy
            lead=(f.x-target.x)*dx+(f.y-target.y)*dy
            side=abs((f.x-target.x)*dy-(f.y-target.y)*dx)
            mismatch=abs(f.vx-target.vx)+abs(f.vy-target.vy)
            sign=(fingerprint(f),gain,len(p))
            sig=(round(f.x*3),round(f.y*3),round(f.vx/8),round(f.vy/8),gain,f.dashes,f.state)
            # Do not collapse equal-input and equal-clock frontiers together.
            if sign in pool:
                continue
            shift=v-len(p)
            pool[sign]=(dist-2*min(gain,2),dist-6*min(gain,3),
                        .20*dist+side+.01*mismatch-lead-2.7*gain,
                        .6*dist+.25*side-.055*fast-2.7*shift,sig,p,dist,gain)
        if finish:
            for cost,p in sorted(hits)[:14]:
                if s.elapsed()<until and s.offer(p,tag+".gate",pad=True):
                    return
            stats.append((u,v,count,len(hits)))
            break
        beam=choose(pool,width)
        stats.append((u,v,count,len(pool)))
        if w.k[:v] not in beam:
            beam.append(w.k[:v])
        # Try to latch without disturbing the next arc.
        rejoin=[]
        for row in sorted(pool.values(),key=lambda h:h[6])[:20]:
            p,dist,gain=row[5:]
            if gain>0 and dist<4 and p not in checked:
                checked.add(p)
                rejoin.append(p+w.k[v:])
        if rejoin:
            w.scan(rejoin,tag+".latch",until,look=96)
            if s.best>w.start_gain:
                return
    if beam and not last and stats and stats[-1][1]==b:
        w.scan((p+w.k[b:] for p in beam),tag+".finish",until)
    s.log("arc",bounds=[a,b],levels=stats,gate=last)


def arcs(w, until):
    s=w.s
    if s.elapsed()>=until:
        return
    intervals=[]
    for a,b in w.windows:
        if b-a<18:
            continue
        for j in range(b,a,-96):
            h=max(a,j-114)
            if j-h>=18:
                intervals.append((h,j))
    for a,b in intervals:
        if s.elapsed()>=until or s.best>w.start_gain:
            break
        arc(w,a,b,until,7,"arc",1)
