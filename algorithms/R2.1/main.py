"""R: event-aligned variable length search. All coordinates are expanded inputs."""
import time

START = time.monotonic()
import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import groupby, islice, product
import json
import os
from pathlib import Path
import random
import signal
import sys
import tempfile

from moves import cuts, mutations, small, drift, relay_up, ricochet, dash, bounds, side, chords
from windows import finish, splice
from stair import climb, zipper, launch

OPTIONS = dict(time=True, stop_on_room=False, stop_on_cutscene=False)
TICK = 170000


class Expired(BaseException):
    pass


def alarm(*_):
    raise Expired()


def elapsed():
    return time.monotonic() - START


def log(**kw):
    print(json.dumps(dict(t=round(elapsed(), 4), **kw)), file=sys.stderr, flush=True)


@lru_cache(None)
def token(k):
    return tape.plan([k])[0][1:]


def plan(keys):
    return [str(len(list(g))) + token(k) for k, g in groupby(keys)]


def unique(seq):
    seen = set()
    for row in seq:
        row = tuple(row)
        if row not in seen:
            seen.add(row)
            yield row


def distance(f, g):
    if f is None or f.x is None or g.x is None:
        return 1000.
    return (abs(f.x-g.x) + abs(f.y-g.y) + .03*(abs(f.vx-g.vx)+abs(f.vy-g.vy))
            + 8*(f.state != g.state) + 7*(f.dashes != g.dashes))


