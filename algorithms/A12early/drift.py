"""Shorten an airborne interval, then match the remaining dash contacts."""
from collections import Counter
from itertools import islice
from optimize import axis,dist,paint,safe,runs


def launch(w):
    # A short dash ending in a jump can accept charged steering earlier.
    # Reposition the next jump independently from the second dash.
    k,f = w.k,w.f
    for a,b in zip(w.dashes,w.dashes[1:]):
        if not 10<=b-a<=50 or not safe(k[a:b]):
            continue
        h = next((i for i in range(a+3,b) if f[i][5]!="Dash"),b)
        if h>=b-4 or abs(f[h][3])<230 or f[h][4]>=0:
            continue
        jump = next((j for j in range(h+1,b) if f[j][4]<-90 and f[j][4]<f[j-1][4]-55),None)
        if jump is None:
            continue
        d = "R" if f[h][3]>0 else "L"
        start = a
        while start and a-start<6 and set(k[start-1])<=set("LRD"):
            start-=1
        for pre in (start,a,h):
            for side in (True,False):
                r = list(k)
                for i in range(pre,jump):
                    if side or not a<=i<h:
                        r[i] = paint(k[i],"LR",d)
                for gain in (1,2,0,3):
                    for shift in (0,1,2,3,-1,-2,4):
                        if jump+shift<=h or jump+shift>=b-gain:
                            continue
                        for leave in (0,1,2,4,6,10):
                            head = tuple(r[:jump+shift]) if shift<0 else tuple(r[:jump])+(d,)*shift
                            left = b-gain-len(head)
                            hold = max(0,left-1-leave)
                            z = head+(k[jump],)+(d+"J",)*hold+(d,)*(left-hold-1)+k[b:]
                            yield z,b
                            if gain and leave and shift>=0 and pre==start and side:
                                i = b-gain
                                for off,dir in ((-1,""),(0,""),(-1,"L" if d=="R" else "R")):
                                    j = i+off
                                    p = z[:j]+(paint(z[j],"LR",dir),)+z[j+1:]
                                    yield p,b
                                if leave>1:
                                    yield z[:i-1]+(paint(z[i-1],"LR",""),paint(z[i],"LR",""))+z[i+1:],b


def controls(k,f,a,b,drop=1):
    """Flatten vertical releases; vary the last down edge and take up slack."""
    fast = [j for j in range(a,b) if f[j][4]>=140]
    if not fast or fast[-1]<b-18:
        return
    h = next((i for i in range(fast[-1]-1,a,-1) if f[i][4]<110),a)+1
    if b-h<=drop or not safe(k[h:b]):
        return
    p = k[:b-drop]
    width = min(24,b-h-drop)
    for off in range(width+1):
        yield p[:h]+tuple(paint(x,"UD","D" if i<b-drop-off else "") for i,x in enumerate(p[h:],h))
    for i in range(h,b-drop):
        yield p[:i]+(paint(p[i],"UD","" if "D" in p[i] else "D"),)+p[i+1:]


