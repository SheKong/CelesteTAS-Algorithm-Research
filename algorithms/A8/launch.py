"""Pair the lift-off chord with the re-grab and velocity kill after landing."""
from itertools import product
from cuprelay import controls,runs,change


def carry(w):
    f,k=w.f,w.k
    for j in range(19,w.end-12):
        if abs(f[j].vx or 0)<450 or not f[j-1].on_ground or not set(k[j])&set("JK"):continue
        if abs(f[j].vx)-abs(f[j-1].vx)<105:continue
        face="R" if f[j].vx>0 else "L"
        back="L" if face=="R" else "R"
        h=next((i for i in range(j+2,min(j+23,w.end)) if abs(f[i].vx)<30),None)
        wall=next((i for i in range(j-2,max(0,j-20),-1) if f[i].state=="Climb"),None)
        if not h or not wall:continue
        kick=next((i for i in range(wall-1,max(0,wall-23),-1) if k[i]==back),None)
        if kick is None:continue
        head=next(((i,b,x) for i,b,x in runs(k,max(0,kick-28),kick) if "G"in x and b-i>4),None)
        d=next((i for i in w.dash if i>h),min(w.end,h+46))
        if not head or not controls(k,head[0],d):continue
        a,b,x=head
        drop=next((i for i in range(h,d) if k[i]=="D"),None)
        track=next((i for i in range(drop+1,d) if face in k[i]),None) if drop else None
        for retrace in (1,0,2):
            for idle in ("UG","G",""):
                for release in (1,0,2,3):
                    z=list(k)
                    for i in range(a+3,b):z[i]=change(z[i],"G","")
                    for i in range(b-release,b):z[i]=face
                    if retrace:
                        z[kick-retrace:kick]=[back]*retrace
                        z[kick]=k[kick+1]
                    z[wall+1]=idle
                    for jump,brake in product(("J","K",face+"J",face+"K"),(0,1,2)):
                        m=z[:j-1]+[jump]+[face+("K" if "J" in jump else "J")]*(h-j-1)+z[h:]
                        for i in range(h-brake-1,h-1):m[i]=m[i].replace(face,"")
                        if track and track>2 and h+1<w.end:
                            # Turn the last part of the boost into a new jump press,
                            # then make a short opposite correction before fastfall.
                            for count in (1,2,3,0):
                                y=m.copy()
                                for i in range(h-1-count,h):
                                    y[i]=face+("J" if "J" in jump else "K")
                                for edge in (0,1,2,-1,-2):
                                    plan=y.copy()
                                    plan[track-1:track+1]=[face+"D","D"]
                                    for i in range(min(track-2,track-1+edge),track-1):
                                        plan[i]=face+"D" if edge<0 else "D"
                                    if edge>0:
                                        plan[track-1:track-1+edge]=[face+"D"]*edge
                                        if track+edge-1<len(plan):plan[track+edge-1]="D"
                                    yield tuple(plan),d+12
                        for delta in (1,0,2,-1,3):
                            plan=m.copy()
                            if track and track<d-1 and track-1+delta>0:
                                if delta>=0:plan[track-1:track-1+delta]=[face+"D"]*delta
                                else:plan[track-1]="D"
                            yield tuple(plan),d+12
                            if track and track>2:
                                plan[track-2]=face+"D"
                                yield tuple(plan),d+12
