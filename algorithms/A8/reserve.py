"""Event-local adjustments for delayed contacts and subpixel approach variety."""
from itertools import product,islice
from collections import Counter
from cuprelay import controls,err,change,runs,TICK


def entered(f,i):
    return i>0 and f[i].vy < -70 and f[i-1].vy > f[i].vy+45 and f[i].state=="Normal"


def phases(w):
    k,f=w.k,w.f
    for a,b in zip(w.dash,w.dash[1:]):
        coast=next((i for i in range(a+1,b) if f[i].state!="Dash"),None)
        if not coast or b-coast<19 or not set(k[b])&set("LR"):continue
        if "U" in k[b] or "D" in k[b] or not controls(k,a,b+1):continue
        bounce=next((i for i in range(coast,b) if entered(f,i)),None)
        if bounce and f[b-1].vy<0:
            wall=next((i for i in range(b+5,min(w.end-1,b+94)) if "G"in k[i] and set(k[i])&set("JK")
                       and "G" in k[i+1]),None)
            if wall is not None:yield a,b,bounce,wall


def setup(w,limit):
    k,f=w.k,w.f
    for b in reversed(w.dash):
        if b+15>limit or b<24 or f[b-1].vy<175:continue
        last=[d for d in w.dash if d<b]
        if not last or b-last[-1]<27:continue
        a=last[-1]
        fast=next((i for i in range(a,b) if f[i].state=="Normal" and f[i].vy>=155),None)
        if not fast or "D" not in k[fast] or not controls(k,a,b):continue
        face="R" if f[b-1].vx>=0 else "L"
        brake=b-1
        while brake>a and face not in k[brake-1]:brake-=1
        if b-brake<1 or b-brake>6:continue
        pairs=[]
        for j in reversed(last):
            if b-j>155:break
            i=j
            while i>0 and i>j-8 and f[i-1].state=="Normal" and f[i-1].vy>140:i-=1
            if i<j and controls(k,i,j):pairs.append((i,j))
        for i,j in pairs:
            for span in (j-i,1,2,3):
                if span>j-i:continue
                z=list(k)
                for t in range(j-span,j):z[t]=change(z[t],"UD","D")
                for dh,dx,track in product((1,0,2,-1,3,-2),(-2,-1,-3,-4,-5,0),("U","","D")):
                    edge=fast+dh
                    if edge>=brake-5:continue
                    u=z.copy()
                    u[edge]=change(u[edge],"UD",track)
                    if dx:
                        u[brake+dx],u[b-1]=u[b-1],u[brake+dx]
                    yield tuple(u)


def unique(seq):
    seen=set()
    for x in seq:
        if x not in seen:
            seen.add(x)
            yield x


def probe(w,seq,at,stage,until,cap):
    s=w.s
    it=islice(unique(seq),cap)
    while s.elapsed()<until:
        group=list(islice(it,32))
        if not group:break
        for z,(_,r) in zip(group,s.batch((p[:at] for p in group),stage,until,size=32)):
            if not r.last or r.last.x is None or not r.time or r.warnings or r.stop!="done" or r.time_reset:continue
            yield z,r.last,r.time


def modes(w,a,until):
    bucket={}
    ref=w.f[a-1]
    for z,f,t in probe(w,setup(w,a),a,"reserve",until,470):
        if w.s.record.times[a-1]!=t:continue
        delta=err(f,ref)
        if .0005<delta<3:
            sig=(round(f.x-ref.x,3),round(f.y-ref.y,3),round(f.vx,2),round(f.vy,2))
            bucket.setdefault(sig,(delta,z))
    w.s.log("reserve",count=len(bucket),sample=list(bucket)[:8])
    sign=1 if ref.vx>=0 else -1
    return [bucket[k][1] for k in sorted(bucket,key=lambda k:(-sign*k[0],abs(k[1]),k[1]))[:8]]


def middle(w,k,a,b,bounce):
    # Align the next encounter first, then choose dash variants independently.
    fast=next((i for i in range(a,bounce) if w.f[i].state=="Normal" and w.f[i].vy>=145),None)
    if fast is None:return
    for lag,duck,hold,brake in product((1,0,-1,2),(False,True),(0,1,2,3),(4,5,3,6,2,7,0,-1,1,-2)):
        j=fast+brake
        if j<=a or j>=bounce-hold:continue
        m=list(k)
        for i in range(j,bounce-hold):m[i]=change(k[i],"UD","D")
        if duck:
            m[a]=change(k[a],"XCZV","Z" if set(k[a])&set("XC") else "X")
        else:
            m[a]=change(k[a],"XCZV","X" if "X" not in k[a] else "C")
        for i in range(min(b,b+lag),max(b,b+lag)):
            m[i]=k[b-1] if lag>0 else k[b]
        yield tuple(m)


