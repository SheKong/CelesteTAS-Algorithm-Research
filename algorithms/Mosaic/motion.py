"""Open-loop actions on the current timeline. No shortening until retrieval."""
from functools import cache
from taslab.fieldkit.desk.tape import buttons


@cache
def settrack(k, track, replacement):
    return buttons("".join(x for x in k if x not in track) + replacement)


def events(keys, frames):
    for i, (k, f) in enumerate(zip(keys, frames)):
        p = frames[i-1] if i else f
        if f.x is None:
            continue
        if (not i or k != keys[i-1] or p.state != f.state or p.on_ground != f.on_ground
                or f.dashes != p.dashes or (p.vy and f.vy and p.vy*f.vy < 0)):
            yield i


def controls(keys, frames, marks, level):
    """Return (intervention start, new buttons, label), including partial holds."""
    n = len(keys)
    points = set(marks)
    if level == 1:
        points = {t+d for t in points for d in (-3, -1, 1, 3)}
    elif level == 2:
        points = set(range(n))
    elif level == 3:
        points = {t+d for t in points for d in range(-5, 5)}
    seen = set()
    for i in sorted(points):
        if not 0 <= i < n or frames[i].x is None:
            continue
        k = keys[i]
        prior = keys[i-1] if i else ""
        if "S" in k or "O" in k:
            continue
        f = frames[i]
        prev = frames[i-1] if i else f
        dash = set(k).difference(prior).intersection("XCZV")
        jump = set(k).difference(prior).intersection("JK")
        ground = prev.on_ground or f.on_ground or f.state == "Climb"

        def offer(track, choices, spans, name):
            for c in choices:
                for w in spans:
                    q = tuple(settrack(x, track, c) for x in keys[i:i+w])
                    while q and q[-1] == keys[i+len(q)-1]:
                        q = q[:-1]
                    if not q:
                        continue
                    a = i
                    while q[0] == keys[a]:
                        a += 1
                        q = q[1:]
                    if (a, q) not in seen:
                        seen.add((a, q))
                        yield a, q, name

        if level < 3:
            width = ((2,5,12,23), (1,4,9,16), (1,2,3,6,10,18))[level]
            yield from offer("LR", ("L","R",""), width, "steer")
            if ground or jump or "J" in k or "K" in k or level == 2:
                key = "K" if "J" in prior else "J"
                yield from offer("JKG", ("", key, key+"G", "G"),
                                 (2,8) if level != 2 else (1,4,6,13), "lift")
            if dash or (level == 1 and prev.dashes) or (level == 2 and prev.dashes and i%2 == 0):
                dirs = ("L","R","U","D","LU","RU","LD","RD")
                for d in dirs:
                    b = "C" if "X" in prior else "X"
                    yield from offer("LRUDXCZV", (d+b,), (5,), "redirect")
                    if level != 1:
                        z = "V" if "Z" in prior else "Z"
                        yield from offer("LRUDXCZV", (d+z,), (5,), "crouch")
            if level == 0:
                yield from offer("UD", ("","D"), (4,12), "vertical")
        else:
            key = "K" if "J" in prior else "J"
            for d in ("R", "L", ""):
                yield from offer("LRUDXCZVJKG", (d+key, d+key+"G", d+"G", d+"D"),
                                 (1,3,7,15), "launch")
                if d and prev.dashes:
                    yield from offer("LRUDXCZVJKG", (d+"DX",d+"UX",d+"Z"), (4,10), "strike")


def gap(f, g):
    if not f or f.x is None or not g or g.x is None:
        return 10000
    return (abs(f.x-g.x) + abs(f.y-g.y)
            + 0.024*(abs(f.vx-g.vx)+abs(f.vy-g.vy))
            + 6*(f.state != g.state) + 4*(f.dashes != g.dashes)
            + 1.5*(f.on_ground != g.on_ground))


def pose(f):
    return (f.x, f.y, f.vx, f.vy, f.state, f.dashes, f.on_ground)


@cache
def graft(old, future, track):
    return settrack(old,track,"".join(c for c in future if c in track))
