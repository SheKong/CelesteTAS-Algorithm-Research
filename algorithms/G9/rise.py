"""Incremental wall climb -> bounce -> hyper -> late exit. Uses E2 Search."""
from itertools import islice
from optimize import paint,axis,safe,dist


def sites(w):
    k,f=w.k,w.f
    for u,a,b,c in zip(w.dashes,w.dashes[1:],w.dashes[2:],w.dashes[3:]):
        if u<12 or not (14<a-u<=54 and 10<=b-a<=42 and c-b>=14):
            continue
        if "U" not in k[u] or "D" not in k[b] or "D" not in k[c]:
            continue
        if not all(set(k[i])&set("XCZV") for i in (u,a,b,c)):
            continue
        climb=next((i for i in range(u-1,max(-1,u-55),-1) if f[i][5]=="Climb"),None)
        if climb is None or u-climb<13 or not safe(k[climb:]):
            continue
        r=next((i for i in range(u+4,a) if f[i][5]!="Dash"),None)
        if not r or r-u<5 or f[r][4]>-160 or a-r<10:
            continue
        j=next((i for i in range(r+5,a) if f[i][4]<-70 and abs(f[i][4]-f[i-1][4])>50
                and set(k[i])&set("JK")),None)
        h=next((i for i in range(a+4,b) if f[i][5]!="Dash"),None)
        if not j or not h or abs(f[h][3])<230 or f[h][4]>=0:
            continue
        t=next((i for i in range(h+1,b) if f[i][4]<-90 and f[i-1][4]-f[i][4]>55),None)
        gate=next(((i,d) for i,e,d in w.ev if e=="room" and w.n<=i<w.n+14 and 4<=i-c<=16),None)
        if t and gate and w.n>=c+4:
            yield climb,u,r,j,a,h,t,b,c,*gate


def batches(w,gen,until,label,cap,size=36,gate=False):
    seen=set()
    it=iter(gen)
    while w.now()<until and len(seen)<cap and w.s.best==w.base:
        batch=[]
        for p in it:
            if p not in seen:
                batch.append(p)
                seen.add(p)
            if len(batch)>=size or len(seen)>=cap:
                break
        if not batch:
            break
        for z,row in zip(batch,w.s.batch(batch,label,gate=gate)):
            if (row.get("time") and row["stop"] in ("done","room") and row.get("frames") and
                    len(row["frames"][-1])==8 and not row.get("warnings") and not row.get("timeReset")):
                yield z,row["frames"][-1],row


def before(w,climb,u,r):
    k,f=w.k,w.f
    high=next((i for i in range(u-1,u-13,-1) if f[i][4]<=-100),u-12)
    jump=next((x for x in "JK" if x in k[high]),"J")
    back="L" if f[r][3]<0 else "R"
    for delay in (2,1,3,0,4):
        root=k[:climb+1]+(k[climb],)*delay+k[climb+1:u-delay]
        for hold in (2,1,3,0,4):
            v=list(root)
            for i in range(high+1+delay,min(u,high+hold+1+delay)):
                v[i]=paint(v[i],"JK",jump)
            part=(k[u],)*(r-u-1)+(k[r],)*3
            yield tuple(v)+part
            for direction in (back,"","R" if back=="L" else "L"):
                for tap in range(1,11):
                    i=u-tap
                    if axis(v[i])!=direction:
                        yield tuple(v[:i])+(paint(v[i],"LR",direction),)+tuple(v[i+1:])+part


