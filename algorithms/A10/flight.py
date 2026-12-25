"""Contact-relative flight mutations. Ordinary controls and real replay only."""
from collections import Counter
from itertools import islice

if __package__:
    from .motion import dash, edges, horiz, steer
    from .search import gap, fingerprint, TICK
    from .weft import project, valid
else:
    from motion import dash, edges, horiz, steer
    from search import gap, fingerprint, TICK
    from weft import project, valid


def airborne(w):
    """An external launch decouples the two sides of the contact.

    Resume propulsion slightly earlier; partner the contact edit with
    a retimed dash. Reduce horizontal friction on the long follow-through.
    """
    k,fr=w.k,w.fr
    es=edges(k)
    for i in range(2,len(k)):
        a,b=fr[i-1:i+1]
        if not (a.vy is not None and a.vy>25 and b.vy is not None and b.vy<-115
                and abs(a.vx or 0)>70 and not project(k[i],2)):
            continue
        u=next((q for q in es if i<q and dash(k[q])),len(k))
        if not 10<=u-i<=90 or u>=len(k):
            continue
        d="R" if a.vx>0 else "L"
        v=next((q for q in es if u<q and not dash(k[q])),len(k))
        if v-u<6 or not valid(k,max(i-25,0),v):
            continue
        push=max((q for q in es if q<i and horiz(k[q])==d and q and horiz(k[q-1])!=d),default=i)
        if i-push>36:
            push=i
        back=0
        while 0<push-back and back<5 and not dash(k[push-back-1]) and not project(k[push-back-1],2):
            back+=1
        for effort in reversed(range(back+1)):
            head=k[:push-effort]+tuple(steer(c,d) for c in k[push-effort:push])+k[push:i]
            for g in (2,1,3):
                for trade in (g//2,g,0):
                    for carry in ("",k[i],d):
                        for vertical in ("D",None,""):
                            if vertical is None:
                                body=k[i+1:u-trade]
                            else:
                                body=(d+vertical,)*(u-trade-i-1)
                            z=head+(carry,)+body+k[u+g-trade:]
                            yield z,("air",effort,g,trade)






def brake(k):
    """Steer the last approach independently on the two axes."""
    es=edges(k)
    d=next((j for j in reversed(es) if dash(k[j]) and j and not dash(k[j-1])),None)
    if not d:
        return
    a=next((j+1 for j in reversed(range(d)) if dash(k[j])),0)
    u=min(8,d-a)
    if u<2 or not valid(k,d-u,d):
        return
    for t in (0,1,2,3,4,5):
        if t>u:
            continue
        for shape in range(6):
            for n in range(1,u+1):
                y=list(k[d-u:d])
                for i in range(1,n+1):
                    v="D" if shape%2==0 else ""
                    if shape>=2 and i==(2 if shape<4 else 1):
                        v="" if v else "D"
                    y[-i]=horiz(y[-i])+v+project(y[-i],3)
                for i in range(1,t+1):
                    y[-i]=steer(y[-i],"")
                yield k[:d-u]+tuple(y)+k[d:],("brake",t,shape,n)




def test_gate(w,seq,until,label,debug=False,repair=True):
    s=w.s
    t,name=w.gates[0]
    if t<w.n or t>w.n+18:
        return
    fixed=w.mother[w.n:t]
    seen=set()
    obs={}
    stats=Counter()
    frontier={}
    def options():
        for z,p in seq:
            if not z or z in seen:
                continue
            seen.add(z)
            yield z+fixed+(fixed[-1] if fixed else z[-1],)*6,p
    it=options()
    while s.elapsed()<until:
        chunk=list(islice(it,28))
        if not chunk:
            break
        good=[]
        for (z,p),(_,r) in zip(chunk,s.batch((u for u,_ in chunk),label,until,gate=True)):
            stats[r.stop]+=1
            if debug and r.stop=="death":
                stats[str((r.count//10)*10)]+=1
            if r.stop!="room" or not r.last or r.detail!=name or r.warnings or not r.time:
                continue
            b=r.count
            gain=w.tick(t)-r.time//TICK
            if gain<=s.best-w.start_gain or b<=len(fixed):
                continue
            stats["ahead"]+=1
            if repair and len(frontier)<16:
                sig=(gain,fingerprint(r.last))
                frontier.setdefault(sig,(gap(r.last,w.fr[t-1]),z[:-6-len(fixed)]))
                if debug:
                    s.log("land",p=p,at=b,delta=b-len(z)+6,gain=gain,sig=sig)
            if fixed and z[b-len(fixed):b]!=fixed:
                continue
            sig=(gain,fingerprint(r.last))
            if sig in obs:
                continue
            dist=gap(r.last,w.fr[t-1])
            obs[sig]=(dist,p)
            good.append((dist,gain,z[:b-len(fixed)],p,sig))
        for dist,gain,z,p,sig in sorted(good,key=lambda v:v[0])[:8]:
            if gain<=s.best-w.start_gain:
                continue
            if s.offer(z,label):
                s.log("flight",model=p,gain=s.best)
                if s.best-w.start_gain>=3 or not debug:
                    return
                continue
            if debug and len(obs)<45:
                s.log("miss",p=p,g=gain,dist=round(dist,3),end=sig[-1])
    s.log("flights",name=label,seen=len(seen),gate=len(obs),stop=stats,
          nearest=sorted(obs.values())[:3])
    if frontier and s.elapsed()<until:
        children=(q for dist,k in sorted(frontier.values())[:5] for q in brake(k))
        test_gate(w,children,until,label+".trim",debug,False)
