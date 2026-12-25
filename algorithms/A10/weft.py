"""Conditional edit transducer. Input: one tuple of digital keys, same-alignment frames.

The latent program chooses a button track, a run or two on that track,
a source for the fill register, a contraction and a cursor. The decoder
executes it against the *current* tape, also when called on an offspring.
No case metadata, simulator access, external corpus or numpy needed.
"""
from functools import lru_cache
from heapq import heappush, heappop
from itertools import count, groupby
import json
from pathlib import Path

TRACKS = ("LR","UD","JK","JKG","LRUDJKXCZVG")
LOCK = frozenset("SON")


@lru_cache(None)
def project(c, m):
    return "".join(b for b in c if b in TRACKS[m])


@lru_cache(None)
def write(c, m, v):
    return "".join(b for b in TRACKS[-1] if (b in v if b in TRACKS[m] else b in c))


def spans(k):
    a=0
    for c,g in groupby(k):
        b=a+len(list(g))
        yield a,b,c
        a=b


def active(k):
    return any(b in k for b in "XCZV")


def valid(k,a,b):
    return 0<=a<=b<=len(k) and not any(LOCK.intersection(c) for c in k[a:b])


def dedup(seq):
    seen=set()
    for z,program in seq:
        h=hash(z)
        if h not in seen:
            seen.add(h)
            yield z,program


def merge(streams):
    h=[]
    t=count()
    for stream in streams:
        item=next(stream,None)
        if item:
            heappush(h,(-item[0],next(t),item[1:],stream))
    while h:
        _,_,item,stream=heappop(h)
        yield item
        v=next(stream,None)
        if v:
            heappush(h,(-v[0],next(t),v[1:],stream))


def bucket(width):
    return 0 if width<=2 else 1 if width<=6 else 2


