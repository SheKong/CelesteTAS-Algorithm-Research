"""Small recurrent pointer network for rewriting a stretch of digital controls.

Each step emits the next chord. The network sees two input read heads,
the last output (feedback), two shoulders and the interval's endpoints.
Only local boolean features; no absolute position or identifiers.
"""
from functools import lru_cache
from math import tanh
if __package__:
    from .weft import active, spans, valid
else:
    from weft import active, spans, valid

ALPH=("LR","UD","JK","XCZV","G")


@lru_cache(None)
def split(c):
    return tuple("".join(x for x in group if x in c) for group in ALPH)


def step(m,key):
    a,b,prev,left,right,first,last,start,end,short=key
    x,y,z,l,r,f,h=(split(c)[m] for c in key[:7])
    # Track-relative flags let the same units work in both directions.
    flags=(True,m==0,m==1,m==2,m==3,m==4,start,end,short,
           bool(x),bool(y),bool(z),bool(l),bool(r),bool(f),bool(h),
           x==y,x==z,y==z,x==l,x==r,y==l,y==r,l==r,l==z,r==z,
           x==f,x==h,y==f,y==h,f==h,f==l,h==r,
           active(a),active(b),active(first),active(last),
           "G" in a,"G" in b,bool(split(a)[2]),bool(split(b)[2]),
           a==b,a==first,b==last,prev==left)
    symbols=(x,y,z,l,r,"","J" if m==2 else "G" if m==4 else "",
             "K" if m==2 else "")
    return flags,symbols


def sequence(k,i,j,g,target):
    prev=left=k[i-1] if i else ""
    right=k[j] if j<len(k) else ""
    for t in range(i,j-g):
        key=(k[t],k[t+g],prev,left,right,k[i],k[j-1],t==i,t+g==j-1,j-i<=4)
        prev=target[t]
        yield key,prev


class Shuttle:
    def __init__(self,weights):
        self.w,self.v=weights

    @lru_cache(8192)
    def predict(self,key):
        out=[]
        for m,group in enumerate(ALPH):
            flags,symbols=step(m,key)
            if len(set(symbols))==1:
                continue
            indexes=[i for i,f in enumerate(flags) if f]
            hidden=[tanh(sum(map(row.__getitem__,indexes))) for row in self.w]
            scores=[sum(x*y for x,y in zip(hidden,row)) for row in self.v]
            out.append(symbols[max(range(len(scores)),key=scores.__getitem__)])
        return "".join(out)

    def apply(self,k,i,j,g):
        prev=left=k[i-1] if i else ""
        right=k[j] if j<len(k) else ""
        emitted=[]
        for t in range(i,j-g):
            prev=self.predict((k[t],k[t+g],prev,left,right,k[i],k[j-1],
                               t==i,t+g==j-1,j-i<=4))
            emitted.append(prev)
        return k[:i]+tuple(emitted)+k[j:]

    def programs(self,k,fr):
        marks=[i for i,_,_ in spans(k)]+[len(k)]
        windows=[]
        for h,i in enumerate(marks[:-1]):
            for l,j in enumerate(marks[h+1:h+5]):
                if not 2<=j-i<=24 or not valid(k,i,j):
                    continue
                a,b=k[i],k[j-1]
                dashjump=any(active(c) and split(c)[2] for c in (a,b))
                mixed=any(split(c)[2] and "G" in c for c in (a,b))
                rev=split(a)[0] and (("L" if "R" in a else "R") in
                     (split(k[i-1])[0] if i else "",split(k[j])[0] if j<len(k) else ""))
                bias=(9 if dashjump else 2 if mixed or rev else 1)
                if l>1:
                    bias*=.72
                for g in range(1,min(j-i,6)):
                    windows.append((g**.6/bias,i,j,g))
        for score,i,j,g in sorted(windows):
            z=self.apply(k,i,j,g)
            if z[i:j-g]!=k[i:j-g] and z[i:j-g]!=k[i+g:j]:
                yield z,("rnn",g)
