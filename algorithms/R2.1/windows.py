"""Trace-guided edits with a short probe, a second gate, then full replay."""
from itertools import product

from moves import bounds, dash, side


def different(seq):
    seen = set()
    for k in seq:
        if k not in seen:
            seen.add(k)
            yield k


def finish(s, heart):
    k, f = s.k, s.frames
    if heart < 8:
        return
    last = f[heart-1]
    if last.x is None:
        return
    # Try an earlier dash on heart contact. Unlike a tape-length test this
    # also admits additional freeze and preserves all explicit post-heart inputs.
    def hits():
        for i in range(heart-2, max(0, heart-32), -1):
            g = f[i-1]
            if g.x is None:
                continue
            d = "R" if g.x < last.x else "L"
            vert = "U" if g.y > last.y else "D"
            for angle in (d+vert, d, vert):
                for key in ("X", "Z"):
                    yield k[:i]+(angle+key,)*(heart-i+3)

    def kicks():
        # Rewrite the release after a vertical dash as a short turn and a
        # buffered climb jump. Measure the outcome, including bounced hearts.
        starts = [i for i in bounds(k[:heart]) if dash(k[i]) and "U" in k[i]
                  and heart-i >= 15]
        if not starts:
            return
        start = starts[-1]
        end = next((i for i in range(start+5, heart) if f[i].state != "Dash"), start+14)
        d = "R" if f[start].x < last.x else "L"
        back = "L" if d=="R" else "R"
        for delay in (1, 0, -1, 2):
            p = k[:end+delay]
            for turn, hold, dirn in product((1, 0, 2, 3), (3, 4, 2, 1, 5, 7), (back,d,"")):
                z = p+(back,)*turn+(dirn+"JG",)*hold
                for angle in (d+"D", d, d+"U"):
                    yield z+(angle+"X",)*max(4,heart-len(z)+4)

    def shift():
        for i in reversed(bounds(k[:heart])):
            for j in reversed(bounds(k[max(0,i-16):i+1])):
                t = max(0,i-16)+j
                for a in (-1, 1):
                    x = k[:t]+k[t+1:heart+3]
                    if 1 <= i < len(x):
                        yield x[:i-1]+(x[i] if a<0 else x[i-1],)*2+x[i+1:]

    for gen, tag in ((kicks, "wall"), (hits, "heart"), (shift,"end_shift")):
        for z,r in s.batch(different(gen()), tag, size=64, until=s.finish_by):
            if r.stop != s.meta["terminal"][0] or not r.time or r.time+s.cost >= (s.meta["igt"]-s.best)*170000:
                continue
            if len(z) < r.count:
                z += ("",)*(r.count-len(z))
            s.accept(z, tag)


def metric(f, g):
    if f is None or f.x is None or g.x is None:
        return 10000.
    return (abs(f.x-g.x)+abs(f.y-g.y)+.025*(abs(f.vx-g.vx)+abs(f.vy-g.vy))
            +5*(f.state != g.state)+4*(f.dashes != g.dashes)+2*(f.on_ground != g.on_ground))


def repairs(k, t, pivot):
    # Deletion is already applied. Shift a nearby edge or repaint a short
    # movement track; never read keys outside the authorized window.
    n = len(k)
    a, b = max(1,t-12), min(n,t+17)
    where = sorted((i for i in range(a,b) if k[i] != k[i-1]), key=lambda i:abs(i-t))
    for i in where[:7]:
        for dx in (1,-1,2,-2):
            lo,hi = sorted((i,i+dx))
            if lo >= 0 and hi <= n:
                yield k[:lo]+(k[i-1] if dx>0 else k[i],)*(hi-lo)+k[hi:]
    for i in (t-2, t, t+1, pivot-3, pivot-1):
        if not a <= i < b or dash(k[i]):
            continue
        rest = k[i].replace("R","").replace("L","")
        for d in ("","R","L"):
            if d+rest != k[i]:
                yield k[:i]+(d+rest,)+k[i+1:]


