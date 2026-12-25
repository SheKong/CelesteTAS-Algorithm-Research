"""Feedback control: recover a reusable launch, then retime the next flight."""
from math import copysign

if __package__:
    from .motion import dash, edges, horiz
    from .search import gap, TICK
    from .weft import project, valid
    from .flight import test_gate
else:
    from motion import dash, edges, horiz
    from search import gap, TICK
    from weft import project, valid
    from flight import test_gate


def launches(w):
    k=w.k
    es=edges(k)
    for i in range(2,len(k)-4):
        if w.tick(i)!=w.tick(i-1) or w.tick(i+1)<=w.tick(i):
            continue
        j=i-1
        while j>0 and w.tick(j)==w.tick(i):
            j-=1
        if i-j<5 or not w.fr[j].vy or w.fr[j].vy>-80 or not project(k[i],2):
            continue
        t=next((q for q in es if q>i and dash(k[q])),len(k))
        if not 18<=t-i<=80 or t>=len(k) or not valid(k,j,t):
            continue
        yield j,i,t


def setoff(w,j,i,t):
    k=w.k
    forward=horiz(k[i]) or horiz(k[t])
    if not forward:
        return
    back="R" if forward=="L" else "L"
    h=max((q for q in edges(k) if q<j and dash(k[q])),default=0)
    bases=[k]
    if h and w.fr[h-1].vy is not None and w.fr[h-1].vy>=150:
        start=h
        while start>max(0,h-12) and not dash(k[start-1]) and "D" not in k[start-1]:
            start-=1
        if start<h and valid(k,start,h):
            new=tuple(horiz(c)+"D"+project(c,3) for c in k[start:h])
            bases.append(k[:start]+new+k[h:])
    first=project(k[i],2)
    alt="J" if first=="K" else "K"
    for length in (3,2,4):
        for flick in (back,forward):
            for lift in (2,0,1,3):
                if not valid(k,j-lift,j):
                    continue
                for x in bases:
                    y=x[:j-lift]+tuple(horiz(c) for c in x[j-lift:j])+(flick,)+("",)*(i-j-1)
                    z=y+tuple(forward+(alt if a%2 else first)+"G" for a in range(length))
                    yield z+(forward,)*(i+9-len(z))


def unique(xs):
    seen=set()
    for z in xs:
        if z not in seen:
            seen.add(z)
            yield z


def intercept(w,seq,mark,until,stage,limit=20,mode=0,debug=False):
    s=w.s
    base=w.fr[mark-1]
    if base.x is None:
        return []
    direction=copysign(1,base.vx or 1)
    best={}
    total=0
    for z,r in s.batch(unique(seq),stage,until,size=48):
        total+=1
        if not r.time or r.time_reset or r.warnings or not r.last or r.stop!="done" or r.last.x is None:
            continue
        f=r.last
        g=w.tick(mark)-r.time//TICK
        dx=(f.x-base.x)*direction
        dy=f.y-base.y
        dv=(f.vx-base.vx)*direction
        if mode==1:
            cost=abs(dy)*.12-dx-.04*dv
        elif mode==2:
            cost=abs(dx)+abs(dy)*.12+.01*abs(dv)-.12*g
        else:
            cost=gap(f,base)-.3*g
        sig=(round(dx*15),round(dy*12),round(dv*3),f.dashes,f.state,g)
        if mode==1:
            sig=(round(dx*8),round(dy*24),round(dv*2),round(f.vy))
        if sig not in best or best[sig][0]>cost:
            best[sig]=(cost,z,sig)
    rows=sorted(best.values(),key=lambda t:t[0])
    if mode==1:
        bins={}
        for row in rows:
            bins.setdefault((row[2][2],row[2][3]),row)
        rows=sorted(bins.values(),key=lambda t:t[0])+[r for r in rows if r not in bins.values()]
        if debug:
            s.log("bins",binlist=[(round(c,3),sig) for c,z,sig in rows[:28]])
        # A sub-pixel change at initial contact can flip a later wall
        # release. Preserve some alternate vertical phases per fast vx.
        if limit>10:
            speed=max(v[2][2] for v in rows) if rows else 0
            rows=[r for r in rows if r[2][2]>=speed-4]
            rows.sort(key=lambda r:(-r[2][3],abs(r[2][1]),r[0]))
    if debug:
        s.log("intercept",mark=mark,stage=stage,count=total,unique=len(rows),
              nearest=[(round(c,3),sig) for c,_,sig in rows[:6]])
    return [(c,z) for c,z,_ in rows[:limit]]


