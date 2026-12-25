"""Carry each validated suffix into an earlier gate. No site masks or donors."""
import time
START = time.monotonic()

import argparse
from collections import Counter
from functools import cache
from itertools import groupby, islice, zip_longest
import json
import os
from pathlib import Path
import sys
import tempfile

from taslab.bench import Case
from taslab.fieldkit.desk import tape
from motion import controls, events, settrack, gap, pose

OPT = dict(stop_on_room=False,stop_on_cutscene=False,time=True)
STEP = 170000


def now():
    return time.monotonic()-START


def log(phase,**kw):
    print(json.dumps(dict(t=round(now(),4),phase=phase,**kw)),file=sys.stderr,flush=True)


@cache
def code(k):
    return tape.plan((k,))[0][1:]


def plan(keys):
    return [str(len(list(g)))+code(k) for k,g in groupby(keys)]


def heal(k):
    for tr in ("LR","JKG","UD","XCZV","LRUD"):
        values = ["".join(c for c in x if c in tr) for x in k]
        edges = [0]+[i for i in range(1,len(k)) if values[i]!=values[i-1]]+[len(k)]
        for a,b in zip(edges,edges[1:]):
            for key in dict.fromkeys([values[a-1] if a else "",values[b] if b<len(k) else ""]):
                if key==values[a]:
                    continue
                for w in dict.fromkeys([b-a,2,4,6,9]):
                    if w<=min(b-a,18):
                        for j in dict.fromkeys([a,b-w]):
                            body = tuple(settrack(x,tr,key) for x in k[j:j+w])
                            yield k[:j]+body+k[j+w:],["heal",tr,j,w,key]


def proposals(k,f):
    marks = list(events(k,f))
    def control(level):
        for i,chunk,kind in controls(k,f,marks,level):
            yield k[:i]+chunk+k[i+len(chunk):],[kind,i,len(chunk)]
    seen = {k}
    for group in zip_longest(heal(k),control(0),control(1)):
        for row in group:
            if row and row[0] not in seen:
                seen.add(row[0])
                yield row
    for pair in control(2):
        if pair[0] not in seen:
            seen.add(pair[0])
            yield pair


def windows(case,ref):
    ready = 0
    for t,e,name in ref.events:
        step = t-ref.base_frame
        if e=="entered":
            ready = step
        elif e=="room":
            end = step-2
            start = max(case.begin,ready,end-56)
            if end<=case.end and end-start>=6:
                yield start,end,name
            ready = step


