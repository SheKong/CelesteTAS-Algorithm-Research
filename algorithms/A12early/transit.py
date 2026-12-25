"""Bypass passive booster frames and replace braking arcs before a low dash."""
from motion import dash,horiz
from weft import project,valid


def boost(w):
    k,f=w.k,w.fr
    for i in range(1,len(k)):
        if f[i].state!="Boost" or f[i-1].state=="Boost":continue
        j=next((q for q in range(i+1,len(k)) if f[q].state!="Boost"),None)
        if j is None or not dash(k[j]) or j-i<2 or not valid(k,i,j):continue
        for lead in range(j-i-1,0,-1):
            yield k[:j-lead]+k[j:],("boost",lead)


def bypass(w):
    k,f=w.k,w.fr
    for a,x in enumerate(k[:-14]):
        if f[a].vy is None or f[a].vy>-148 or not project(x,2):continue
        if a and f[a-1].vy<=f[a].vy+35:continue
        d="R" if f[a].vx>0 else "L"
        if not 125<=abs(f[a].vx)<=240 or horiz(x) in ("",d):continue
        h=next((i for i in range(a+1,len(k)) if f[i].vy!=f[a].vy),a)
        if h-a<6:continue
        b=next((i for i in range(h,min(h+28,len(k))) if dash(k[i])),None)
        if b is None or b-h<5 or not any(f[i].state=="Climb" for i in range(h,b)):continue
        u=next((i for i in range(b+1,len(k)) if not dash(k[i])),None)
        if not u or u-b<6 or not valid(k,a,u) or "D" in k[b] or "U" in k[b]:continue
        key=project(x,2)
        # Keep the original vertical hold. Independently move the horizontal edge,
        # jump buffer and dash release. No wall coordinate is needed.
        for delay in (1,0,2,3):
            for back in (5,3,7,1,9,0,h-a):
                v=max(0,h-a-back)
                head=k[:a]+("",)*delay+(key,)*v+(d+key,)*(h-a-v)
                for gain in (2,1,3,4):
                    if u-b-gain<4:continue
                    for pre in (0,2,1,3):
                        if len(head)>b-pre:continue
                        left=head+(d,)*(b-pre-len(head))+(d+key,)*pre
                        for mode in dict.fromkeys((k[b],d+"Z",d+"X")):
                            yield left+(mode,)*(u-b-gain)+k[u:],("bypass",delay,back,gain,pre)
