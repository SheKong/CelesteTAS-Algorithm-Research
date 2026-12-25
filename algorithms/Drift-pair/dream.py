"""Measure the signed clock and landing error at a dream exit before repairing it."""
from collections import Counter
from itertools import groupby, islice
import math
from special import controls,err,change,runs,Events

TICK=170000


def starts(w):
    f,k=w.f,w.k
    for d in w.dash:
        h=next((i for i in range(d+1,min(w.end,d+18)) if f[i].state=="DreamDash"),None)
        if h is None:continue
        b=next((i for i in range(h+1,w.end) if f[i].state!="DreamDash"),None)
        if not b or b<d+5 or b+3>=w.end:continue
        g=next((i for i in w.dash if i>=b),min(w.end,b+53))
        if g+1<w.end and f[g].state=="Dash" and g==b:continue
        a=max(0,d-9)
        if controls(k,a,min(g+1,w.end)):yield d,h,b,g


def inputs(w,d,h,b,g):
    k,f=w.k,w.f
    back=max(0,d-8)
    last=max((i+1 for i in range(back,d) if f[i].state!="Normal"),default=back)
    original=k[d]
    jump=next((x for x in "JK" if x in k[b]),"J")
    toward="R" if f[b-1].vx>0 else "L"
    seen=set()
    for shift in (0,-1,1,-2,2):
        edge=d+shift
        if edge<last or edge<0:continue
        for boost in ("Z","X","V","C"):
            if edge and boost in k[edge-1]:continue
            chord=change(original,"XCZV",boost)
            for off in (0,1,2,4,6,8):
                a=max(last,edge-off)
                for before in ("","D","L","R",None):
                    if not off and before!="":continue
                    prefix=list(k[:d]+k[d-1:d]*max(0,shift))[:edge]
                    if len(prefix)!=edge:continue
                    if before is not None:
                        for i in range(a,edge):
                            prefix[i]=change(prefix[i],"UD" if before=="D" else "LR",before)
                    z=tuple(prefix)+(chord,)*(max(h-edge+1,4))
                    if z in seen:continue
                    seen.add(z)
                    # Ask for enough inputs to observe both early and late exits.
                    plan=z+k[len(z):b+6]
                    if len(plan)>=b:yield plan


def exits(w,times,until):
    s=w.s
    d,h,b,g=times
    strikes={}
    trials=0
    for z,r in s.batch(islice(inputs(w,*times),205),"drift.seed",until,rows=max(0,h-6)):
        trials+=1
        if r.warnings or r.time_reset or not r.frames or not r.times:continue
        fr=r.frames
        offset=(r.count or len(fr))-len(fr)
        p=next((i for i in range(1,len(fr)) if fr[i-1].state=="DreamDash" and
                fr[i].state!="DreamDash" and i+offset>=b-7),None)
        if p is None:continue
        f=fr[p-1]
        if f.x is None or f.y is None:continue
        edge=offset+p
        lead=(s.record.times[b-1]-r.times[p-1])//TICK
        if lead< -2 or lead>7:continue
        cost=err(f,w.f[b-1])
        if cost>39:continue
        key=(lead,round(f.x,3),round(f.y,3),round(f.vx,1),round(f.vy,1))
        strikes.setdefault(key,(cost,lead,z[:edge]))
    s.log("strike",d=d,b=b,g=g,trials=trials,exits=len(strikes),
          lead=Counter(lead for _,lead,z in strikes.values()))
    return sorted(strikes.values(),key=lambda x:x[0]-x[1]*3)


def adjust(w,times,front):
    d,h,b,g=times
    k,f=w.k,w.f
    for cost,lead,head in front:
        for dt in (0,1,-1):
            seed=k[b:g]
            if dt<0 and not seed:continue
            append=seed[:1]*dt if dt>0 else ()
            yield head+append+seed[max(0,-dt):]+k[g:],g+18
            if len(seed)>1:
                for key in ("J","K",change(seed[0],"G","G"),"RJ","LJ",""):
                    yield head+(key,)+seed[1:]+k[g:],g+18


def correct(w,times,member):
    d,h,b,g=times
    k,f=w.k,w.f
    cost,lead,head=member
    spans=list(runs(k,b,g))
    axis="R" if f[b-1].vx>=0 else "L"
    for i,j,x in sorted(spans,key=lambda q:("G" not in q[2],q[0])):
        for other in sorted(spans,key=lambda q: (not set(q[2])&set("JK"),-q[0])):
            l,r,y=other
            if l<j or r-i>58:continue
            for shift in (1,2,-1,-2,3):
                if j+shift<i:continue
                for target in ("",y,change(y,"JKG",""),axis,axis+"J",k[l-1]):
                    for gain in (1,2):
                        want=g-b+(b-len(head))-gain
                        stem=k[b:i]+(x,)*(j-i+shift)+k[j:l]
                        remain=want-len(stem)-len(k[r:g])
                        if remain<0 or abs(remain-(r-l))>6:continue
                        yield head+stem+(target,)*remain+k[r:],g+12
                        if remain!=r-l:
                            body=stem+(target,)*(r-l)+k[r:g]
                            n=len(body)-want
                            if 0<n<4 and g+n<=w.end:
                                yield head+body+k[g+n:],g+12
                            if -4<n<0:
                                yield head+body+(k[g-1],)*(-n)+k[g:],g+12


def mix(its):
    active=list(its)
    while active:
        for gen in active.copy():
            rows=list(islice(gen,8))
            if not rows:active.remove(gen)
            yield from rows


def drive(s,repair):
    w=Events(s)
    sites=list(starts(w))
    s.log("eligible",windows=len(sites))
    if not sites:return
    start=s.elapsed()
    by=lambda q:start+q*(s.limit-start)
    queue=[]
    for times in sites:
        if s.elapsed()>=by(.47):break
        options=exits(w,times,by(.47))
        winners,wait=[],[]
        for row in options:
            if row[1]>0:winners.append(row)
            elif row[0]>.001:wait.append(row)
        keep=winners[:7]+wait[:3]
        if w.search(adjust(w,times,keep),"drift.base",by(.48)):return
        queue.extend((times,x)for x in keep)
    s.log("post",front=len(queue),offer=len(s.history))
    if repair and queue:
        gen=mix([correct(w,times,x)for times,x in queue])
        if w.search(gen,"drift.join",s.limit):return
    elif not repair:
        # Explore more direct release times under the same overall deadline.
        def singles():
            for times,(_,_,head)in queue:
                _,_,b,g=times
                for i in range(b,g):
                    for key in ("","J","K","RJ","LJ","RG","LG"):
                        for count in (1,2,4,6):
                            if i+count<=g:
                                yield head+w.k[b:i]+(key,)*count+w.k[i+count:],g+12
        w.search(singles(),"drift.one",s.limit)
    s.log("diagnostics",outcomes=w.phases)