class Search:
    log = staticmethod(log)
    elapsed = staticmethod(elapsed)

    def __init__(self, args, tmp):
        global tape
        self.tmp = tmp
        self.rng = random.Random(args.seed)
        self.ablate = args.ablate
        self.seconds = args.seconds
        self.q = self.steps = self.emitted = self.best = 0
        self.counts = Counter()
        self.seen = set()
        self.meta = m = json.loads((args.case / "case.json").read_bytes())
        if (m["clock"] != "ChapterTime" or m["offset"] != 0
                or m["input_format"] != "fieldkit.digital/1"
                or Path(m["desk"]).name != m["desk"]):
            raise ValueError("unsupported card")
        desk = Path(".local/fieldkit/runs", m["desk"]).resolve()
        sys.path[:0] = [str(desk / "sim"), str(desk / "desk")]
        os.environ.update(DOTNET_PROCESSOR_COUNT="1", CELESTE_SIM_MAPS=str(desk / "desk/maps"),
                          DOTNET_GCHeapHardLimit="24000000", DOTNET_EnableDiagnostics="0")
        import tape
        import sim
        self.base = tuple(tape.parse((args.case / "base.tas").read_text(encoding="ascii")))
        if sha256(tape.render(self.base).encode()).hexdigest() != m["base"]:
            raise ValueError("mother input mismatch")
        self.a, self.b = m["replace"]
        self.lo, self.hi = self.a, self.b
        self.k = self.base[self.a:self.b]
        self.winner_full = self.base
        self.suffix = self.base[self.b:]
        self.s = sim.Sim(str(desk / "desk/start.state"))
        self.start_path = str(desk / "desk/start.state")
        self.origin = self.s.start.frame
        self.cp = 0
        self.cost = 0

    def check(self, r, supplied):
        m = self.meta
        if ([r.stop, r.room, r.detail] != m["terminal"] or r.time_reset or r.warnings
                or not r.time or r.time % TICK or any(k == "death" for _, k, _ in r.events)):
            return False
        used = self.cp + (r.count or len(r.frames))
        if used > supplied or (m.get("consume_all") and used != supplied):
            return False
        rooms = m.get("room_events")
        if rooms:
            fixed = ([(t-self.origin-1,n) for t,e,n in self.ref.events
                      if e == "room" and n in rooms and t <= self.origin+self.cp] if self.cp else [])
            tr = fixed+[(t-self.origin-1, n) for t, e, n in r.events if e == "room" and n in rooms]
            if ([n for t, n in tr] != rooms or tr[0][0] != self.lo
                    or tr[-1][0] != supplied-(len(self.base)-self.hi)):
                return False
        return True

    def prepare(self):
        log(phase="loaded")
        r = self.s.run(plan(self.base), **OPTIONS)
        self.q += 1
        self.steps += len(r.frames)
        if not self.check(r, len(self.base)) or r.time != self.meta["igt"]*TICK:
            raise ValueError("reference did not replay")
        self.ref = r
        log(phase="replayed", used=len(r.frames))
        self.focus(self.lo, self.hi)

    def focus(self, a, b):
        assert self.lo <= a < b <= self.hi
        r = self.ref
        self.a, self.b = a, b
        self.k = self.base[a:b]
        self.suffix = self.base[b:]
        self.frames = r.frames[self.a:]
        self.events = [(t-self.origin-self.a, e, n) for t, e, n in r.events
                       if t > self.origin+self.a]
        self.used = len(r.frames)-self.a
        if self.cp != a:
            path = str(Path(self.tmp, "start.cp"))
            if a:
                r.save(path, a)
            self.s.load(path if a else self.start_path)
            self.cost = r.times[a-1] if a else 0
            self.cp = a
        self.tail_plan = plan(self.suffix)
        log(phase="ready", window=[a,b])

    def batch(self, seq, tag, size=48, rows="last", until=None, room=False):
        it = iter(seq)
        while until is None or elapsed() < until:
            part = list(islice(it, size))
            if not part:
                return
            rs = self.s.run_many([plan(x) for x in part], rows=rows,
                                 **(OPTIONS | dict(stop_on_room=room)))
            self.q += len(rs)
            self.counts[tag] += len(rs)
            self.steps += sum(r.count or len(r.frames) for r in rs)
            yield from zip(part, rs)

    def accept(self, k, tag):
        if self.emitted >= 64 or (self.a,self.b,k) in self.seen or self.a+len(k)+len(self.suffix) > 50000:
            return False
        self.seen.add((self.a,self.b,k))
        self.counts["verify"] += 1
        r = self.s.run(plan(k)+self.tail_plan, **OPTIONS)
        self.q += 1
        self.steps += len(r.frames)
        total = self.a + len(k) + len(self.suffix)
        if self.check(r, total) and not r.partial:
            gain = self.meta["igt"] - (self.cost+r.time)//TICK
            if gain > self.best:
                self.best = gain
                self.emitted += 1
                self.winner = k
                self.winner_full = self.base[:self.a]+k+self.suffix
                log(phase=tag, gain=gain, q=self.q, delta=len(k)-len(self.k))
                patch = self.base[self.lo:self.a]+k+self.base[self.b:self.hi]
                print(json.dumps(dict(patch=tape.render(patch) if patch else "", queries=self.q)), flush=True)
                return True
        return False

    def screen(self, seq, tag, until=None, look=64):
        """Cheap local suffix test; a good projection is never the verdict."""
        n = len(self.k)
        h = min(look, len(self.suffix), self.used-n)
        end = n+max(0, h)
        tail = self.suffix[:max(0, h)]
        final = end >= self.used
        target = self.frames[min(end, self.used)-1]
        limit = self.ref.times[self.a+min(end, self.used)-1] - self.cost
        seen = set()
        order = []
        candidates = (x+tail for x in seq if x and x != self.k)
        for keys, r in self.batch(candidates, tag, until=until):
            # Touching a heart can automatically advance past the local probe.
            at_end = r.stop == self.meta["terminal"][0]
            bound = self.meta["igt"]*TICK-self.cost if at_end else limit
            if r.warnings or not r.time or r.time >= bound - self.best*TICK:
                continue
            k = keys[:-h] if h > 0 else keys
            if at_end:
                if not self.suffix and len(k) < r.count:
                    k += ("",)*(r.count-len(k))
                self.accept(k, tag)
            elif not final and r.stop == "done" and distance(r.last, target) < 18:
                f = r.last
                bucket = (r.time, f.x, f.y, f.vx, f.vy, f.dashes, f.state)
                if bucket not in seen:
                    seen.add(bucket)
                    if tag in ("shoulders","quick_bridge"):
                        order.append((distance(f,target),k))
                        if order[-1][0] < .5 and self.accept(k,tag):
                            return
                    else:
                        self.accept(k, tag)
        for _,k in sorted(order)[:12]:
            if self.accept(k,tag):
                break

    def solve(self):
        n = len(self.k)
        if n <= 30:
            if any("D" in a for a in self.k[:3]) and self.frames[0].vx == 0:
                self.screen(unique(drift(self)), "steer", look=32)
            if not self.best:
                self.screen(unique(small(self)), "shoulders", look=92)
            if self.best:
                return
        if n > 320 and (not self.suffix or any(e=="room" and b<n for b,e,_ in self.events)):
            self.wide()
            return
        # Pair actual outgoing and ready events, not an assumed transition duration.
        exits = []
        for i, (b, e, dest) in enumerate(self.events):
            if e != "room" or b >= n:
                continue
            c = next((t for t, v, d in self.events[i+1:] if v == "entered" and d == dest), n)
            if b < 8 or c >= n or n > 1200:
                continue
            l = max([t for t, v, d in self.events[:i] if v == "entered"] or [0])
            if self.frames[b-1].vy < -50:
                relay_up(self, l, b, c)
            if self.ablate != "route":
                ricochet(self, l, b, c)
            if self.best:
                return
            exits.append((l,b,c))
        self.screen(unique(chords(self.k)), "chords", look=54)
        for triplet in exits:
            self.retime(*triplet)
        if not self.best:
            from variants import extra
            self.screen(unique(extra(self)), "alternates", look=70)
        self.polish()

    def wide(self):
        if self.lo == 0 and self.hi == len(self.base) and self.seconds >= 45:
            from endgame import sweep
            from compress import explore
            sweep(self, elapsed()+max(1,(self.seconds-elapsed())*.35))
            explore(self)
            return
        # Derive the two ends of an editable room pair from this replay.
        k, frames, events = self.k, self.frames, self.events
        positions = bounds(k)
        if self.ablate != "route":
            for b, e, dest in events:
                if e != "room" or b >= len(k):
                    continue
                c = next((t for t,v,d in events if t>b and v=="entered" and d==dest),len(k))
                a = max([t for t,v,d in events if t<b and v=="entered"] or [0])
                hd = [i for i in positions if a <= i < b and dash(k[i]) and side(k[i])
                      and "U" not in k[i] and "D" not in k[i]]
                if len(hd) < 2 or not (29 <= hd[-1]-hd[-2] <= 95):
                    continue
                if not any(g.vy == -140 and g.vx is not None and abs(g.vx) > 100
                           for g in frames[hd[-1]:b]):
                    continue
                y = next((t for t in positions if t >= c and dash(k[t])),len(k))
                if y <= c or y-c > 48:
                    continue
                x = max(a, hd[-2]-12)
                self.focus(self.lo+x, self.lo+y)
                ricochet(self, 0, b-x, c-x)
                if self.best:
                    return
        heart = next((t for t,e,_ in events if e=="heart"), None)
        if heart and heart <= len(k) and self.hi == len(self.base):
            start = max([0, heart-108]+[t for t,e,_ in events if e=="entered" and t < heart])
            self.focus(self.lo+start, self.hi)
            climb(self, heart-start)
            if self.ablate != "route":
                zipper(self)
                if self.best:
                    launch(self)
            if self.best:
                return
            self.focus(self.lo+start, self.hi)
            self.finish_by = elapsed()+max(.4, (self.seconds-elapsed())*.32)
            finish(self, heart-start)
        if self.ablate != "windows":
            splice(self)
            if self.lo==0 and self.hi==len(self.base) and elapsed()<self.seconds-2:
                from endgame import sweep
                sweep(self, self.seconds-1.5)
        else:
            self.focus(self.lo, self.hi)
            self.polish()

    def retime(self, l, b, c):
        """Variable-length release into a room exit; truncate at the real boundary."""
        k = self.k
        old = k[l:b]
        if l or len(old) > 350:
            return
        parts = cuts(old)
        if len(parts) > 38:
            return
        def choices():
            for i in range(len(parts)-1):
                for j in range(i+1, len(parts)):
                    for x, y in product((-1, 1, -2, 2), (0, -1, 1, -2, 2)):
                        if parts[i][0]+x <= 0 or parts[j][0]+y <= 0:
                            continue
                        p = list(parts)
                        p[i] = (p[i][0]+x, p[i][1])
                        p[j] = (p[j][0]+y, p[j][1])
                        yield tuple(a for m, a in p for _ in range(m))+(old[-1],)*10
        exits = set()
        for x, r in self.batch(unique(choices()), "retime", room=True):
            if r.stop != "room" or r.time >= self.ref.times[self.a+b-1]-self.cost-self.best*TICK:
                continue
            f = r.last
            key = (r.count, round(f.x), round(f.y), round(f.vx), round(f.vy))
            if key not in exits:
                exits.add(key)
                self.accept(x[:r.count]+k[b:], "retime")

    def polish(self):
        old = self.k
        # Long chapters: pick active intervals by room, share each fixed prefix.
        if len(old) > 850:
            limits = [t for t,e,_ in self.events if e == "entered" and t < len(old)]
            for start in reversed([0]+limits):
                end = next((t for t,e,_ in self.events if t > start and e in ("room","heart")),
                           min(self.used, len(old)))
                if end-start < 5 or end > len(old):
                    continue
                h = min(end+70, self.used, len(old))
                target = self.frames[h-1]
                limit = self.ref.times[self.a+h-1]-self.cost
                variants = (old[:start]+x+old[end:h] for x in
                            mutations(old[start:end], self.rng, basic=True))
                for x, r in self.batch(variants, "scan", size=32):
                    if r.stop in ("death", "unsupported") or not r.time or r.time >= limit:
                        continue
                    if r.stop == "done" and distance(r.last, target) < 22:
                        self.accept(x+old[h:], "scan")
                    elif r.stop == self.meta["terminal"][0]:
                        self.accept(x+old[h:]+("",)*max(0, r.count-len(x)-len(old[h:])), "scan")
            return
        for _ in range(4):
            root = getattr(self, "winner", old)
            heart = next((t for t,e,_ in self.events if e == "heart"), len(old))
            h = min(len(root), heart + 1)
            self.screen((x+root[h:] for x in unique(mutations(root[:h], self.rng))), "local")
            if root == getattr(self, "winner", old):
                return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--ablate", choices=("late","route","windows"))
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, max(.001, args.seconds-elapsed()-min(1.3,args.seconds*.06)))
    x = None
    try:
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            x = Search(args, tmp)
            x.prepare()
            x.solve()
    except Expired:
        log(phase="budget")
    except (OSError, ImportError, ValueError, RuntimeError, KeyError) as err:
        log(unsupported=str(err))
        return 78
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        if x is not None:
            if x.s.proc.poll() is None:
                x.s.proc.kill()
            x.s.proc.wait()
            log(phase="end", queries=x.q, steps=x.steps, stages=x.counts, gain=x.best)
    return 0


if __name__ == "__main__":
    sys.exit(main())
