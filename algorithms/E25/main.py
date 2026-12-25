"""Ember. Single-case digital input search, one unmodified simulator."""
import time
START = time.monotonic()
import argparse
from collections import Counter
import hashlib
from itertools import groupby
import json
import os
from pathlib import Path
import random
import signal
import subprocess
import sys

TICK = 170000


def now():
    return time.monotonic()-START


def log(stage, **kv):
    print(json.dumps(dict(t=round(now(),4),stage=stage,**kv)),file=sys.stderr,flush=True)


class Stop(BaseException):
    pass


def stop(*_):
    raise Stop


class Engine:
    def __init__(self, path, seed, seconds):
        self.folder = path
        self.rng = random.Random(seed)
        self.limit = seconds-min(.48,.1*seconds)
        self.proc = None
        self.queries = self.sent = self.best = 0
        self.counts = Counter()
        self.checked = set()
        self.codes = {}

    def call(self,req):
        self.proc.stdin.write(json.dumps(req,separators=(",",":")).encode()+b"\n")
        self.proc.stdin.flush()
        data = self.proc.stdout.readline()
        if not data:
            raise RuntimeError("sim exited")
        r = json.loads(data)
        if not r.get("ok"):
            raise ValueError(r.get("error","simulation failed"))
        return r

    def encode(self,keys):
        out = []
        for key,g in groupby(keys):
            if key not in self.codes:
                self.codes[key] = self.tape.plan([key])[0][1:]
            out.append(str(len(list(g)))+self.codes[key])
        return out

    def load(self):
        m = self.m = json.loads((self.folder/"case.json").read_bytes())
        if (m["format"]!="taslab.edit/1" or m.get("input_format","fieldkit.digital/1")!="fieldkit.digital/1"
            or m["clock"]!="ChapterTime" or m["offset"] or not m["desk"]
            or Path(m["desk"]).name!=m["desk"] or m["desk"] in (".","..")):
            raise ValueError("unsupported task")
        run = Path(".local/fieldkit/runs",m["desk"]).resolve()
        sys.path.insert(0,str(run/"desk"))
        import tape
        self.tape = tape
        base = tuple(tape.parse((self.folder/"base.tas").read_text("ascii")))
        if hashlib.sha256(tape.render(base).encode("ascii")).hexdigest()!=m["base"]:
            raise ValueError("input mismatch")
        a,b = m["replace"]
        if not 0<=a<b<=len(base):
            raise ValueError("bad window")
        self.a,self.b,self.tail = a,b,base[b:]
        self.patch = base[a:b]
        self.rest = self.encode(self.tail)
        self.room_events = m.get("room_events",[])
        env = dict(os.environ,CELESTE_SIM_MAPS=str(run/"desk/maps"),DOTNET_PROCESSOR_COUNT="1",
                   DOTNET_EnableDiagnostics="0",DOTNET_GCHeapHardLimit="20000000",
                   DOTNET_TieredCompilation="0")
        self.proc = subprocess.Popen([run/"sim/celeste-sim","serve"],stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env)
        state = run/"desk/start.state"
        obj = json.loads(state.read_bytes())
        start = obj.get("base",obj)
        f = start.get("state",start.get("state0",start)).get("frame",0)
        pre = obj.get("inputs",[]) if "base" in obj else []
        self.origin = obj["frame"] if pre else f
        # This is a replay checkpoint: the unmodified snapshot plus actual prefix.
        if a:
            cp = dict(format="celeste-sim-checkpoint/1",base_frame=f,frame=self.origin+a,
                      base=start,inputs=pre+self.encode(base[:a]),expect=[])
            with os.fdopen(os.memfd_create("ember"),"wb") as fd:
                fd.write(json.dumps(cp,separators=(",",":")).encode())
                fd.flush()
                self.call({"state":f"/proc/{os.getpid()}/fd/{fd.fileno()}"})
        else:
            self.call({"state":str(state)})
        self.origin += a
        self.record = r = self.full(self.patch)
        if not self.valid(self.patch,r) or (not a and r["time"]!=m["igt"]*TICK):
            raise ValueError("invalid mother replay")
        self.control = r["time"]
        self.checked.add(self.patch)
        log("ready",edit=len(self.patch),tail=len(self.tail),used=len(r["frames"]),
            time=self.control//TICK,base=m["igt"])

    def valid(self,p,r):
        used = len(r["frames"])
        n = len(p)+len(self.tail)
        if (not used or r.get("warnings") or r.get("timeReset") or not r.get("time")
            or r["time"]%TICK or used!=len(r["times"]) or r["times"][-1]!=r["time"]
            or used>n or self.m.get("consume_all") and used!=n
            or [r["stop"],r.get("room"),r.get("detail")]!=self.m["terminal"]
            or any(e=="death" for _,e,_ in r.get("events",[]))):
            return False
        if self.room_events:
            tr = [(t-self.origin-1,d) for t,e,d in r["events"] if e=="room" and d in self.room_events]
            if [d for _,d in tr]!=self.room_events or tr[0][0] or tr[-1][0]!=len(p):
                return False
        return True

    def full(self,p):
        self.queries += 1
        self.counts["full"] += 1
        return self.call(dict(inputs=self.encode(p)+self.rest,time=True,stop_on_cutscene=False,
                              stop_on_room=False,stop_on_death=True))

    def batch(self,plans,stage,gate=False):
        req = [dict(inputs=self.encode(p),rows="last",time=True,stop_on_room=gate,
                    stop_on_cutscene=False,stop_on_death=True) for p in plans]
        if not req:
            return []
        self.queries += len(req)
        self.counts[stage] += len(req)
        rows = self.call(dict(batch=req))["results"]
        if len(req)!=len(rows) or not all(row.get("ok") for row in rows):
            raise RuntimeError("incomplete simulator response")
        return rows

    def offer(self,p,stage):
        if p in self.checked or self.sent>=64 or not 0<self.a+len(p)+len(self.tail)<=50000:
            return False
        self.checked.add(p)
        r = self.full(p)
        if not self.valid(p,r):
            self.counts["failed"] += 1
            return False
        gain = (self.control-r["time"])//TICK
        if gain<=self.best:
            return False
        self.best,self.record,self.patch = gain,r,p
        self.sent += 1
        print(json.dumps(dict(patch=self.tape.render(p) if p else "",queries=self.queries)),flush=True)
        log("win",source=stage,saved=gain,delta=len(p)-(self.b-self.a),q=self.queries)
        return True

    def close(self):
        signal.setitimer(signal.ITIMER_REAL,0)
        if self.proc:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait()
        log("end",best=self.best,queries=self.queries,counts=self.counts)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--case",required=True,type=Path)
    cli.add_argument("--seconds",required=True,type=float)
    cli.add_argument("--seed",default=0,type=int)
    args = cli.parse_args()
    s = Engine(args.case,args.seed,args.seconds)
    signal.signal(signal.SIGALRM,stop)
    signal.setitimer(signal.ITIMER_REAL,max(.001,s.limit-now()))
    try:
        s.load()
        from optimize import solve
        solve(s)
    except Stop:
        log("budget")
    except (ValueError,KeyError,RuntimeError,OSError,ImportError) as exc:
        log("unsupported",reason=str(exc))
        return 78
    finally:
        s.close()
    return 0


if __name__=="__main__":
    sys.exit(main())
