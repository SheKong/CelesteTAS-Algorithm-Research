"""Coupled jumps and directional changes. Search adjacent services before wider edits."""
from itertools import groupby
from wave import Wave, gap, fingerprint, TICK


def runs(k):
    lo=0
    for key,it in groupby(k):
        hi=lo+sum(1 for _ in it)
        yield lo,hi,key
        lo=hi


def change(x,drop,add):
    return "".join(t for t in "LRUDJKXCZVGSON" if t in add or t in x and t not in drop)


def proposals(k):
    seq=list(runs(k))
    # A short break on one track can interrupt a still-held action on another.
    for i,(a,b,x) in enumerate(seq):
        if "S" in x:continue
        if 1<=b-a<=12 and i and i+1<len(seq):
            left=seq[i-1][2]
            right=seq[i+1][2]
            for track in ("LR","JK","UD","XCZV","G"):
                hold="".join(u for u in track if u in left and u in right)
                if not hold or all(u in x for u in hold):continue
                new=change(x,track,hold)
                for n in (0,1,-1):
                    yield k[:a]+(new,)*(b-a+n)+k[b:]

    # Rebuild both edges of a jump including a jump-key switch, and shift
    # the next action. This also applies to the first run of a cut-out.
    for a,b,x in seq:
        if b-a<3 or set("JKXCZVSNO")&set(x):continue
        for first,second in (("J","K"),("K","J"),("J","J"),("K","K")):
            for n in (0,1,2,3):
                if b+n>=len(k):continue
                for length in (b-a,b-a+1,b-a-1):
                    if length>=b-a+n and not n:continue
                    yield k[:a]+(change(x,"JK",first),)+(change(x,"JK",second),)*(length-1)+k[b+n:]
    for i,(a,b,x) in enumerate(seq):
        if b-a<3:continue
        if not set("XCZV")&set(x):continue
        for axis in ("L","R",""):
            d=change(x,"LR",axis)
            if d==x:continue
            for n in (1,0,2):
                for j in range(max(0,i-1),min(len(seq),i+3)):
                    l,r,_=seq[j]
                    if r-l<n:continue
                    base=k[:a]+(d,)*(b-a)+k[b:]
                    yield base[:l]+base[l+n:]
            if i+2<len(seq):
                r=seq[i+1][1]
                yield k[:a]+(d,)*(b-a)+k[r:]

    # Remove and restore different run boundaries. A single seed may die
    # before the removed jump is needed, so price the pair directly.
    for distance in (1,2,4,8,12,16):
        for i,(a,b,x) in enumerate(seq):
            if i+1>=len(seq) or "S" in x: continue
            if i and b-a>15:continue
            for p in (a,b-1):
                for j in (p+distance,p-distance):
                    if not 0<=j<len(k) or "S" in k[j]:continue
                    for op in ("J","K","R","L",""):
                        drop="LR" if op in ("R","L","") else "JK"
                        t=change(k[j],drop,op)
                        if t==k[j]:continue
                        v=k[:j]+(t,)+k[j+1:]
                        yield v[:p]+v[p+1:]


def solve(s):
    w=Wave(s)
    t=s.elapsed()
    budget=s.limit-t
    w.scan(proposals(w.k),"coupled",t+.62*budget,look=30,fast=True)
    if s.best==0:
        w.quick(t+.78*budget)
    if s.best==0:
        w.scan(rebuild(w.k),"edges",s.limit,look=38,fast=True)
    if s.best>0:
        from wave import solve as sprint
        sprint(s)


def rebuild(k):
    seq=list(runs(k))
    for i,(a,b,x) in enumerate(seq):
        if "S" in x:continue
        for j in range(i+1,min(i+8,len(seq))):
            l,r,y=seq[j]
            if r-a>40:break
            for t in ("J","K","G","L","R"):
                for z in (a,b-1):
                    v=k[:z]+(change(k[z],"LR" if t in "LR" else "JK",t),)+k[z+1:]
                    for m in (1,2,3):
                        yield v[:l]+v[l+m:]
                        yield v[:l]+(change(y,"LRUD",""),)+v[l+m+1:]
