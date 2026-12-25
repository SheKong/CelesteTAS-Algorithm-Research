"""Variable-length, event-relative local search for full chapters."""
from itertools import islice
from collections import Counter

from moves import bounds, dash, side
from windows import metric


def patches(k, i, depth):
    """One frame out; reassign a short contiguous track before or after it."""
    z = k[:i]+k[i+1:]
    yield z
    if not z:
        return
    events = [t for t in bounds(z) if t and abs(t-i)<=18]
    for t in sorted(events,key=lambda t:abs(t-i)):
        for step in (1,-1,2,-2,3,-3)[:2+depth*2]:
            a,b = sorted((t,t+step))
            if a >= 0 and b <= len(z):
                yield z[:a]+(z[t-1] if step>0 else z[t],)*(b-a)+z[b:]
        if dash(z[t]) and not dash(z[t-1]):
            angle = "".join(c for c in z[t] if c in "UDLR")
            for btn in ("Z","X"):
                yield z[:t]+(angle+btn,)+z[t+1:]
    if depth==0:
        return
    for t in range(max(0,i-9), min(i+9,len(z))):
        key = z[t]
        if dash(key):
            continue
        rest = key.replace("L","").replace("R","")
        for d in ("","R","L"):
            if d != side(key):
                yield z[:t]+(d+rest,)+z[t+1:]
        if not ("J" in key or "K" in key):
            yield z[:t]+(key+"J",)+z[t+1:]
        if depth < 2:
            continue
        for span in (2,4,6):
            chunk = z[t:t+span]
            for d in ("","R","L"):
                yield z[:t]+tuple(d+v.replace("L","").replace("R","") for v in chunk)+z[t+span:]


def rooms(s):
    left = s.lo
    for at,kind,name in s.ref.events:
        i = at-s.origin
        if i <= left or i > s.hi:
            continue
        if kind=="cutscene" and i!=len(s.ref.frames):
            continue
        if kind == "entered":
            left = i
        if kind in ("room","heart","cutscene") and i-left>9:
            yield left,i,kind
            left = i
            if kind in ("heart","cutscene"):
                return


def probe(s, pairs, label):
    it = iter(pairs)
    while part := list(islice(it,96)):
        rows = s.batch((z for _,z in part),label,size=96)
        for (i,_),(x,r) in zip(part,rows):
            yield i,x,r


def early(s,room,depth):
    a,b,event = room
    n = b-a
    k = s.k[:n]
    ref = s.frames
    count = Counter()
    candidates = []
    offsets = [i for i in bounds(k) if i+1 < n and not any(c in k[i] for c in "SON")]
    # Use the same cut index for all edits in a small block. This allows
    # equivalent tapes to be merged across neighboring deletion sites.
    seen = set()
    def first():
        for i in offsets:
            h = min(n, ((i+27)//12)*12)
            for x in patches(k[:h], i, depth):
                if x not in seen:
                    seen.add(x)
                    yield i,x
    archive = {}
    for i,x,r in probe(s,first(),"compress"):
        count["proposed"]+=1
        h = len(x)+1
        if r.stop == s.meta["terminal"][0] and r.time and r.time+s.cost < s.meta["igt"]*170000:
            s.accept(x+s.k[h:],"direct_finish")
            continue
        if r.stop != "done" or r.last is None or not r.time or r.warnings:
            continue
        gain = s.ref.times[a+h-1] - s.cost-r.time
        if gain <= 0:
            continue
        g = r.last
        gap = metric(g,ref[h-1])
        lag = metric(g,ref[h-2])
        if gap>=15 or (lag==0 and gap>0):
            continue
        if h == n and event == "room" and not any(e=="room" for _,e,_ in r.events):
            continue
        score = gap-.25*min(8,lag)
        bucket = (h,g.x,g.y,g.vx,g.vy,g.state,g.dashes,r.time)
        if bucket not in archive:
            archive[bucket] = (score,i,x)
    seen.clear()
    for score,i,x in sorted(archive.values()):
        if count[i] >= 4+3*depth and score>0:
            continue
        count[i] += 1
        candidates.append((i,x))
    seen = set()
    def extend():
        for i,x in candidates:
            n2 = min(s.used, n+58, len(x)+100)
            z = x+s.k[len(x)+1:n2]
            if z not in seen:
                seen.add(z)
                yield i,z
    survivors = {}
    for i,x,r in probe(s,extend(),"align"):
        h = len(x)+1
        if r.stop == s.meta["terminal"][0]:
            if r.time and r.time+s.cost < s.meta["igt"]*170000:
                s.accept(x+s.k[h:],"align")
            continue
        if r.stop != "done" or not r.last or not r.time or r.time+s.cost>=s.ref.times[a+h-1]:
            continue
        g = r.last
        diff = metric(g,ref[h-1])
        if diff > 6 or (metric(g,ref[h-2])==0 and diff>0):
            continue
        survivors.setdefault((h,g.x,g.y,g.vx,g.vy,g.state,g.dashes,r.time), (diff,i,x))
    # The room event is a clock gate, not just a geometric proximity test.
    end = min(s.used,n+88)
    final = {}
    for _,z,r in probe(s, ((i,x+s.k[len(x)+1:end]) for _,i,x in sorted(survivors.values())[:96]),
                       "relay_gate"):
        if r.stop==s.meta["terminal"][0]:
            if r.time and r.time+s.cost < s.meta["igt"]*170000:
                s.accept(z+s.k[end:],"relay_finish")
            continue
        if r.stop!="done" or not r.time or r.time+s.cost>=s.ref.times[a+end-1]:
            continue
        if event=="room":
            times = [t-s.origin-a for t,e,_ in r.events if e=="room"]
            if not times or times[0] >= n:
                continue
        g = r.last
        if metric(g,ref[end-1])<12:
            final.setdefault((g.x,g.y,g.vx,g.vy,g.dashes,r.time),z)
    for z in list(final.values())[:8]:
        s.accept(z+s.k[end:],"room_join")
    s.log(phase="compress",room=[a,b],level=depth,trials=count["proposed"],
          next=len(candidates),survivors=len(survivors),early=len(final),gain=s.best)


def explore(s):
    candidates = list(reversed(list(rooms(s))))
    s.log(phase="intervals", count=len(candidates))
    for depth in (0,1,2):
        if depth:
            s.rng.shuffle(candidates)
        for a,b,kind in candidates:
            # Do not make a checkpoint during an ongoing cutscene or transition.
            if a and not any(t-s.origin==a and e=="entered" for t,e,_ in s.ref.events):
                continue
            s.focus(a,s.hi)
            early(s,(a,b,kind),depth)
