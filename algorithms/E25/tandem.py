"""Insert a dash before a jump chain and carry its speed across a transition."""
from optimize import paint,axis,safe,dist


def detect(w):
    k,f=w.k,w.f
    for a,b,c,d,e in zip(w.dashes,w.dashes[1:],w.dashes[2:],w.dashes[3:],w.dashes[4:]):
        if not (a>=9 and b-a>=28 and e+12<=w.n and "D" in k[a] and "U" in k[b] and "D" in k[c] and "D" in k[d]):
            continue
        if not axis(k[a]) or not axis(k[b]) or not axis(k[d]) or not axis(k[e]) or axis(k[b])!=axis(k[a]):
            continue
        chain=next((i for i in range(a+14,b-4) if all(set(x)&set("JK") for x in k[i:i+4])
                    and all(x!=y for x,y in zip(k[i:i+3],k[i+1:i+4]))),None)
        if not chain or not safe(k[a-9:b]):
            continue
        end=next((i for i in range(chain,b) if not set(k[i])&set("JK")),b)
        if end>=b-1 or not 3<=end-chain<=12:
            continue
        gate=next((i for i,t,_ in w.ev if c<i<d and t=="room"),None)
        entered=next((i for i,t,_ in w.ev if c<i<d and t=="entered"),None)
        if not gate or not entered or not c<gate<entered<d or not safe(k[c:e]):
            continue
        cut=next((i for i,t,_ in w.ev if b<i<c and t=="cutscene_end"),None)
        if not cut or not safe(k[cut:c]):
            continue
        wall=next((i for i in range(d+4,e-1) if "G" in k[i] and set(k[i])&set("JK")),None)
        if wall is None or e-wall<15 or abs(f[gate-1][3])<180:
            continue
        yield a,b,c,d,e,chain,end,cut,gate,entered,wall


def short(w,seq,label,until,n):
    seen=set()
    it=iter(seq)
    while w.now()<until and len(seen)<n and w.s.best==w.base:
        batch=[]
        for z in it:
            if z in seen:
                continue
            batch.append(z)
            seen.add(z)
            if len(batch)>=32 or len(seen)>=n:
                break
        if not batch:
            break
        for z,row in zip(batch,w.s.batch(batch,label)):
            if (row["stop"]=="done" and not row.get("warnings") and not row.get("timeReset")
                and row.get("time") and row.get("frames") and len(row["frames"][-1])==8):
                yield z,row["frames"][-1],row


def gather(w,seq,label,until,limit,score,n=5):
    pool={}
    for z,t,row in short(w,seq,label,until,limit):
        v=score(z,t,row)
        if v is not None:
            # Contact clips visible speed to zero. Do not merge the approach
            # inputs at a wall until the delayed boost has actually fired.
            sig=tuple(t[1:]),len(z),z[-12:] if label=="intercept" else None
            pool.setdefault(sig,(v,z,t))
            if (label=="refill" and v<2) or (label=="cross" and v<4):
                break
    elite=sorted(pool.values())
    w.log(label,n=len(elite),best=round(elite[0][0],3) if elite else None)
    return elite


