"""Listwise edit prioritization, using only features of the one input tape."""
from itertools import groupby


FEATURES=("delete","paired","jump","flip","impulse","axis","replace","stretch",
          "crop","spliced","lost1","lost2","lost3","kept","added","width",
          "span","front","back","near_back","chord","air_jump","has_dash",
          "new_dash","jump_added","jump_removed","same_dir","dash_edge",
          "jump_edge","complement","single","long","vertical","release",
          "middle","straight","reverse","split","pulse","hold")
PRIOR=(2,1.2,.1,.2,.3,.2,0,-.4,0,0,1.3,.7,.4,.1,-1,-.1,-.1,.3,.1,.3,
       0,0,0,.1,.2,.1,.1,.4,.1,.2,0,0,.1,0,0,0,0,0,0,0)
assert len(PRIOR)==len(FEATURES)


def stretches(keys):
    i=0
    for k,g in groupby(keys):
        j=i+sum(1 for _ in g)
        yield i,j,k
        i=j


def dash(k):
    return bool(set("XCZV").intersection(k))


def jump(k):
    return "J" in k or "K" in k


def rewrite(k,drop,add):
    return "".join(t for t in "LRUDJKXCZVGSON" if t in add or t in k and t not in drop)


def generate(k):
    holds=list(stretches(k))
    for a,b,x in reversed(holds):
        if "S" in x:continue
        for d in (1,2,3,4,5,6,8):
            if a+d<=len(k):yield 0,a,a+d,()
        if b-a<=14:
            for d in (1,2,3):
                if b+d<=len(k):
                    yield 8,a,b+d,(x,)*(b-a)
    for i,(a,b,x) in enumerate(holds):
        if "S" in x:continue
        l=holds[i-1][2] if i else ""
        r=holds[i+1][2] if i+1<len(holds) else ""
        n=b-a
        if n<=16:
            if i and b<len(k):
                for track in ("LR","UD","JK","XCZV","G"):
                    common="".join(t for t in track if t in l and t in r)
                    z=rewrite(x,track,common)
                    if (common or (not set(track)&set(l+r))) and z!=x:
                        for d in (0,1,2):
                            if b+d<=len(k):yield 3,a,b+d,(z,)*n
                            if d<n:yield 3,a,b,(z,)*(n-d)
            if n>=2 and not jump(x) and not dash(x):
                for j in ("J","K"):
                    first=rewrite(x,"JK",j)
                    next_key=rewrite(x,"JK","K" if j=="J" else "J")
                    for d in (0,1,2,3):
                        if b+d<=len(k):
                            yield 2,a,b+d,(first,)+(next_key,)*(n-1)
                            yield 2,a,b+d,(first,)*n
                            if d and b+d<len(k) and not dash(k[b+d]):
                                yield 2,a,b+d,(first,)+(x,)*(n-2)+(rewrite(k[b+d],"JK",j),)
            for hori in ("R","L",""):
                key=rewrite(x,"LR",hori)
                if key==x:continue
                for d in (0,1,2,3):
                    if b+d<=len(k):
                        yield 5,a,b+d,(key,)*n
                        if n>d:yield 5,a,b,(key,)*(n-d)
            if n>=4 and not dash(x):
                for act in ("X","Z","DX","UX"):
                    v=rewrite(x,"UDJKXCZVG",act)
                    yield 4,a,b,(v,)*n
                    if n>=6:yield 4,a,b,(v,)*(n-1)+(rewrite(x,"JK","J"),)
        if i:
            for p in (a,a-1):
                z=k[p]
                for act in ("J","K","R","L","G",""):
                    key=rewrite(z,"JK" if act in ("J","K") else "LR" if act!="G" else "G",act)
                    if key==z:continue
                    for d in (1,2):
                        if p+d+1<=len(k):yield 6,p,p+d+1,(key,)
                        if p>=d:yield 6,p-d,p+1,(key,)
        for a1,b1,y in holds[i+1:i+6]:
            if "S" in y:continue
            for p,q in ((1,-2),(-2,1),(-1,-1),(-3,1),(1,-3),(-2,-1),(-1,-2)):
                if n+p>=0 and b1+q-a1>=0:
                    yield 1,a,b1,(x,)*(n+p)+k[b:a1]+(y,)*(b1+q-a1)
            if n>1 and b1-a1>1:
                for v in ("J","K"):
                    z=rewrite(y,"JK",v)
                    if z!=y:
                        yield 9,a,b1,k[a+1:a1]+(z,)*(b1-a1)
                        yield 9,a,b1,k[a+1:a1]+(z,)+k[a1+1:b1]
                if not dash(x) and not dash(y):
                    for act in ("DX","Z"):
                        v=rewrite(x,"UDJKXCZVG",act)
                        yield 7,a,b1,(v,)*(n+1)+k[b:b1]


def features(k,desc):
    kind,a,b,y=desc
    x=k[a:b]
    n=b-a
    left=k[a-1] if a else ""
    right=k[b] if b<len(k) else ""
    old=x[0]
    new=y[0] if y else right
    loss=n-len(y)
    f=[int(i==kind) for i in range(10)]
    f.extend((loss==1,loss==2,loss==3,loss==0,loss<0,min(n,15)/15,min(n,4)/4,
             a==0,b==len(k),1-a/len(k),len(old)>=2,jump(old),dash(old),
             dash(new) and not dash(old),jump(new) and not jump(old),jump(old) and not jump(new),
             old[:1]==new[:1],dash(right)!=dash(old),jump(right)!=jump(old),
             left==right and bool(left),n==1,n>10,"D" in old or "U" in old,not new,
             not left and not right,("R" in old or "L" in old) and len(old)==1,
             "R" in left and "L" in old or "L" in left and "R" in old,
             dash(left) and dash(old),jump(left) and jump(right),old==x[-1]))
    return f


def menu(k):
    seen={hash(k)}
    for d in generate(k):
        _,a,b,y=d
        if "SN" in k[a:b] or b-a>88:continue
        x=k[:a]+y+k[b:]
        if not x or hash(x) in seen:continue
        seen.add(hash(x))
        yield d,features(k,d)


def ordered(k,weights):
    proposals=[(-sum(x*w for x,w in zip(f,weights)),i,d) for i,(d,f) in enumerate(menu(k))]
    for _,_,(_,a,b,y) in sorted(proposals):
        yield k[:a]+y+k[b:]