def reach(w,k,b,wall):
    f=w.f
    # The last transient jump before grabbing a wall may be buffered.
    spans=[(i,j,x)for i,j,x in runs(k,b,wall) if set(x)&set("JK") and "G" not in x]
    if not spans:return
    left,right,chord=spans[-1]
    direction="R" if f[left].vx>=0 else "L"
    if left<=b+6 or wall-right<3:return
    for offset,length in product((-1,0,1,-2,2), (3,2,4,1,5,0)):
        z=list(k)
        for i in range(left-2,right+2):
            z[i]=change(z[i],"JK","")
        for i in range(left+offset,left+offset+length):
            z[i]=direction+"J"
        for h in (3,4,2,5,0):
            u=z.copy()
            for i in range(right,right+h):
                u[i]=direction+"J"
            for parity in ("K","J"):
                for i in range(left+max(0,offset),right):
                    u[i]=direction+parity
                if right-left>=3:
                    v=u.copy()
                    v[(left+right)//2]=direction
                    yield tuple(v)
                yield tuple(u)


def release(w,k,wall,gate):
    face="R" if w.f[gate-1].vx>0 else "L"
    edge=wall
    while edge<gate and "G" in k[edge]:edge+=1
    landing=next((i for i in range(edge+1,gate) if entered(w.f,i) or w.f[i].on_ground),None)
    if not landing:return
    hold=next((j-landing for j in range(landing+1,gate) if "J" not in k[j]),1)
    times=tuple(dict.fromkeys((hold,hold-1,hold+1,hold+2,3,5,8,1)))
    for d,shift,n,stop in product((1,2), (1,0,-1,-2),times,(1,0,2,3)):
        if n<=0:continue
        if edge+d>landing:continue
        start=landing+shift
        if start<=edge or start+n>=gate:continue
        x=k[:edge]+k[edge+d:]
        m=list(x)
        for i in range(landing-3,gate-d):
            m[i]=face+("J" if start<=i<start+n else "")
        for i in range(edge,edge+stop):m[i]=""
        yield tuple(m),gate+24


def early(w,options,wall,gate,until):
    # Crossing at the same speed does not imply the inventory after a transition
    # will agree. Require a short unchanged continuation, not nearest top ten.
    s=w.s
    dest=min(len(w.f),gate+134)
    if dest<=gate:return False
    seq=(k for start in options for k,_ in islice(release(w,start,wall,gate),4))
    it=unique(seq)
    while s.elapsed()<until:
        batch=list(islice(it,48))
        if not batch:break
        plans=[(k+s.tail[:max(0,dest-w.end)])[:dest+len(k)-w.end] for k in batch]
        for k,(_,r)in zip(batch,s.batch(plans,"postgate",until,size=48)):
            if r.time_reset or r.warnings or not r.time or r.time>=s.record.times[dest-1]:continue
            if r.stop!="done" and r.stop!=s.m["terminal"][0]:continue
            if r.stop=="done" and err(r.last,w.f[dest-1])>40:continue
            if s.offer(k,"postgate"):return True
    return False


def run(w,until,neutral=True):
    s=w.s
    for a,b,bounce,wall in phases(w):
        gate=next((i-s.a-s.start.frame for i,t,z in s.record.events if t=="room" and
                   wall+8<i-s.a-s.start.frame<min(w.end+1,wall+95)),None)
        if not gate or not controls(w.k,a,gate):continue
        alts=modes(w,a,until) if neutral else []
        target=min(b+21,wall)
        finals={}
        for zi,z in enumerate(alts+[w.k]):
            if s.elapsed()>=until:break
            best={}
            for k,f,t in probe(w,middle(w,z,a,b,bounce),target,"impact",until,144):
                d=err(f,w.f[target-1])
                if d>32 or d<.001:continue
                sig=(round(f.x,2),round(f.y,2),round(f.vx,1),round(f.vy,1))
                best.setdefault(sig,(d,k))
            # The same-speed neighborhood overrepresents low-displacement shadows.
            # Round-robin by impact velocity and vertical side of the contact.
            bins={}
            ref=w.f[target-1]
            for sig,(cost,k)in best.items():
                key=(round(sig[2]-ref.vx),sig[1]<ref.y)
                bins.setdefault(key,[]).append((cost,k))
            fronts=[item for group in bins.values()for item in group[:2]]
            s.log("impact",a=a,b=b,bounce=bounce,wall=wall,gate=gate,kept=len(fronts),bank=len(alts),zi=zi)
            for _,mid in fronts:
                if s.elapsed()>=until:break
                fresh=[]
                for k,f,t in probe(w,reach(w,mid,b,wall),wall+2,"grasp",until,96):
                    d=err(f,w.f[wall+1])
                    if d>28:continue
                    sig=(round(f.x,3),round(f.y,3),round(f.vx,1),round(f.vy,1))
                    if sig in finals:continue
                    finals[sig]=(d,k)
                    fresh.append(k)
                # Interleave one early-release test per posture before refinements.
                if fresh and early(w,fresh,wall,gate,until):
                    return True
        s.log("grasp",kept=len(finals),best=[(round(v[0],3),key)for key,v in sorted(finals.items(),key=lambda x:x[1][0])[:6]])
        seq=[release(w,z,wall,gate)for _,z in list(finals.values())[:90]]
        def weave():
            while seq:
                for stream in seq.copy():
                    val=next(stream,None)
                    if val is None:seq.remove(stream)
                    else:yield val
        if w.search(weave(),"arrival",until):return True
    return False