def setup(w,a,b,chain,end,until):
    k,f=w.k,w.f
    d=axis(k[a])
    sign=1 if d=="R" else -1
    first=next((i for i in range(a+5,chain) if f[i][5]!="Dash"),None)
    if not first or not d:
        return []
    span=first-a+1
    def fills():
        # Sliding off a step: shorten directional and jump holds separately,
        # then test the measured dash reserve at the recovery tick.
        for lag in (1,0,2,-1,3):
            p=a+lag
            start=max(a-6,next((i for i in range(a-1,a-9,-1) if k[i]!=k[a-1]),a-8)+1)
            if p<=start:
                continue
            for release in range(min(6,p-start)+1):
                for steer in range(release,min(7,p-start+1)):
                    z=k[:start]+(k[a-1],)*(p-start-steer)+(paint(k[a-1],"LRG",""),)*(steer-release)
                    z+=("",)*release
                    yield z+(k[a],)*span
    def refill(z,t,row):
        if not t[6] or t[5]!="Normal":
            return
        g=f[first]
        return abs(t[1]-g[1])+abs(t[2]-g[2])+.1*abs(t[3]-g[3])
    options=gather(w,fills(),"refill",until,210,refill)
    def doubles():
        for _,z,t in options[:16]:
            if abs(t[1]-f[first][1])>16:
                continue
            for duration in (span,span-1,span+1,span+2,span-2,span+3,span+4):
                for jump in (d+"J",d+"DJ"):
                    yield z+(jump,)+(k[a],)*duration+k[chain:end]
    def carry(z,t,row):
        g=f[end-1]
        if t[3]*sign<=max(90,g[3]*sign) or abs(t[2]-g[2])>5 or not t[6]:
            return
        expected=(f[b-1][1]-t[1])*60/t[3]
        return 3*abs(t[2]-g[2])+.06*abs(t[4]-g[4])-.1*(t[3]-g[3])*sign+abs(expected-round(expected))
    return gather(w,doubles(),"double",until,180,carry)


def relaunch(w,head,b,cut,until):
    f,k=w.f,w.k
    d=axis(k[b])
    sgn=1 if d=="R" else -1
    def post():
        for _,z,t in head[:1]:
            frames=round((f[b-1][1]-t[1])*60/t[3])
            for n in (frames,frames+1,frames-1):
                if not 1<=n<=22:
                    continue
                for tap in range(min(n,6)+1):
                    yield z+(d,)*(n-tap)+(k[b-1],)*tap+k[b:cut]
    def score(z,t,row):
        if t[5]!=f[cut-1][5] or t[3]*sgn<=f[cut-1][3]*sgn:
            return
        if not any(e=="cutscene_end" for _,e,_ in row.get("events",[])):
            return
        x,y,u,v=f[cut-1][1:5]
        return abs(t[1]-x)+abs(t[2]-y)*2+.04*abs(t[4]-v)-.02*(t[3]-u)*sgn
    return gather(w,post(),"carry",until,190,score)


def across(w,head,c,d,cut,gate,entered,wall,until):
    k,f=w.k,w.f
    dir=axis(k[d])
    sign=1 if dir=="R" else -1
    def flight():
        for _,z,t in head[:1]:
            for shift in (-1,0,1):
                for held in (1,2,3):
                    h=c-cut+shift-held
                    if h<0:
                        continue
                    pre=z+(dir,)*h+(dir+"J",)*held
                    for v in range(14,min(22,gate-c+1)):
                        yield pre+(k[c],)*v+(dir+"DJ",)
    def jump(z,t,row):
        if t[3]*sign<max(90,f[gate-1][3]*sign) or t[4]>-75 or not t[6]:
            return
        n=(f[wall-1][1]-t[1])*60/t[3]
        left=wall-len(z)-(entered-gate)-3
        return abs(n-left)*1.8+abs(t[2]-f[wall-1][2])*.15-.08*(t[3]-f[gate-1][3])*sign
    leaps=gather(w,flight(),"coast",until,420,jump)
    def bridge():
        for _,z,t in sorted(leaps,key=lambda x:-sign*x[2][3])[:24]:
            for lag in (1,0,2,3):
                p=z+(z[-1],)*lag
                if sign*(t[1]+lag*t[3]/60-f[gate-1][1])>3:
                    continue
                # Three hit-stop inputs and the number of travel frames
                # predicted to reach the old edge. Allow one frame of slip.
                cross=max(5,4+round((f[gate-1][1]-t[1])*60/t[3]-lag))
                for width in (cross,cross+1,max(5,cross-1)):
                    q=p+(dir+"X",)*width+k[gate:entered]
                    n=wall-len(q)
                    if not 0<=n<18:
                        continue
                    yield q+(dir+"X",)*n
    def landed(z,t,row):
        events=[i-w.s.origin for i,e,_ in row.get("events",[]) if e=="entered"]
        if not events or t[3]*sign<=f[wall-1][3]*sign or w.delta(wall,row)<=0:
            return
        x,y=f[wall-1][1:3]
        return 2*abs(t[1]-x)+abs(t[2]-y)
    return gather(w,bridge(),"cross",until,220,landed)