def descent(w,z,t,fast=False):
    k=w.k
    d=horiz(z[-1])
    u=next((j for j in range(len(z),t) if w.fr[j].vy is not None and w.fr[j].vy>=155),t-9)
    for delay in ((3,0,5) if fast else (3,0,2,5,7)):
        for coast in ((4,3,5,0) if fast else (4,3,5,2,6,0)):
            h=z+(d,)*delay+("",)*coast
            if len(h)>u:
                continue
            for gain in ((1,) if fast else (1,2)):
                yield h+(d+"D",)*(u-len(h))+k[u+gain:t]


def gravity(w,z,t):
    d=horiz(z[-1]) or horiz(w.k[t])
    if not d:
        return
    yield z
    a=next((j for j in range(t-1,max(0,t-22),-1) if (w.fr[j].vy or 0)<155),t-15)
    if len(z)<=a+2:
        return
    n=len(z)-a
    for h in range(n+1):
        yield z[:a]+(d,)*(n-h)+(d+"D",)*h
        yield z[:a]+(d+"D",)*h+(d,)*(n-h)
    for h in range(1,min(n-2,7)):
        for last in (1,2):
            for gap in (1,2):
                if h+gap+last<=n:
                    yield z[:-h-gap-last]+(d+"D",)*h+(d,)*gap+(d+"D",)*last


def paired_descent(w,front,t,until,debug):
    # Transfer promising coast patterns across nearby release heights.
    h=len(front[0][1])
    trials=(p for _,z in front[:2] for p in descent(w,z,t,fast=True))
    top=intercept(w,trials,t,until,"drift",limit=4,mode=2,debug=debug)
    if not top:
        return []
    suffixes=list(dict.fromkeys(v[h:] for c,v in top))[:2]
    trials=(z+suffix for _,z in front for suffix in suffixes)
    measured=intercept(w,trials,t,until,"transfer",limit=5,mode=2,debug=debug)
    return [(c,z) for c,z in measured if c<=measured[0][0]+.6]


def quick_fall(w,z,t):
    d=horiz(z[-1]) or horiz(w.k[t])
    if not d:
        return
    a=next((j for j in range(t-1,max(0,t-22),-1) if (w.fr[j].vy or 0)<155),t-15)
    n=len(z)-a
    for h in range(n+1):
        yield z[:a]+(d,)*(n-h)+(d+"D",)*h


def relay(w,until,debug=False,deep=False):
    s=w.s
    for j,i,t in launches(w):
        if s.elapsed()>=until:
            break
        front=intercept(w,setoff(w,j,i,t),i+9,until,"push",limit=20 if deep else 8,mode=1,debug=debug)
        if not front:
            continue
        if deep:
            front=[(c,z) for c,z in front if c<front[0][0]+1.5][:12]
        if deep:
            drop=paired_descent(w,front,t,until,debug)
        else:
            pool=(p for _,z in front for p in descent(w,z,t))
            drop=intercept(w,pool,t,until,"drift",limit=4,mode=2,debug=debug)
        if not drop:
            continue
        mark=min(t+22,len(w.k))
        accelerations=quick_fall if deep else gravity
        pool=(q+w.k[t:mark] for _,z in drop for q in accelerations(w,z,t))
        carry=intercept(w,pool,mark,until,"fall",limit=108 if deep else 14,debug=debug)
        if not carry:
            continue
        roots=[z+w.k[mark:] for c,z in carry if c<9]
        if not roots:
            continue
        if deep and w.gates:
            if __package__:
                from .loomdeep import deepen
            else:
                from loomdeep import deepen
            test_gate(w,((z,("catch",)) for z in roots[:14]),until,"relay",debug,False)
            deepen(w,carry,mark,t,until,debug)
            continue
        def gen():
            es=edges(w.k)
            a=next((q for q in es if q>t and project(w.k[q],2)),len(w.k))
            u=next((q for q in es if q>a and dash(w.k[q])),len(w.k))
            for z in roots:
                yield z,("catch",)
            if not 8<=u-a<=38 or u>=len(w.k) or not valid(w.k,a,u):
                return
            b=next((q for q in es if q>a and not project(w.k[q],2)),u)
            if b>=u-2:
                return
            d=horiz(w.k[b]) or horiz(w.k[a])
            for delta in (1,0,-1):
                for lift in (0,1,-1,2):
                    for press in (2,0,1,3,4,6):
                        for z in roots[:7]:
                            v=b+lift
                            n=u-v-delta-press
                            if n<0 or v<=a:
                                continue
                            prefix=z[:a+len(z)-w.n]+w.k[a:min(b,v)]+(w.k[b-1],)*max(0,lift)
                            p=prefix+(d,)*n+(d+"D",)*press+w.k[u:]
                            yield p,("relaunch",delta,lift,press)
        if w.gates:
            test_gate(w,gen(),until,"relay",debug,False)
