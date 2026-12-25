"""Candidate generators. No stored tapes, case IDs, map names or coordinates."""
from itertools import groupby, product


def cuts(k):
    return [(len(list(g)), key) for key, g in groupby(k)]


def bounds(k):
    return [i for i, v in enumerate(k) if not i or k[i-1] != v]


def dash(k):
    return any(b in k for b in "XCZV")


def chords(k):
    """Retiming one, two or three holds without changing their order.
    Enumerate equally spaced off-beat changes as well as adjacent holds.
    """
    parts = cuts(k)
    order = sorted(range(len(parts)), key=lambda i:min(i,len(parts)-1-i-.5))
    for i in order:
        offset = sum(n for n,_ in parts[:i])
        yield k[:offset]+k[offset+1:]
    rhythms = ((1,-2),(-2,1),(-1,-1,1),(1,-1,-1),(-1,1,-1),
               (1,-2,-1),(-1,-2,1),(1,-1,-2),(-1,1,-2),(-2,1,-1),(-2,-1,1))
    for step,patterns in ((1,rhythms[:5]),(2,rhythms[:5]),(1,rhythms[5:]),
                          (3,rhythms[:5]),(2,rhythms[5:]),(3,rhythms[5:]),
                          (4,rhythms),(5,rhythms)):
        for i in order:
            for changes in patterns:
                last = i+step*(len(changes)-1)
                if last >= len(parts):
                    continue
                p = parts[:]
                for off,dn in enumerate(changes):
                    j = i+step*off
                    n,key = p[j]
                    if n+dn < 1:
                        break
                    p[j] = (n+dn, key)
                else:
                    yield tuple(v for n,v in p for _ in range(n))


def side(k):
    return "R" if "R" in k else "L" if "L" in k else ""


def small(s):
    k = s.k
    n = len(k)-1
    left = s.base[s.a-1] if s.a else k[0]
    right = s.suffix[0] if s.suffix else k[-1]
    for i in bounds(k):
        yield k[:i]+k[i+1:]
    # Reconstruct a short noisy burst from its two shoulders and strongest hold.
    spans = sorted(zip(bounds(k), cuts(k)), key=lambda row: -row[1][0])
    for start, (length, key) in spans[:2]:
        for off in (-1, 0, 1):
            a, b = max(start+off, 0), min(n, start+off+length)
            x = (left,)*a + (key,)*(b-a) + (right,)*(n-b)
            yield x
            if left == right:
                continue
            for m in (2, 1, 3, 4):
                for i in reversed(range(n-m+1)):
                    for btn in (left, right):
                        yield x[:i]+(btn,)*m+x[i+m:]


def drift(s):
    k = s.k
    # Falling beside a wall: steer into free space before re-grabbing the lip.
    js = [i for i, key in enumerate(k) if "J" in key or "K" in key]
    if not js or js[0] < 4:
        return
    d = side(k[js[0]]) or side(k[-1]) or "R"
    away = "L" if d == "R" else "R"
    j = "J" if "J" in k[js[0]] else "K"
    alt = "K" if j == "J" else "J"
    a = js[0]
    v = "D" if "D" in k[a-1] else ""
    direc = (away+v, v, d+v)
    for step in range(55):
        hold = min(a, s.rng.randrange(1, 7))
        fall = (direc[0],)*hold + tuple(s.rng.choices(direc, weights=[2, 5, 1], k=a-hold))
        for length in (len(js), len(js)-1, len(js)+1):
            for grab in (2, 1, 3, 0):
                tail = len(k)-1-a-length
                if length <= grab or tail < 0:
                    continue
                yield fall+(j,)+(alt+"G",)*grab+(d+alt,)*(length-grab-1)+(d,)*tail