class Policy:
    """Back-off kernels for program tokens. Empty table = hand prior."""
    def __init__(self, weights=None):
        self.weights=weights or {}
        self.cache={}

    @classmethod
    def load(cls):
        return cls(json.loads(Path(__file__).with_name("weights.json").read_bytes()))

    def kernel(self, name, ctx, prior):
        key=(name,ctx,prior)
        if key not in self.cache:
            row=self.weights.get(name,{}).get(str(ctx),())
            if not row:
                self.cache[key]=prior
            else:
                self.cache[key]=tuple(p*r for p,r in zip(prior,row,strict=True))
        return self.cache[key]

    def islands(self,k,fr):
        for m,alphabet in enumerate(TRACKS):
            runs=list(spans(tuple(project(c,m) for c in k)))
            for i,(a,_,v) in enumerate(runs):
                for hops in (1,2):
                    j=i+hops
                    if j>len(runs):
                        continue
                    b=runs[j-1][1]
                    if b-a>27 or not valid(k,a,b):
                        continue
                    left=runs[i-1][2] if i else None
                    right=runs[j][2] if j<len(runs) else None
                    flanks=left is not None and left==right
                    flip=m==0 and v and ("R" if v=="L" else "L") in (left,right)
                    through=m==0 and any(active(c) for c in k[a:b])
                    fall=m==1 and (fr[a].vy or 0)>=150 and not v
                    special=m>=2 and ("G" in k[a] and active(k[a]) or
                                      active(k[a]) and ("J" in k[a] or "K" in k[a]))
                    site=(3 if special else 2 if through or fall else
                          1 if flip or flanks else 0)
                    size=bucket(b-a)
                    strength=self.kernel("track",site,(1.,.45,.36,.24,.34))[m]
                    strength*=self.kernel("site",m,(1.,3.,4.,8.))[site]
                    strength*=self.kernel("merge",m,(1.,.43))[hops-1]
                    strength*=self.kernel("span",m,(1.,1.,.76))[size]
                    if flanks:
                        strength*=1.6
                    if m==1 and "D" in (left,right) and fall:
                        strength*=3.
                    if m==0 and flip and (fr[a].vx or 0)*(-1 if v=="L" else 1)<-120:
                        strength*=1.65
                    if m>=2 and not special and hops>1:
                        strength*=.36
                    if m==4 and active(v):
                        strength*=.24
                    if m==1 and ("U" in (v,left,right)) and not fall:
                        strength*=.32
                    fills=(left,right,"",("L" if v=="R" else "R") if m==0 and v else None)
                    probs=self.kernel("fill",m,(1.,1.,.54,.39))
                    used=set()
                    for q in sorted(range(4),key=lambda q:-probs[q]):
                        src=fills[q]
                        if src is None or src in used or LOCK.intersection(src):
                            continue
                        used.add(src)
                        if src==v and hops==1 or m==4 and not src:
                            continue
                        if m==1 and src=="U" and "G" not in k[a]:
                            continue
                        if m in (2,3) and src and not special:
                            continue
                        reg=tuple(write(c,m,src) for c in k[a:b])
                        if reg==k[a:b]:
                            continue
                        factor=strength*probs[q]
                        if m==0 and src and src!=v:
                            factor*=1.5
                        proto=(m,site,hops-1,size,q)
                        yield factor,proto,a,b,reg

    def cursors(self,p,a,b,k):
        m,site,hops,size,q=p
        gains=self.kernel("shrink",m,(1.,.74,.52,.34,.28,.12))
        bias=self.kernel("extent",size,(1.,)*6)
        aim=self.kernel("cursor",m,(1.,.86,.76,.55,.49,.36,.19,.17,.48,.28))
        out=[]
        for g,(r,t) in enumerate(zip(gains,bias),1):
            if g>=len(k):
                continue
            points=(a,b-g,a-g,b,a-(g+1)//2,b-g//2,a-1,b-g-1,b+1,a-g+1)
            seen=set()
            for idx in sorted(range(len(aim)),key=lambda j:-aim[j]):
                x=points[idx]
                if x in seen or x<0 or x+g>len(k):
                    continue
                seen.add(x)
                if not valid(k,x,x+g):
                    continue
                scale=aim[idx]*r*t
                if g>=b-a and x<=a and x+g>=b:
                    continue
                out.append((scale,g,idx,x))
        return sorted(out,reverse=True)

    def emit(self,k,fr):
        # Lazily open continuations; equivalent programs with the same
        # output collapse before any simulation.
        nodes=[]
        t=count()
        for strength,p,a,b,reg in self.islands(k,fr):
            curs=self.cursors(p,a,b,k)
            if curs:
                curs.reverse()
                heappush(nodes,(-strength*curs[-1][0],next(t),strength,p,a,b,reg,curs))
        while nodes:
            _,_,strength,p,a,b,reg,curs=heappop(nodes)
            _,g,idx,x=curs.pop()
            y=k[:a]+reg+k[b:]
            yield y[:x]+y[x+g:],("paint",*p,g-1,idx)
            if curs:
                heappush(nodes,(-strength*curs[-1][0],next(t),strength,p,a,b,reg,curs))

    def echoes(self,k,fr):
        # Retime two edges together. The second edge consumes the
        # residual clock debt after the first one's generated stretch.
        runs=list(spans(k))
        def block(i,j):
            a,b,c=runs[i]
            u,v,d=runs[j]
            m=2*int(active(c))+int(active(d))
            step=j-i
            head=self.kernel("step",m,(1.,.81,.44,.22))[step-1]
            base=self.kernel("tempo",m,(1.,.58,.45,.24,.15))
            shift=self.kernel("swing",m,(1.,1.,.7,.7,.42,.42,.26,.26,.16,.16))
            out=[]
            for gi,r in enumerate(base):
                for q,t in enumerate(shift):
                    dr=(q//2+1)*(1 if not q%2 else -1)
                    lo=dr if dr>0 else dr-gi-1
                    hi=-gi-1-lo
                    l=b-a+lo
                    h=v-u+hi
                    if min(l,h)<0:
                        continue
                    w=head*r*t
                    if active(c) and l in (4,5,10,14,15) or active(d) and h in (4,5,10,14,15):
                        w*=2
                    if "G" in c and "G" in d:
                        w*=2.5
                    if step==2 and ("G" in c or "G" in d) and v-a<27:
                        w*=1.8
                    out.append((w,l,h,gi,q))
            for w,l,h,gi,q in sorted(out,reverse=True):
                z=k[:a]+(c,)*l+k[b:u]+(d,)*h+k[v:]
                yield w,z,("swing",m,step-1,gi,q)
        yield from merge(block(i,j) for i in range(len(runs))
                         for j in range(i+1,min(i+5,len(runs)))
                         if valid(k,runs[i][0],runs[j][1]))

    def pulses(self,k,fr):
        """Variable-rate pulse train between two contacts or input edges."""
        n=min(len(k),len(fr))
        runs=list(spans(k[:n]))
        def sites():
            for h,(a,b,c) in enumerate(runs[:-1]):
                if fr[a].x is None or fr[b].x is None or LOCK.intersection(c):
                    continue
                _,end,d=runs[h+1]
                if not project(c,2) and project(c,0) and active(d) and not active(c):
                    if b-a>=3 and (fr[a].vy or 0)<-45 and abs(fr[a].vx or 0)<145:
                        yield 0,a,b,end,1.7 if a==0 or abs(fr[a].vx)<20 else .8
                if project(c,2) and not d and end-b>=3 and h+2<len(runs):
                    _,v,ret=runs[h+2]
                    if project(ret,0) and not active(ret):
                        weight=2.4 if (fr[b].vy or 0)<-80 else .45
                        yield 1,b,end,v,weight
                if active(c) and not active(d) and not project(d,2) and end-b>=3:
                    if fr[b].on_ground or fr[b-1].on_ground:
                        nxt=next((j for j in range(end,min(n,end+30)) if project(k[j],2)),end)
                        yield 2,b,end,nxt,1.65 if nxt-end>10 else .55
        def pulse(kind,a,b,v,weight):
            if not valid(k,a,v):
                return
            # Emit a two-button leap, a retreat/grab/drive sequence,
            # or reconstruct preceding beats from a later impulse train.
            rate=self.kernel("pulse_gain",kind,(1.,.84,.74,.66,.58,.35))
            phase=self.kernel("pulse_phase",kind,(1.,.86,.57,.32))
            form=self.kernel("pulse_form",kind,(1.,.9,.67,.55))
            items=[]
            for q,u in enumerate(form):
                for d,t in enumerate(phase):
                    if kind==2 and d>0 and q==0:
                        continue
                    for g,r in enumerate(rate,1):
                        if (v-a if kind==1 else v-b)<=g:
                            continue
                        items.append((weight*r*u*t,g,q,d))
            for score,g,q,d in sorted(items,reverse=True):
                if kind==0:
                    if d>=b-a or active(k[v-1]) and v-b-g<4:
                        continue
                    first="K" if a and "J" in k[a-1] else "J"
                    alt="J" if first=="K" else "K"
                    def button(t):
                        if q==0:
                            return first if t==0 else alt
                        if q==1:
                            return first if t<=0 else ""
                        if q==2:
                            return first
                        return alt+"G" if t==0 else ""
                    z=k[:a+d]+tuple(write(k[i],3,button(i-a-d)) for i in range(a+d,b))+k[b+g:]
                elif kind==1:
                    if d+g>=v-a:
                        continue
                    fwd=project(k[b],0)
                    back=project(k[a-1],0)
                    switch="K" if "J" in k[a-1] else "J"
                    c=(fwd+switch+"G",fwd+switch,switch+"G",fwd)[q]
                    z=k[:a]+(back,)*d+(c,)+(fwd,)*(v-a-g-d-1)+k[v:]
                else:
                    y=list(k[:v-g])
                    y[a]=write(y[a],2,"J")
                    if q and v<n:
                        nxt=next((u for u in range(v+1,min(n,v+26))
                                  if project(k[u],2) and not project(k[u-1],2)),v+15)
                        period=nxt-v+(0,1,-1,2)[d]
                        if not 5<=period<=25:
                            continue
                        for i in range(v-g-period,b-1,-period):
                            y[i]=write(y[i],2,"J")
                            if q==2:
                                break
                        if q==3:
                            y[a]=k[a]
                    z=tuple(y)+k[v:]
                yield score,z,("pulse",kind,g-1,d,q)
        yield from merge(pulse(*x) for x in sites())


def weave(k,fr,policy=None):
    """Yield (replacement, abstract program) in weighted decoding order."""
    policy=policy or Policy.load()
    def mix():
        # A small prefix of each expert avoids starvation on long tapes.
        readers=[policy.emit(k,fr),policy.pulses(k,fr),policy.echoes(k,fr)]
        widths=[20,10,10]
        if "net" in policy.weights:
            if __package__:
                from .shuttle import Shuttle
            else:
                from shuttle import Shuttle
            net=Shuttle(policy.weights["net"])
            readers.append(net.programs(k,fr))
            widths.append(24 if len(k)<=64 else 8)
        while any(readers):
            for j,it in enumerate(readers):
                if it is not None:
                    for _ in range(widths[j]):
                        pair=next(it,None)
                        if pair is None:
                            readers[j]=None
                            break
                        yield pair
    yield from dedup(mix())