def clearance(w,climb,u,r,j,a,h,until):
    k,f=w.k,w.f
    d="R" if f[h][3]>0 else "L"
    opp="L" if d=="R" else "R"
    g=f[r+1]
    origins=[]
    for z,t,row in batches(w,before(w,climb,u,r),until,"rise.in",288):
        if t[5]!=g[5] or abs(t[3]-g[3])>45 or abs(t[4]-g[4])>40:
            continue
        if t[2]<g[2]-1.5 and abs(t[1]-g[1])<3.5:
            origins.append(z)
            break
    if not origins:
        return []
    def launch():
        for z in origins:
            for i in (j,j-1,j+1):
                if i>=a:
                    continue
                q=z+k[len(z):i]
                for span in (0,1,2,3,4):
                    v=q[:-span]+tuple(paint(x,"LR",d) for x in q[-span:]) if span else q
                    yield v+(k[j],)+(d,)*(a-i-1)+k[a:h+2]
                    p=i-span-1
                    yield v[:p]+(paint(v[p],"LR",opp),)+v[p+1:]+(k[j],)+(d,)*(a-i-1)+k[a:h+2]
    g=f[h+1]
    sign=1 if d=="R" else -1
    scores={}
    def evaluate(seq):
        for z,t,row in batches(w,seq,until,"rise.out",108):
            if t[5]!=g[5] or abs(t[3]-g[3])>50 or w.delta(h+2,row)<0:
                continue
            val=(g[1]-t[1])*sign+.4*abs(t[2]-g[2])+.025*abs(t[3]-g[3])+.05*abs(t[4]-g[4])
            if val<-.2:
                scores.setdefault(tuple(t[1:]),(val,z,t))
    evaluate(launch())
    def optimize(elite):
        for val,z,t in elite[:5]:
            for i in range(j-6,a):
                for direction in (d,opp,""):
                    yield z[:i]+(paint(z[i],"LR",direction),)+z[i+1:]
    evaluate(optimize(sorted(scores.values())))
    keep=[]
    for cost,z,t in sorted(scores.values()):
        if all(abs(t[1]-y[1])+2*abs(t[2]-y[2])>.3 for _,y in keep):
            keep.append((z,t))
        if len(keep)>=2:
            break
    return keep


def rolls(w,head,a,h,t,b,c):
    k,f=w.k,w.f
    d="R" if f[h][3]>0 else "L"
    opp="L" if d=="R" else "R"
    # Delay the hyper by one movement tick. Sweep the time to land and
    # the brake before a second ground boost independently.
    for late in (1,0,-1):
        for delay in (2,1,0,3):
            j=t+late+delay
            if not h+late+3<j<b+late:
                continue
            for held in (2,1,3):
                for z,fr in head:
                    for brake in (1,2,3,4,0):
                        run=j-h-late-held-brake-1
                        if run<0:
                            continue
                        root=z[:a+min(0,late)]+(d,)*max(0,late)+k[a:h]
                        q=root+(d+"J",)*held+(d,)*run+("",)*brake+(d,)
                        q+=(d+"DJ",)+("",)*(b+late-j-1)
                        for end in (c-1,c-2,c-3):
                            n=end-len(q)
                            if end>=w.n-1 or n<14:
                                continue
                            for span in (0,1,2,3,4):
                                mid=(paint(k[b],"LR",opp),)*span
                                yield q+(k[b],)*(n-span-1)+mid+(k[b],k[c-1])+(k[c],)*(w.n-2-end)


def rise(w,until):
    """Try a vertical launch regrouping on a fresh E2 Search after improvement."""
    s=w.s
    for climb,u,r,j,a,h,t,b,c,e,dest in sites(w):
        head=clearance(w,climb,u,r,j,a,h,until)
        if not head or w.now()>=until:
            continue
        tail=w.tail[:e-w.n]
        goal=w.f[e-1]
        plans=(p+tail for p in rolls(w,head,a,h,t,b,c))
        done=set()
        for z,f,row in batches(w,plans,until,"rise.exit",420,gate=True):
            if row["stop"]!="room" or row["detail"]!=dest or row["count"]!=e-1 or w.delta(e,row)<=0:
                continue
            sig=tuple(f[1:])
            if sig in done or dist(f,goal)>22:
                continue
            done.add(sig)
            if w.now()>=until:
                break
            p=z[:w.n-1]
            w.check([(0,0,p,e,1)],"rise")
            if s.best>w.base:
                return True
    return False