def steer(z,w,a,b):
    f = w.f
    i = len(z)
    # The horizontal impulse from a single tap can persist to the next wall.
    sign = "R" if f[b-1][1]>=f[a][1] else "L"
    opp = "L" if sign=="R" else "R"
    earliest = max(a,i-92)
    for l,h,k in runs(z[earliest:i]):
        l+=earliest
        h+=earliest
        if not safe((k,)) or any(t in k for t in "XCZV"):
            continue
        if axis(k)!=sign:
            for j in range(1,min(h-l,6)+1):
                yield z[:h-j]+(paint(k,"LR",sign),)*j+z[h:]
            for j in (l,h-1):
                yield z[:j]+(paint(k,"LR",opp),)+z[j+1:]
        elif h-l>3:
            for j in (l,h-1,(l+h)//2):
                yield z[:j]+(paint(k,"LR",""),)+z[j+1:]
    for j in range(i-1,earliest,-1):
        if axis(z[j]) and not set(z[j])-set("LRUD"):
            yield z[:j]+(paint(z[j],"LR",""),)+z[j+1:]


def rebound(w,a,b):
    # At a rebound, the vertical contact offset survives the velocity reset.
    # Couple its crouch state with steering on both sides of the collision.
    k,f = w.k,w.f
    for t in range(max(1,a),b-8):
        if f[t][4]>-130 or f[t-1][4]<80 or f[t][5]!="Normal":
            continue
        d = "R" if f[b-1][1]>=f[t][1] else "L"
        gap = [j for j in range(t-1,max(a-1,t-40),-1) if not axis(k[j]) and abs(f[j][3])>100]
        posts = [j for j in range(t+2,b-3) if f[j][4]<130 and abs(f[j][3])>=80]
        if not posts or not gap:
            continue
        j = gap[0]
        for gain in (1,2):
            p = list(k[:b-gain])
            for i in range(t+1,len(p)):
                if f[i][4]>100:
                    p[i] = paint(p[i],"UD","D")
            for count in range(1,min(3,len(gap))+1):
                q = p.copy()
                for i in gap[:count]:
                    q[i] = paint(q[i],"LR",d)
                for hit in (t-1,t,t-2,t+1,None):
                    z = q.copy()
                    if hit is not None:
                        z[hit] = paint(z[hit],"UD","" if "D" in z[hit] else "D")
                    yield tuple(z)
                    for i in posts[::4]:
                        yield tuple(z[:i])+(paint(z[i],"LR",""),)+tuple(z[i+1:])


def trace(w,z,t,until,mark):
    if w.now()>=until:
        return
    rows = []
    for value,p in z:
        full = p+w.k[t:]
        if full in w.seen:
            continue
        w.seen.add(full)
        test = (full+w.tail)[:w.final+len(full)-w.n]
        rows.append((value,full,test))
    if not rows:
        return
    rs = w.s.batch([test for e,full,test in rows],"downstream")
    ends = Counter()
    for (v,full,test),r in zip(rows,rs):
        if r.get("warnings") or r.get("timeReset") or not r["frames"]:
            continue
        g = w.delta(w.final,r)
        f = r["frames"][-1]
        e = dist(f,w.f[w.final-1])
        ends[(r["stop"],r["count"])] += 1
        if (r["stop"]=="done" and e<26 or r["stop"]==w.s.m["terminal"][0]) and g>0:
            if w.s.offer(full+w.end,"drift"):
                return
    if mark:
        w.log("follow",dash=t,n=len(rs),ends=list(ends.items())[:10])


def flight(w,until):
    k = w.k
    for a,b in zip([0]+w.dashes,w.dashes):
        if w.now()>=until or w.s.best>w.base:
            break
        if b-a<20 or b+6>=len(k) or not safe(k[a:b]):
            continue
        t = b+6
        group = {}
        seen = set()
        def sample(gen):
            it = iter(gen)
            while w.now()<until:
                opts = []
                for z in it:
                    if z not in seen:
                        opts.append(z)
                        seen.add(z)
                    if len(opts)>=60:
                        break
                if not opts:
                    break
                rs = w.s.batch((p+k[b:t] for p in opts),"drift")
                for p,r in zip(opts,rs):
                    if r["stop"]!="done" or not r["frames"] or r.get("warnings"):
                        continue
                    f = r["frames"][-1]
                    if len(f)!=8 or w.delta(t,r)<1:
                        continue
                    e = dist(f,w.f[t-1])
                    sig = tuple(f[1:])
                    if sig not in group and e<20:
                        group[sig] = (e,p)
        sample(controls(k,w.f,a,b))
        sample(rebound(w,a,b))
        if not group:
            continue
        elite = sorted(group.values())
        trace(w,elite[:6],b,until,False)
        if w.s.best>w.base:
            return
        for i in range(2):
            z = elite[0][1]
            sample(steer(z,w,a,b))
            elite = sorted(group.values())
            trace(w,elite[:12],b,until,True)
            if w.s.best>w.base:
                return
            if elite[0][1]==z or elite[0][0]<.3:
                break
        w.log("drift",dash=b,count=len(seen),pool=len(group),best=round(elite[0][0],4))
