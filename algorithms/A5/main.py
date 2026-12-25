"""Weave W, using the sprint S3 digital checkpoint/replay adapter."""
import time
START = time.monotonic()

import argparse
import collections
import functools
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import signal
import sys

TICK = 170000
OPT = dict(time=True, stop_on_room=False, stop_on_cutscene=False)


def now():
    return time.monotonic() - START


def log(phase, **kv):
    print(json.dumps(dict(t=round(now(), 4), phase=phase, **kv)), file=sys.stderr, flush=True)


class Finished(BaseException):
    pass


def cutoff(*args):
    raise Finished()


@functools.lru_cache(None)
def code(buttons):
    return tape.plan([buttons])[0][1:]


def encode(keys):
    return [str(len(list(g)))+code(k) for k, g in itertools.groupby(keys)]


class Sprint:
    elapsed = staticmethod(now)
    log = staticmethod(log)

    def __init__(self, cli):
        self.rng = random.Random(cli.seed)
        self.limit = cli.seconds - min(1.45, cli.seconds*.12)
        self.queries = self.frames = self.sent = self.best = 0
        self.counts = collections.Counter()
        self.engine = None
        self.history = set()
        self.folder = cli.case

    def open(self):
        global tape, sim
        m = self.m = json.loads((self.folder/"case.json").read_bytes())
        if (m["format"] != "taslab.edit/1" or m.get("input_format", "fieldkit.digital/1") != "fieldkit.digital/1"
                or m["clock"] != "ChapterTime" or m["offset"] != 0 or m["desk"] in ("", ".", "..")
                or Path(m["desk"]).name != m["desk"]):
            raise ValueError("unsupported clock, input or desk")
        root = Path(".local/fieldkit/runs", m["desk"]).resolve()
        sys.path[:0] = [str(root/"sim"), str(root/"desk")]
        os.environ.update(CELESTE_SIM_MAPS=str(root/"desk/maps"), DOTNET_EnableDiagnostics="0",
                          DOTNET_PROCESSOR_COUNT="1", DOTNET_GCHeapHardLimit="24000000")
        try:
            import tape
            import sim
        finally:
            del sys.path[:2]
        base = tuple(tape.parse((self.folder/"base.tas").read_text("ascii")))
        if hashlib.sha256(tape.render(base).encode()).hexdigest() != m["base"]:
            raise ValueError("mother checksum mismatch")
        self.a, self.b = m["replace"]
        if not 0 <= self.a < self.b <= len(base):
            raise ValueError("invalid edit window")
        self.base = base
        self.tail = base[self.b:]
        self.initial = self.winner = base[self.a:self.b]
        self.special = tuple(c for c in self.initial if set(c).intersection("SON"))
        self.events = tuple(m.get("room_events", []))
        self.state = str(root/"desk/start.state")
        self.start = sim._read_start(self.state)
        # The first required transition, if any, is at index a (not a-1).
        self.cp = self.a
        self.pre = base[self.cp:self.a]
        self.encoded_tail = encode(self.tail)
        self.engine = self.checkpoint(self.cp)
        log("loaded", cp=self.cp, window=[self.a,self.b])
        r = self.full(self.initial)
        if not self.legal(r, self.initial) or (not self.cp and r.time != m["igt"]*TICK):
            raise ValueError("invalid mother replay")
        self.ref = self.record = r
        self.initial_time = r.time
        log("ready", used=len(r.frames), clock=r.time//TICK)

    def checkpoint(self, pos):
        if not pos:
            return sim.Sim(self.state)
        # A Fieldkit checkpoint contains the unmodified start plus ordinary
        # inputs. No need to run this same prefix a second time to save it.
        st = self.start
        header = dict(format=sim.CHECKPOINT_FORMAT, frame=st.frame+pos, base_frame=st.base_frame,
                      inputs=st.prefix_segments+encode(self.base[:pos]), expect=[], base=json.loads(st.base_text))
        with os.fdopen(os.memfd_create("sprint"), "wb") as f:
            f.write(json.dumps(header, separators=(",",":")).encode())
            f.flush()
            return sim.Sim(f"/proc/{os.getpid()}/fd/{f.fileno()}")

    def legal(self, r, patch):
        n = self.cp + len(r.frames)
        supplied = self.a + len(patch) + len(self.tail)
        if (r.partial or r.time_reset or r.warnings or not r.time or r.time % TICK
                or not r.times or r.time != r.times[-1] or len(r.frames) != len(r.times)
                or [r.stop,r.room,r.detail] != self.m["terminal"] or n > supplied
                or self.m.get("consume_all") and n != supplied
                or any(e=="death" for t,e,d in r.events)):
            return False
        if self.events:
            tr = [(t-self.start.frame-1,d) for t,e,d in r.events if e=="room" and d in self.events]
            if (tuple(d for t,d in tr) != self.events or tr[0][0] != self.a or tr[-1][0] != self.a+len(patch)):
                return False
        return True

    def full(self, patch):
        r = self.engine.run(encode(self.pre+patch)+self.encoded_tail, **OPT)
        self.queries += 1
        self.frames += len(r.frames)
        self.counts["replay"] += 1
        return r

    def offer(self, patch, stage, *, pad=False):
        n = self.a + len(patch) + len(self.tail)
        if not 0 < n <= 50000 or patch in self.history or self.sent >= 64:
            return False
        if tuple(c for c in patch if set(c).intersection("SON"))!=self.special:
            return False
        self.history.add(patch)
        r = self.full(patch)
        # A heart can run for 135 further inputs. Always supply all of them.
        if pad and not self.tail and r.stop==self.m["terminal"][0]:
            extra = self.cp+len(r.frames)-n
            if extra>0:
                return self.offer(patch+("",)*extra,stage)
            if extra<0 and self.m.get("consume_all"):
                return self.offer(patch[:extra],stage)
        if not self.legal(r,patch):
            self.counts["reject"] += 1
            return False
        gain = (self.initial_time-r.time)//TICK
        if gain <= self.best:
            return False
        self.best, self.winner, self.record = gain, patch, r
        self.sent += 1
        line = json.dumps(dict(patch=tape.render(patch) if patch else "", queries=self.queries))
        print(line, flush=True)
        log("win", stage=stage, gain=gain, delta=len(patch)-len(self.initial), q=self.queries)
        return True

    def batch(self, seq, stage, until, *, size=48, rows="last", gate=False):
        it = iter(seq)
        prefix = encode(self.pre)
        while now() < until:
            chunk = list(itertools.islice(it, size))
            if not chunk:
                break
            rs = self.engine.run_many([prefix+encode(k) for k in chunk], rows=rows,
                                      time=True, stop_on_room=gate, stop_on_cutscene=False)
            self.counts[stage] += len(rs)
            self.queries += len(rs)
            self.frames += sum(r.count or len(r.frames) for r in rs)
            yield from zip(chunk, rs)

    def close(self):
        signal.setitimer(signal.ITIMER_REAL, 0)
        if self.engine:
            proc = self.engine.proc
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        log("end", best=self.best, count=self.sent, queries=self.queries, frames=self.frames,
            breakdown=self.counts)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--case", type=Path, required=True)
    p.add_argument("--seconds", type=float, required=True)
    p.add_argument("--seed", type=int, default=0)
    s = Sprint(p.parse_args())
    signal.signal(signal.SIGALRM, cutoff)
    signal.setitimer(signal.ITIMER_REAL, max(.001, s.limit-now()))
    try:
        s.open()
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from cuprelay import solve
        solve(s)
    except Finished:
        log("budget")
    except (ValueError, OSError, RuntimeError, ImportError, KeyError) as e:
        log("unsupported", reason=str(e))
        return 78
    finally:
        s.close()
    return 0


if __name__=="__main__":
    sys.exit(main())