def splice(s):
    """Focus on input islands around speed/ability changes. Keep repairable
    misses, but only run long tails after testing a second downstream gate.
    """
    base = s.base
    end = min(s.hi, len(s.ref.frames))
    events = [(t-s.origin, e) for t,e,_ in s.ref.events]
    end = min([end]+[t for t,e in events if e=="heart"])
    f = s.ref.frames
    intervals = []
    a = s.lo
    for t,e in events+[(end,"room")]:
        if t > end:
            continue
        if e == "entered" and t >= s.lo:
            a = t
        if e != "room" or t <= a:
            continue
        starts = [a+i for i in bounds(base[a:t])]
        pivots = [i for i in range(max(1,a),t)
                  if f[i].x is not None and f[i-1].x is not None and
                  (f[i].state != f[i-1].state or f[i].dashes != f[i-1].dashes
                   or abs(f[i].vx-f[i-1].vx)>70 or abs(f[i].vy-f[i-1].vy)>85)]
        if len(starts) >= 3:
            intervals.append((a,t,starts,pivots))
        a = t
    # Long rooms contain many independent local tests. Prefer high contact
    # density with a bonus for short prefixes and repeated direction changes.
    intervals.sort(key=lambda p: (p[0]//2400, -len(p[3])/(p[1]-p[0]+40)))
    if not intervals:
        return
    old_start = None
    for a,b,starts,pivots in intervals:
        if old_start is None or a < old_start or a-old_start > 750:
            s.focus(a,s.hi)
            old_start = a
        k = s.k
        tasks = []
        for i in starts:
            if any(c in base[i] for c in "SON"):
                continue
            p = next((j for j in pivots if j >= i+3), b)
            target = min(b, i+50, max(i+13,p+6))
            if target-i < 4:
                continue
            tasks.append((i-s.a, p-s.a, target-s.a))
        if not tasks:
            continue
        def trial():
            for i,p,h in tasks:
                yield k[:i]+k[i+1:h]
        ranked = []
        confirm = []
        for (i,p,h),(z,r) in zip(tasks, s.batch(trial(), "delete", size=64)):
            if r.stop == "done" and r.time+s.cost < s.ref.times[s.a+h-1]:
                cost = metric(r.last, f[s.a+h-1])
                if cost <= 6:
                    confirm.append((z,h))
                if cost < 50:
                    ranked.append((cost,i,p,h,z))
            elif r.stop == s.meta["terminal"][0]:
                s.accept(z+k[h:], "direct")
        gate(s,confirm,b)
        retry = []
        # Quota per room prevents one compliant but unproductive site from
        # taking all the budget. The score is a ranking, not state equality.
        for cost,i,p,h,z in sorted(ranked)[:9]:
            for x in different(repairs(z,i,p-1)):
                if x != z:
                    retry.append((x,h))
        confirmed = []
        for (_,h),(x,r) in zip(retry, s.batch((x for x,h in retry),"repair",size=72)):
            if r.stop == "done" and r.time+s.cost < s.ref.times[s.a+h-1]:
                cost = metric(r.last,f[s.a+h-1])
                if cost <= 3.5:
                    confirmed.append((cost,x,h))
            elif r.stop == s.meta["terminal"][0]:
                s.accept(x+k[h:], "repaired_finish")
        gate(s,[(x,h) for _,x,h in sorted(confirmed)[:36]],b)
        s.log(phase="room", start=a, end=b, probes=len(tasks), near=len(confirm),
              repairs=len(retry), matched=len(confirmed), gain=s.best)


def gate(s, items, b):
    if not items:
        return
    seq = []
    for z,h in items:
        end = min(s.used, len(s.k), h+124, b-s.a+64)
        seq.append((z+s.k[h:end],end))
    passed = {}
    for (_,end),(x,r) in zip(seq, s.batch((k for k,end in seq), "gate")):
        if r.warnings or not r.time:
            continue
        if r.stop == s.meta["terminal"][0]:
            s.accept(x+s.k[end:], "terminal")
        elif r.stop == "done" and r.time+s.cost < s.ref.times[s.a+end-1]:
            g = r.last
            cost = metric(g,s.frames[end-1])
            if cost < 4:
                sig = (end, r.time, g.x, g.y, g.vx, g.vy, g.state, g.dashes)
                passed.setdefault(sig, (cost,x,end))
    for _,x,end in sorted(passed.values())[:5]:
        s.accept(x+s.k[end:], "join")