class Chain:
    def __init__(self,c,s,tmp,seconds):
        self.s,self.c,self.tmp = s,c,tmp
        self.until = seconds-1.8
        self.ref = s.run(plan(c.base),**OPT)
        self.q = self.steps = self.best = self.wins = 0
        self.counts = Counter()
        self.note("mother",[self.ref])
        self.current = c.base
        self.frames = self.ref.frames
        self.times = self.ref.times
        if not self.valid(self.ref,0,len(c.base)) or self.ref.time!=c.igt*STEP:
            raise ValueError("bad mother")
        self.origin = self.ref.base_frame
        self.initial = s.start.path

    def valid(self,r,a,n):
        return ((r.stop,r.room,r.detail)==self.c.terminal and not r.partial
                and not r.warnings and not r.time_reset and r.time and not r.time%STEP
                and not any(e=="death" for _,e,_ in r.events)
                and len(r.frames)+a<=n and (not self.c.consume_all or len(r.frames)+a==n))

    def note(self,stage,rs):
        self.q += len(rs)
        self.counts[stage] += len(rs)
        self.steps += sum(len(r.frames) if r.count is None else r.count for r in rs)

    def accept(self,a,b,body,why):
        cand = self.current[:a]+body+self.current[b:]
        r = self.s.run(plan(cand[a:]),**OPT)
        self.note("full",[r])
        if not self.valid(r,a,len(cand)):
            return False
        self.counts["valid"] += 1
        prefix = self.ref.times[a-1] if a else 0
        gain = self.c.igt-(prefix+r.time)//STEP
        if gain<=self.best:
            return False
        self.frames = self.ref.frames[:a]+r.frames
        self.times = self.ref.times[:a]+[prefix+x for x in r.times]
        delta = b-a-len(body)
        self.current = cand
        out = cand[self.c.begin:len(cand)-(len(self.c.base)-self.c.end)]
        log("win",gain=gain,delta=delta,increment=gain-self.best,q=self.q,
            why=["carry",a,b,len(body),why])
        self.best = gain
        self.wins += 1
        print(json.dumps(dict(patch=tape.render(out),queries=self.q)),flush=True)
        return True

    def gate(self,a,b,target,deadline):
        assert self.current[:b+2]==self.c.base[:b+2]
        self.s.load(self.ref.save(str(Path(self.tmp)/"cp"),a) if a else self.initial)
        if self.s.start.frame!=self.origin+a:
            raise ValueError("checkpoint mismatch")
        self.counts["gates"] += 1
        start = self.ref.times[a-1] if a else 0
        k = self.current[a:b+2]
        controls = proposals(k,self.frames[a:b+2])
        h = min(len(self.frames),b+100)
        seen, tried = set(), set()
        while now()<deadline:
            block = list(islice(controls,64))
            if not block:
                break
            rs = self.s.run_many([plan(x) for x,_ in block],rows="last",
                                 stop_on_room=True,stop_on_cutscene=False,time=True)
            self.note("drive",rs)
            pool = []
            for (x,why),r in zip(block,rs,strict=True):
                if r.stop!="room" or r.detail!=target or r.warnings or r.time_reset:
                    continue
                t = r.count if r.count is not None else len(r.frames)
                if t<=2 or t>=len(k) or start+r.time>=self.ref.times[b+1]:
                    continue
                body = x[:t-2]
                if body in seen:
                    continue
                seen.add(body)
                pool.append((body,why))
            if not pool or now()>deadline:
                continue
            queue = []
            for i in range(0,len(pool),16):
                if now()>deadline:
                    break
                part = pool[i:i+16]
                rs = self.s.run_many([plan(q+self.current[b:h]) for q,_ in part],rows="last",**OPT)
                self.note("join",rs)
                for (q,why),r in zip(part,rs,strict=True):
                    if r.stop not in ("done",self.c.terminal[0]) or r.warnings or r.time_reset:
                        continue
                    event = (self.origin+a+len(q)+2,"room",target)
                    if event not in r.events:
                        continue
                    gain = (self.times[h-1]-start-r.time)//STEP
                    if gain<=0 or not r.last or r.last.x is None:
                        continue
                    err = gap(r.last,self.frames[h-1])
                    key = gain,pose(r.last)
                    if key not in tried and err<25:
                        tried.add(key)
                        queue.append((err-.3*gain,q,why))
            for _,q,why in sorted(queue,key=lambda x:x[0])[:6]:
                if now()>deadline or now()>self.until-.00026*(len(self.current)-a):
                    return
                if self.accept(a,b,q,why):
                    return

    def run(self):
        gates = list(reversed(list(windows(self.c,self.ref))))
        log("mother",n=len(gates),igt=self.c.igt,used=len(self.frames))
        for i,(a,b,target) in enumerate(gates):
            if now()>self.until-1 or self.wins>=64:
                break
            # Both ends of the common envelope are known edit boundaries.
            weight = 1.55 if i in (0,len(gates)-1) else 1
            share = weight/(len(gates)-i+weight-1+(.55 if i<len(gates)-1 else 0))
            deadline = min(self.until,now()+max(2,(self.until-now())*share))
            q = self.q
            self.gate(a,b,target,deadline)
            log("gate",a=a,b=b,room=target,queries=self.q-q,best=self.best)
        log("end",q=self.q,steps=self.steps,best=self.best,counts=self.counts)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--case",type=Path,required=True)
    p.add_argument("--seconds",type=int,required=True)
    p.add_argument("--seed",type=int,required=True)
    args = p.parse_args()
    c = Case.load(args.case)
    if c.room_events:
        log("unsupported",reason="anchored transitions")
        return 78
    path = Path(".local/fieldkit/runs",c.desk).resolve()
    sys.path.insert(0,str(path/"sim"))
    os.environ.update(CELESTE_SIM_MAPS=str(path/"desk/maps"),DOTNET_PROCESSOR_COUNT="1",
                      DOTNET_EnableDiagnostics="0",DOTNET_GCHeapHardLimit="18000000")
    import sim
    with tempfile.TemporaryDirectory() as tmp, sim.Sim(str(path/"desk/start.state")) as s:
        Chain(c,s,tmp,args.seconds).run()
    return 0


if __name__=="__main__":
    raise SystemExit(main())