def carryout(w,pre,wall,e,until):
    k,f,s=w.k,w.f,w.s
    d=axis(k[e])
    back="L" if d=="R" else "R"
    g=next((i for i in range(wall+3,e) if "G" in k[i] and "G" not in k[i-1]),None)
    if g is None:
        return
    hit=next((i for i in range(g,e) if abs(f[i][3])<2),None)
    if hit is None:
        return
    second=next((i for i in range(hit+1,e) if not set(k[i])&set("JK")),None)
    if second is None or second>=e-1:
        return
    def flight():
        for _,z,t in pre[:1]:
            for delay in (0,1,-1):
                start=hit-1+delay
                for release in range(0,7):
                    for free in ("J",""):
                        if start-wall-release>=2:
                            yield z+(k[wall],)*(start-wall-release)+(free,)*release+(k[g],)
    sign=1 if d=="R" else -1
    def hitwall(z,t,row):
        if abs(t[1]-f[hit][1])>4 or t[4]>-80 or not t[6]:
            return
        goal=f[len(z)-1]
        # Position relative to the actual wall matters, not the airborne
        # reference velocity one tick before the mother hit that wall.
        return abs(t[1]-f[hit][1])+abs(t[2]-goal[2])+.04*abs(t[3]-f[hit][3])
    mid=gather(w,flight(),"intercept",until,270,hitwall)
    # A quicker approach should touch the same wall earlier, without changing
    # its height. Preserve alternate release timings at that contact.
    def order(opt):
        v,z,t=opt
        return v+.12*abs(t[2]-f[hit][2])+.30*(len(z)-hit)
    mid=sorted(mid,key=order)
    def retreat():
        for wait in (0,1,-1):
            for _,z,t in mid[:30]:
                release=second+wait
                for neutral in range(0,min(release-len(z),10)+1):
                    pre=z+("K",)*neutral+(d+"K",)*(release-len(z)-neutral)
                    yield pre+(d,)*(e-1-len(pre))
    def high(z,t,row):
        if abs(t[1]-f[e-2][1])>18 or abs(t[2]-f[e-2][2])>8 or t[3]*sign<450:
            return
        g=f[e-2]
        return .4*abs(t[1]-g[1])+abs(t[2]-g[2])+abs(t[4]-g[4])*.03+abs(t[3]-g[3])*.012
    final=gather(w,retreat(),"crest",until,108,high)
    def launch():
        for _,z,t in final[:12]:
            for chord in (k[e-1],back+"DJ","DJ",back+"J"):
                yield z+(chord,)+k[e:e+12]
    def cost(z,t,row):
        if w.delta(len(z),row)<1:
            return
        return dist(t,f[len(z)-1])
    tail=gather(w,launch(),"brake",until,360,cost)
    for cost,z,fr in tail[:12]:
        if w.now()>=until:
            break
        if cost<25 and len(z)<=w.n and s.offer(z+k[len(z):]+w.end,"tandem"):
            return True


def tandem(w,until):
    for a,b,c,d,e,chain,end,cut,gate,entered,wall in detect(w):
        w.log("ramp",dash=[a,b,c,d,e],chain=[chain,end],cut=cut,gate=gate,wall=wall)
        start=setup(w,a,b,chain,end,until)
        middle=relaunch(w,start,b,cut,until)
        pre=across(w,middle,c,d,cut,gate,entered,wall,until)
        if pre and carryout(w,pre,wall,e,until):
            return True
    return False
