"""Change the activation tick of a pursuer before repairing the dash it influences."""
from itertools import islice,product
from cuprelay import controls,err


def manager(r):
    return next((items for name,items in r.tracked.items() if "AngryOshiro" in name),[])


def start_offset(rows):
    return next((i for i,x in enumerate(rows) if x[3]==0),None)


def approach(w,j,land,brake,at):
    k,f=w.k,w.f
    face="R" if f[j].vx>0 else "L"
    for step in (2,1,3,4,0,-1):
        a=j-step
        if a<0:continue
        # A buffered jump can depart on the landing update. Retain the grab
        # through contact and re-open the horizontal track independently.
        release=next((t for t in range(brake,at) if "G" not in k[t]),None)
        if release is not None:
            for b in (land-2,land-1,land):
                for air in (3,4,2,1):
                    for lag,lift,jump in product((2,3,1,0),(1,0,2),("J","K")):
                        z=list(k[:at])
                        z[:a]=[""]*a
                        z[a:b]=[face]*(b-a)
                        z[a]="J"
                        z[b-lag]=face+"J"
                        z[b:brake-air]=[face+jump]*(brake-air-b)
                        z[brake-air:brake]=[face]*air
                        if air>=3:z[brake-3]=""
                        for i in range(release-lift,at):
                            z[i]=face+"J"
                        for pause in (release+2,release+3,release+1,at):
                            trial=z.copy()
                            if pause<at:trial[pause]="J"
                            for buffer in (2,1,0):
                                shift=trial.copy()
                                if buffer and a+buffer<b-lag:shift[a+buffer]=face+"J"
                                yield tuple(shift)
        for b in (land-1,land,land-2,land+1):
            if b<=a+4 or b>=brake-1:continue
            for release,length,press in product((1,2,3,4,0),(2,3,4,1,5),("J",face+"J")):
                for jump in ("K","J"):
                    if b-length<=a:continue
                    z=list(k[:at])
                    z[a:b]=[face]*(b-a)
                    z[a]=press
                    z[a+1:a+length]=[face+"J"]*(length-1)
                    z[b:brake]=[face+jump]*(brake-b)
                    for i in range(brake-release,brake):
                        z[i]="" if i==brake-release and release>1 else face
                    yield tuple(z)


def chase(w):
    s=w.s
    if w.end<65:return
    r=s.engine.run(sprint_encode(w.k),**OPTIONS)
    s.queries+=1
    s.frames+=len(r.frames)
    v=manager(r)
    if not v or v[0][3]!=4:return
    active=start_offset(v)
    if active is None:return
    charge=next((i for i,x in enumerate(v) if x[3]==1),None)
    attacks=[i for i,x in enumerate(v) if x[3]==2 and x[4]>200]
    if charge is None or not attacks:return
    return active,charge,attacks


OPTIONS=dict(time=True,stop_on_room=False,stop_on_cutscene=False,
             track_fields={"AngryOshiro":["state.State","attackSpeed"]})


def sprint_encode(keys):
    from __main__ import encode
    return encode(keys)


def primes(w,config,until):
    s,k,f=w.s,w.k,w.f
    active,charge,attacks=config
    if active>35:return []
    j=next((i for i in range(1,active+5) if f[i-1].state=="Dash" and f[i].state=="Normal"),None)
    if not j:return []
    land=next((i for i in range(j+3,j+20) if f[i].on_ground and f[i].vy<0),None)
    if not land:return []
    brake=next((i for i in range(land+1,min(land+23,w.end)) if abs(f[i].vx)<10 and "G" in k[i]),None)
    if not brake:return []
    at=next((d for d in w.dash if d>brake),None)
    if not at or not controls(k,0,at):return []
    seen=set()
    stages={}
    seq=approach(w,j,land,brake,at)
    while s.elapsed()<until:
        plans=[]
        while len(plans)<32:
            z=next(seq,None)
            if not z:break
            if z not in seen:
                plans.append(z)
                seen.add(z)
        if not plans:break
        for z,r in s.batch(plans,"approach",until,size=32):
            if r.stop!="done" or not r.last:continue
            cost=err(r.last,f[at-1])
            if cost>12:continue
            key=(round(r.last.x*10),round(r.last.y*10),round(r.last.vx),round(r.last.vy),z[max(j-2,0):j+1])
            if key not in stages or stages[key][0]>cost:stages[key]=(cost,z)
        if len(stages)>100 or len(seen)>=1200:break
    gate=next((d for d in w.dash if d>attacks[0] and f[d-1].vy>60),None)
    if not gate:return []
    group={}
    pending=sorted(stages.values())[:88]
    counts={}
    for penalty,z in pending:
        if s.elapsed()>until:break
        # Let same-position candidates propagate through the next time-rate event.
        g=gate-1
        r=s.engine.run(sprint_encode(z+k[at:g]),**OPTIONS)
        s.queries+=1
        s.frames+=len(r.frames)
        if r.stop!="done" or len(r.frames)!=g:
            counts[r.stop]=counts.get(r.stop,0)+1
            continue
        v=manager(r)
        prime=start_offset(v)
        typ=str((r.stop,prime))
        counts[typ]=counts.get(typ,0)+1
        if prime is None:continue
        dt=prime-active
        if dt==0:continue
        delta=err(r.last,f[g-1])
        token=(dt,round(r.last.x*5),round(r.last.y*5))
        if delta<18 and token not in group:
            group[token]=(z+k[at:],gate)
        if len(group)>=6:break
    s.log("activation",found=len(group),proposals=len(seen),near=len(stages),j=j,land=land,
          wall=brake,at=at,gate=gate,keys=list(group),outcomes=counts)
    return list(group.values())


def shift(k,f,d):
    h=next((i for i in range(d+1,min(d+18,len(k))) if f[i].state!="Dash"),None)
    if h is None or not set(k[h])&set("JK"):return
    e=next((i for i in range(h+3,min(h+17,len(k))) if f[i].on_ground and f[i].vy<0),None)
    if not e:return
    face="R" if f[h].vx>0 else "L"
    for a,b,t in product((1,2,3,0),(1,0,2),("J",face+"J","K",face+"K")):
        if not controls(k,d-a,e+1):continue
        if h-b<=d-a or h-b>=e-2:continue
        for lateral in ("",face):
            z=k[:d-a]+(k[d],)*(h-b-d+a)+(t,)+(face,)*(e-2-h+b)
            if not lateral:z=z[:-1]+("",)
            yield z+k[e:],e+55
            for j in range(max(h-b+1,e-6),e-1):
                yield z[:j]+(face+"J",)+z[j+1:]+k[e:],e+55


def run(w,until):
    config=chase(w)
    if not config:return False
    s=w.s
    starts=primes(w,config,s.elapsed()+.65*(until-s.elapsed()))
    for k,d in starts:
        if w.search(shift(k,w.f,d),"echo",until):return True
    return False
