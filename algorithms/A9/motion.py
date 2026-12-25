"""Compact transformations of input runs and independent button edges."""
from functools import lru_cache
from itertools import groupby, product


@lru_cache(None)
def dash(k):
    return any(c in k for c in "XCZV")


@lru_cache(None)
def horiz(k):
    return "R" if "R" in k else "L" if "L" in k else ""


@lru_cache(None)
def steer(k, d):
    return d+k.replace("L","").replace("R","")


def edges(k):
    return [i for i,v in enumerate(k) if not i or v != k[i-1]]


def spans(k):
    a = 0
    for key, g in groupby(k):
        b = a+len(list(g))
        yield a,b,key
        a = b


def retract(k):
    es = edges(k)
    for i in reversed(es):
        yield k[:i]+k[i+1:]
    for size in [2,3,4,6,5]:
        for i in reversed(es):
            if i+size<=len(k):
                yield k[:i]+k[i+size:]


def tune(k, changes):
    p = 0
    z = ()
    for i, v in changes:
        if i<p or i-v>len(k):
            return
        z += k[p:i] + (k[i],)*max(0,v)
        p = i+max(0,-v)
    return z+k[p:]


def cadence(k, level):
    # Changes need not preserve the original action count. In particular
    # removing a short pulse and stretching one of its neighbors is legal.
    holds = list(spans(k))
    size = len(holds)
    if level==0:
        modes = ((1,-2),(-2,1),(-1,-1),(1,-1,-1),(-1,1,-1),(-1,-1,1))
        widths = (1,2,3,4)
    elif level==1:
        modes = ((-2,1),(1,-2),(-1,-1),(-3,2),(2,-3),(-3,1),(1,-3),(-2,-1),(-1,-2))
        widths = range(1,size)
    else:
        modes = [p for p in product([1,-1,2,-2,3,-3], repeat=3)
                 if sum(p) in (-1,-2,-3) and sum(map(abs,p)) <= 7]
        widths = (1,2,3,4,5,6,7)
    for width in widths:
        for j in reversed(range(size-width)):
            for mode in modes:
                if j+(len(mode)-1)*width>=size:
                    continue
                group = holds[j:j+width*len(mode):width]
                if all(b-a+v>=0 for (a,b,x),v in zip(group,mode)):
                    yield tune(k,[(a,v) for (a,b,x),v in zip(group,mode)])


def levers(k):
    # Fixed-time edits, independent of the adjacent run's full chord.
    for i in reversed(edges(k)):
        for dt in (1,2,3,4,6,8):
            if i+dt<=len(k) and i:
                yield k[:i]+(k[i-1],)*dt+k[i+dt:]
            if i>=dt:
                yield k[:i-dt]+(k[i],)*dt+k[i:]
        for d in ("R","L",""):
            if d!=horiz(k[i]):
                yield k[:i]+(steer(k[i],d),)+k[i+1:]


def nudge(k, focus, fr):
    # Use the two sides of the contact, not just key boundaries. The
    # alternative jump button makes a fresh edge during a held jump.
    for j in focus:
        if j<0 or j>=len(k):
            continue
        f = fr[j]
        d = horiz(k[j]) or ("R" if (f.vx or 0)>=0 else "L")
        back = "R" if d=="L" else "L"
        for delta in (0,-1,1,-2,2,-3,3):
            i = j+delta
            if i<0 or i>=len(k):
                continue
            jump = "K" if i and "J" in k[i-1] else "J"
            for h in (d, "", back):
                for value in (steer(k[i],h), h+jump, h+jump+"G", h):
                    yield k[:i]+(value,)+k[i+1:]
            if f.dashes or f.on_ground:
                for value in (d+"DX",d+"Z",d+"X",d+"UX","UX"):
                    yield k[:i]+(value,)+k[i+1:]


def contacts(k, fr):
    key = []
    for i in range(1,min(len(fr),len(k))):
        f,g = fr[i-1],fr[i]
        if (g.on_ground and not f.on_ground or g.state!=f.state or g.dashes!=f.dashes
                or g.vy is not None and f.vy is not None and g.vy+65<f.vy):
            key.append(i)
    return key[::-1]


def suture(k, fr, deep=False):
    # A deletion can misalign a single bit even when its timing is good.
    # Deform the axes independently on either side of that seam.
    es = edges(k)
    anchors = contacts(k,fr)
    if deep:
        anchors = list(dict.fromkeys(anchors+es[::-1]))
    for radius in ((0,1,2,3,5,8) if not deep else (4,6,10,15,20,30)):
        for t in anchors:
            for i in sorted(es, key=lambda i:abs(i-t))[:3]:
                z = k[:i]+k[i+1:]
                for y in dict.fromkeys([t-radius, t+radius,i-radius,i+radius]):
                    if y<0 or y>=len(z):
                        continue
                    for n in (1,2,4):
                        if y+n>len(z):
                            continue
                        for d in ("","R","L"):
                            yield z[:y]+tuple(steer(b,d) for b in z[y:y+n])+z[y+n:]
                        if y:
                            yield z[:y]+(z[y-1],)*n+z[y+n:]
                        if y+n<len(z):
                            yield z[:y]+(z[y+n],)*n+z[y+n:]