def mutations(k, rng, basic=False):
    where = bounds(k)
    edits = sorted(where, key=lambda i: (not (i+1 < len(k) and dash(k[i+1])), -i))
    for i in edits:
        yield k[:i]+k[i+1:]
    if basic:
        return
    for radius in (1, 2, 5, 10, 20):
        pairs = [(x, y) for i, x in enumerate(where) for j, y in enumerate(where)
                 if abs(i-j) <= radius and (radius == 1 or abs(i-j) > radius//2)]
        rng.shuffle(pairs)
        for x, y in pairs:
            if y == 0:
                continue
            for step in (1, -1, 2, -2):
                lo, hi = min(y, y+step), max(y, y+step)
                if lo < 0 or hi > len(k) or lo <= x < hi:
                    continue
                btn = k[y-1] if step > 0 else k[y]
                z = k[:lo]+(btn,)*(hi-lo)+k[hi:]
                yield z[:x]+z[x+1:]


def relay_up(s, l, b, c):
    """Upward exits: bank speed with a climb jump, probe after transition,
    then solve the dash/jump approach and the wall release jointly.
    """
    k = s.k
    dashes = [i for i in bounds(k) if dash(k[i])]
    pre = [i for i in dashes if l <= i < b]
    post = [i for i in dashes if i >= c]
    if not pre or len(post) < 2 or "U" not in k[pre[-1]]:
        return
    u, x, y = pre[-1], post[0], post[1]
    d = side(k[x])
    if not d or "U" not in k[y] or y-c < 15 or b-u > 48:
        return
    j = next((i for i in range(u+1, b) if "J" in k[i] or "K" in k[i]), None)
    if j is None:
        return
    other = "L" if d == "R" else "R"
    def fronts():
        for brake, delay, jump, span in product((other+"J", "", d+"J", "J", other, d),
                                                (0, -1, 1), (-1, 0, 1, -2, 2), (7, 6, 8, 5)):
            t = u+delay
            if t < l:
                continue
            z = k[:t] + ((brake,) if brake else ()) + k[u:j+jump]
            yield z+(d+"J",)*span+(d+"KG", d+"JG")+(d,)*8
    trans = k[b:c]
    offer = {k[:b]}
    for z, r in s.batch(fronts(), "bank", room=True):
        if r.stop == "room" and r.count <= b+6 and (s.ablate != "late"
                or r.time <= s.ref.times[s.a+b-1]-s.cost):
            offer.add(z[:r.count])
    ranked = {}
    facing = 1 if d == "R" else -1
    for z, r in s.batch((p+trans+(d,)*4 for p in sorted(offer)), "probe"):
        if r.stop == "done" and r.last and r.last.x is not None:
            f = r.last
            key = (round(f.x, 1), round(f.vx, 1), f.y, f.vy)
            score = facing*(f.x + f.vx*.16) - 2*(len(z)-c-4)
            if key not in ranked or ranked[key][0] < score:
                ranked[key] = (score, z[:-4])
    top = [z for _, z in sorted(ranked.values(), reverse=True)[:12]]
    upper = k[y:]
    rel = next((i for i,v in enumerate(upper) if "J" in v or "K" in v), None)
    release = [upper]
    if rel is not None:
        width = next(n for n, v in cuts(upper[rel:]))
        if width >= 3:
            for t in (2, 1, 3, 4):
                if t < width:
                    release.append(upper[:rel+width-t]+(d,)*t+upper[rel+width:])
    hold = next((i-x for i in range(x+1, y) if not dash(k[i])), y-x)
    # Start horizontal dash earlier but keep the edge jump buffer in place.
    def middles():
        for v in top:
            for dist in (4, 3, 5, 2, 1, 6, 7, 0):
                size = y-c-dist
                for wait in range(max(1, x-c-4), x-c+2):
                    for arc in (hold+x-c-wait, hold):
                        if size > wait+arc:
                            yield v+(d,)*wait+(k[x],)*arc+(k[y-1],)*(size-wait-arc)
    from itertools import islice
    s.screen(islice((p+tail for p in dict.fromkeys(middles()) for tail in release), 1100),
             "relay", look=48)


def ricochet(s, l, b, c):
    """Explore high/low branches between two horizontal dashes and a ledge."""
    k, f = s.k, s.frames
    hd = [i for i in bounds(k) if l <= i < b and dash(k[i])
          and side(k[i]) and "U" not in k[i] and "D" not in k[i]]
    if len(hd) < 2:
        return
    u, v = hd[-2:]
    d = side(k[u])
    if side(k[v]) != d or not (29 <= v-u <= 95) or b-v < 20:
        return
    if not any(f[i].vy < -90 and f[i-1].vy > f[i].vy+40 and f[i].state == "Normal"
               for i in range(v, b) if f[i].vy is not None):
        return
    direction = 1 if d == "R" else -1
    drift0 = next((i for i in range(u, v) if f[i].vy >= 150), u+32) - u
    def first():
        for i in range(max(l, u-11), u+6):
            for down in (12, 6):
                fall = drift0+1
                yield k[:min(i,u)]+(d,)*max(0,i-u)+(k[u],)+(d,)*(fall-1)+(d+"D",)*down+(d,)*20
    raised = set()
    for a, r in s.batch(first(), "fall", rows=max(0, u+drift0-12)):
        for g in r.frames:
            if g.vy == -140 and g.state == "Normal" and g.dashes > 0:
                raised.add(a[:g.frame-s.origin-s.a])
                break
    if not raised:
        return
    def cross():
        for z in sorted(raised):
            for gap in (10, 11, 9, 12, 8, 13):
                yield z+(d,)*gap+(k[v],)+(d,)*24
    hits = {}
    for z, r in s.batch(cross(), "cross", rows=max(0, v-8)):
        for g in r.frames:
            if g.vy == -140 and g.vx*direction > 175 and g.dashes == 0:
                t = g.frame-s.origin-s.a
                sig = (round(g.x, 1), round(g.y, 1), t)
                hits.setdefault(sig, z[:t])
                break
    hits = sorted(hits.items(), key=lambda row: row[0][2]-direction*row[0][0]/3+row[0][1]/12)
    if not hits:
        return
    def over():
        for _, z in hits[:10]:
            for n in (8, 9, 7, 10):
                yield z+(d+"J",)*n+(d,)*(b+10-len(z)-n)
    exits = {}
    footholds = {}
    def record(z, r):
        if r.stop == "room":
            g = r.last
            key = (round(g.y), round(g.vy), round(g.vx))
            if key not in exits or len(exits[key]) > r.count:
                exits[key] = z[:r.count]
    def landing(z, r):
        record(z, r)
        for g in r.frames:
            i = g.frame-s.origin-s.a
            if g.on_ground and g.vx*direction >= 70:
                footholds[z[:i-1]] = i+(f[b-1].x-g.x)*direction*60/(g.vx*direction+20)
                break
    grabs = set()
    for z, r in s.batch(over(), "ledge", rows=v+20, room=True):
        landing(z, r)
        for g in r.frames:
            i = g.frame-s.origin-s.a
            if not g.on_ground and g.vx == 0 and g.state == "Normal":
                if abs(g.y-f[b-1].y) > 20:
                    break
                for off in range(0, 3):
                    p = z[:i-1-off]
                    grabs.add(p+(d+"KG", d+"JG")+(d,)*46)
                break
    for z, r in s.batch(sorted(grabs), "grab", rows=v+24, room=True):
        landing(z, r)
    def jump():
        for z in sorted(footholds, key=footholds.get)[:6]:
            for i in (0, 1):
                for length in ((1, 3, 5, 7, 6) if not i else (1, 3)):
                    yield z+(d,)*i+(d+"K",)*length+(d,)*36
    for z, r in s.batch(jump(), "kick", room=True):
        record(z, r)
    s.log(phase="bridges", raised=len(raised), cross=len(hits), grabs=len(grabs),
        ledges=len(footholds), exits=len(exits), first=min(map(len,exits.values()), default=None))
    ranked = sorted(exits, key=lambda a: (len(exits[a]), -a[2]*direction, abs(a[1]+32)))
    bridge(s, [exits[i] for i in ranked], b, c, d)


def bridge(s, front, b, c, d):
    """Keep different entry speeds and search for a synchronized suffix latch."""
    k = s.k
    trans, tail = k[b:c], k[c:]
    if not front:
        return
    n = len(tail)
    if n > 48 or n<8:
        s.screen((z+trans+tail for z in front[:20]), "straight", look=125)
        return
    # Retain the potential speed stored through the transition and retime the
    # first jump. Re-steer without changing the second jump's buffer.
    where = bounds(tail)
    pulses = [i for i, v in enumerate(tail) if any(j in v and (not i or j not in tail[i-1])
                                                  for j in "JK")]

    def rhythms(p, width):
        if len(pulses) < 2:
            return
        # Two corner boosts. Take their periods from rising button edges;
        # neutralize the direction while switching jump buffers at the lip.
        for end in (width-2, width-1):
            for gap in dict.fromkeys([b-a for a,b in zip(pulses, pulses[1:]) if b-a>2]
                                     + [width//2, width//2-1, width//2+1]):
                start = end-gap
                if start < 2 or gap < 3:
                    continue
                for lead in (0, 2, start):
                    for brake in (2, 1, 0):
                        x = [d]*width
                        x[lead:start] = [d+"J"]*max(0, start-lead)
                        for pos in (start, end-1):
                            for i,j in enumerate("KJ"):
                                x[pos+i] = ("" if i < brake else d)+j
                        yield p+trans+tuple(x)
    def trials(active):
        for change in range(1, 5):
            for p in front[:10]:
                if b-len(p)+change <= s.best or len(p)+len(trans)+n-change != active:
                    continue
                for i in where[:5]:
                    if i+change >= n:
                        continue
                    for width in (0, 1, 2, 3, 4, 6, 8):
                        if i+change+width > n:
                            continue
                        for key in (d, d+"J", "", "J", d+"K"):
                            yield p+trans+tail[:i]+(key,)*width+tail[i+change+width:]
    h = min(7, len(s.suffix))
    if not h:
        return
    goal = s.frames[len(k)+h-1]
    # Interleave different lengths, testing the shortest direct bridge first.
    fast = (z for reduction in (2,1,0) for z in rhythms(front[0],n-reduction))
    s.screen(dict.fromkeys(fast), "quick_bridge", look=110)
    s.screen((z+trans+tail for z in front[:20]), "straight", look=125)
    for shorten in (1, 2, 3):
        active = len(front[0])+len(trans)+n-shorten
        if s.best >= len(k)-active:
            continue
        best = {}
        attempts = (x for p in front[:2] for x in rhythms(p,active-len(p)-len(trans)))
        s.screen(dict.fromkeys(attempts), "rhythm", look=100)
        if s.best >= len(k)-active:
            continue
        variants = (x+s.suffix[:h] for x in dict.fromkeys(trials(active)))
        for x, r in s.batch(variants, "latch", size=64):
            if r.stop != "done" or r.last.x is None:
                continue
            g = r.last
            cost = abs(g.x-goal.x)+abs(g.y-goal.y)+.1*(abs(g.vx-goal.vx)+abs(g.vy-goal.vy))
            sig = (g.x, g.y, g.vx, g.vy, r.time)
            if sig not in best:
                best[sig] = cost, x[:-h]
                if cost < .35 and s.accept(x[:-h], "matched"):
                    break
        nearest = sorted(best.values())[:14]
        s.log(phase="latch_min", delta=len(k)-active, best=nearest[0][0] if nearest else None)
        s.screen((x for _,x in nearest), "nearest", look=110)
        if nearest and nearest[0][0] > 3:
            break
    s.screen((p+trans+tail[i:] for p in front[:12] for i in (0, 1, 2)), "coast", look=110)
