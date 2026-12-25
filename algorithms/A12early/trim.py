"""Recover a tick at a corner by carrying height from the approach."""
from rise import sites,batches
from optimize import axis,paint,runs,dist,safe
from itertools import islice


def earlier(w,site,until):
    s=w.s
    k,f=w.k,w.f
    climb,u,r,j,a,h,t,b,c,e,dest=site
    goal=f[h+1]
    d="R" if goal[3]>0 else "L"
    opp="L" if d=="R" else "R"
    seen={}
    first=climb
    while first and f[first-1][5]=="Climb":
        first-=1
    def approaches():
        yield k[:climb+1]
        for i in range(first-1,max(-1,first-80),-1):
            if set(k[i])-set("LRDU"):
                break
            if abs(f[i][4])<70 or i>=first-10:
                for tr,on in (("JK","J"),("UD","D"),("UD","")):
                    yield k[:i]+(paint(k[i],tr,on),)+k[i+1:climb+1]
    good={}
    for z,v,row in batches(w,approaches(),until,"height",60):
        if v[5]=="Climb" and abs(v[2]-f[climb][2])<5:
            good.setdefault((round(v[2],3),round(v[4],2)),(z,v))
    w.log("height",p=first,values=list(good)[:12])
    def wall():
        # Carry alternate entry heights through a neutral hold and a
        # two-key climb jump. The second takeoff is limited by wall clearance.
        for wait in (0,1,2,3,4,-1,-2):
            for z,v in good.values():
                n=climb+wait+1
                if n<first or u-n<13:
                    continue
                q=z[:n]+(k[climb],)*max(0,wait)
                yield q+k[climb+1:u-wait]+k[u:r+3]
                for turn in (2,3,1,4,5):
                    for course in (1,2,3):
                        length=u-n-turn-course
                        if length<7:
                            continue
                        for brake in (0,1,2,3):
                            u0=u-turn-course
                            piece=q+(d+"JG",)+("J",)*(length-4)+("","KG","KG")
                            steer=(d+"K",)*turn+(opp+"K",)*(course-1)+(opp,)
                            p=piece+steer
                            if brake:
                                p=p[:u0-brake]+("KG",)*brake+p[u0:]
                            yield p+k[u:r+3]
    def yaws():
        # The whole approach can affect wall-bounce height, including
        # jump-hold pulses around a preceding apex and the late downward tap.
        yield k[:r+3]
        for i in range(climb-1,max(-1,climb-75),-1):
            if set(k[i])-set("LRDU"):
                continue
            if abs(f[i][4])<=60 or f[i][4]>=150:
                for track,state in (("JK","J"),("UD",""),("UD","D")):
                    yield k[:i]+(paint(k[i],track,state),)+k[i+1:r+3]
        for i in range(u-1,climb,-1):
            for tr,on in (("JK",""),("JK","J"),("JK","K"),("LR",""),("LR",d),("LR",opp)):
                yield k[:i]+(paint(k[i],tr,on),)+k[i+1:r+3]
        for shift in (1,-1,2,-2):
            for i in range(climb+1,u-1):
                if i+shift<climb or i+shift>=u:
                    continue
                l,m=sorted((i,i+shift))
                yield k[:l]+(k[i-1] if shift>0 else k[i],)*(m-l)+k[m:r+3]
    def add(gen):
        target=f[r+2]
        for z,v,row in batches(w,gen,until,"tap",2200):
            if v[5]!=target[5] or abs(v[3]-target[3])>45 or abs(v[4]-target[4])>60:
                continue
            dx,dy=v[1]-target[1],v[2]-target[2]
            if abs(dx)>5 or abs(dy)>4:
                continue
            score=abs(dy+1)+.25*abs(dx)+.015*abs(v[3]-target[3])
            seen.setdefault((round(dx*10),round(dy*10)),(score,z,v))
            if -1.35<dy<-.5 and abs(dx)<1:
                break
    add(wall())
    if not seen:
        add(yaws())
    w.log("approach",n=len(seen),target=f[r+2][1:5],head=[v[1:5] for score,z,v in sorted(seen.values())[:5]])
    def follow():
        for _,p,x in sorted(seen.values())[:30]:
            base=p+k[len(p):j]
            for span in range(6):
                for brake in (0,1,2):
                    for onset in (0,1,-1):
                        length=len(base)+onset
                        if length>=a-1 or length-span-brake<len(p):
                            continue
                        q=base[:length-span-brake]+(opp+"J",)*brake+(d+"J",)*span
                        if len(q)!=length:
                            continue
                        z=q+(k[j],)+(d,)*(a-len(q)-2)
                        yield z+k[a:h+2]
    hits={}
    def match(gen):
        for z,v,row in batches(w,gen,until,"recover",1500):
            if v[5]!=goal[5] or abs(v[3]-goal[3])>50 or w.delta(h+2,row)<=0:
                continue
            err=dist(v,goal)
            hits.setdefault(tuple(v[1:]),(err,z,v))
    match(follow())
    def fine(head):
        for err,p,v in head:
            for i in range(j-6,a-1):
                for lat in (d,"",opp):
                    yield p[:i]+(paint(p[i],"LR",lat),)+p[i+1:]
    match(fine(sorted(hits.values())[:14]))
    head=sorted(hits.values())
    w.log("recover",n=len(head),target=goal[1:5],head=[(round(score,3),v[1:5]) for score,z,v in head[:6]])
    if not head:
        return
    shots=[(err,err,z+k[h+2:],h+2,1) for err,z,v in head[:40]]
    for i in range(0,len(shots),12):
        w.check(shots[i:i+12],"recover")
        if w.s.best>w.base or w.now()>=until:
            return
    def landing():
        for err,z,v in head[:6]:
            q=z+k[h+2:]
            for i in range(h+1,c-2):
                for direction in (d,opp,""):
                    yield q[:i]+(paint(q[i],"LR",direction),)+q[i+1:]
    tail=w.tail[:e-w.n]
    for z,v,row in batches(w,(p+tail for p in landing()),until,"landing",800,gate=True):
        if row["stop"]=="room" and row["detail"]==dest and row["count"]==e-1 and w.delta(e,row)>0:
            if dist(v,f[e-1])<15:
                w.check([(0,0,z[:w.n-1],e,1)],"landing")
                if w.s.best>w.base:
                    return


def trim(w,until):
    for sec in sites(w):
        earlier(w,sec,until)
        if w.s.best>w.base or w.now()>=until:
            break
    return w.s.best>w.base
