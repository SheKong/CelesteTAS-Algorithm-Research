"""Steer into the next observed transition. A fixed suffix can start before the event."""
import time
START=time.monotonic()
import argparse
from collections import Counter
from functools import lru_cache
from itertools import groupby,zip_longest
import json
import os
from pathlib import Path
import random
import sys
import tempfile

from taslab.bench import Case
from taslab.fieldkit.desk.tape import buttons,plan,render

TICK=170000
OPTIONS=dict(time=True,stop_on_room=False,stop_on_cutscene=False)


def steer(key,track,new):
    return buttons("".join(i for i in key if i not in track)+new)


def motions(base,forward,rng):
    """Propose steering and action ideas without choosing their final length."""
    n=len(base)
    edges=[i for i,k in enumerate(base) if i==0 or k!=base[i-1]]
    jumps=[i for i in edges if set(base[i])&set("JKG")]
    dashes=[i for i in edges if set(base[i])&set("XCZV")]
    side=forward if forward in ("L","R") else next((c for k in reversed(base) for c in k if c in "LR"),"R")
    reverse="L" if side=="R" else "R"
    def shifts():
        for i in reversed(edges):
            yield base[:i]+base[i+1:]
        for width in (1,2,3,5,8):
            for i in edges[1:]:
                if i>=width:
                    yield base[:i-width]+(base[i],)*width+base[i:]
                if i+width<n:
                    yield base[:i]+(base[i-1],)*width+base[i+width:]
    def tail():
        for delta in (5,9,15,3,12,22,31):
            if delta>=n:continue
            for k in (side,side+"J",side+"D",side+"U","",forward,"U","J"):
                yield base[:-delta]+(buttons(k),)*delta
    def impulses():
        for offset in (-1,-2,1,-3,0,2,-4,3,4,-5,-6):
            for i in dashes:
                j=i+offset
                if j<0 or j>=n:continue
                for direction in (side,side+"D",side+"U","U","D",reverse+"U",reverse):
                    for dash in ("X","Z"):
                        end=min(j+6,n)
                        candidate=list(base)
                        for u in range(min(i,j),min(n,max(i,j)+7)):
                            candidate[u]=steer(candidate[u],"XCZV","")
                        candidate[j:end]=[buttons(direction+dash)]*(end-j)
                        yield tuple(candidate)
    def draw():
        for length in (2,4,6,9,1,12,3,5,7,14):
            for i in dict.fromkeys([*jumps,*dashes,*reversed(edges)]):
                for index in (i,max(0,i-length)):
                    for track,keys in [("LR",(side,"",reverse)),("JKG",("","J","JG","KG"))]:
                        for x in keys:
                            part=tuple(steer(k,track,x) for k in base[index:index+length])
                            yield base[:index]+part+base[index+length:]
    def scatter():
        for _ in range(2200):
            q=list(base)
            for __ in range(rng.randint(1,4)):
                i=rng.randrange(n)
                track,opts=rng.choice([("LR",(side,reverse,"")),("JKG",("","J","K","JG")),("UD",("U","D",""))])
                to=rng.choice(opts)
                end=i+rng.randint(1,9)
                q[i:end]=[steer(k,track,to) for k in q[i:end]]
            yield tuple(q)
    seen={base}
    for group in zip_longest(shifts(),tail(),impulses(),draw(),scatter()):
        for q in group:
            if q and q not in seen:
                seen.add(q)
                yield q


@lru_cache(None)
def command(k):
    return plan([k])[0][1:]


def encode(keys):
    return [str(sum(1 for _ in g))+command(k) for k,g in groupby(keys)]


def main(fixed=False):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",type=Path,required=True)
    cli.add_argument("--seconds",type=float,required=True)
    cli.add_argument("--seed",type=int,default=0)
    args=cli.parse_args()
    limit=START+args.seconds-.6
    c=Case.load(args.case)
    path=Path(".local/fieldkit/runs").resolve()/c.desk
    os.environ.update(CELESTE_SIM_MAPS=str(path/"desk/maps"),DOTNET_PROCESSOR_COUNT="1")
    sys.path.insert(0,str(path/"sim"))
    import sim
    rng=random.Random(args.seed)
    counts=Counter()
    def log(**info):
        print(json.dumps(dict(t=round(time.monotonic()-START,3),**info)),file=sys.stderr,flush=True)
    with sim.Sim(str(path/"desk/start.state")) as s,tempfile.TemporaryDirectory() as tmp:
        r=s.run(encode(c.base),**OPTIONS)
        if r.time!=c.igt*TICK or r.warnings or r.time_reset or (r.stop,r.room,r.detail)!=c.terminal:
            raise ValueError("control mismatch")
        gates=[(f-r.base_frame,j) for f,k,j in r.events if k=="room"]
        if c.begin==0 and c.end==len(c.base):
            windows=[(i-56,i-2,i,dest) for i,dest in reversed(gates) if i>=56]
        else:
            windows=[(c.begin,c.end,i,dest) for i,dest in gates if c.end<=i<=c.end+6][:1]
        if not windows:
            log(reason="no nearby room transition")
            return 78
        best=0
        for index,(a,b,gate,dest) in enumerate(windows):
            if time.monotonic()>=limit:break
            pre=r.times[a-1] if a else 0
            if a:
                s.load(r.save(str(Path(tmp)/"room.cp"),a))
            else:
                s.load(str(path/"desk/start.state"))
            bonus=gate-b
            goal=r.times[gate-1]-pre
            origin=s.info["frame"]
            base=c.base[a:b]
            control=s.run(encode(c.base[a:gate+1]),time=True,stop_on_room=True,stop_on_cutscene=False)
            if control.time!=goal or not any(t-origin==gate-a and event=="room" and room==dest
                                             for t,event,room in control.events):
                log(reason="gate control mismatch",gate=gate,stop=control.stop,events=control.events[-3:])
                if len(windows)==1:return 78
                continue
            before=r.frames[max(0,gate-9)]
            exit0=r.frames[gate-1]
            dx,dy=exit0.x-before.x,exit0.y-before.y
            forward=("R" if dx>=0 else "L") if abs(dx)>abs(dy) else ("U" if dy<0 else "D")
            log(phase="ready",window=[a,b],gate=gate,offset=bonus,forward=forward,fixed=fixed)
            upstream=c.base[c.begin:a]
            suffix=c.base[b:c.end]
            rest=c.base[b:]
            suffix_plan=encode(rest)
            seen=set()
            batch=[]
            def evaluate(group):
                nonlocal best
                def screen(k):
                    if fixed:
                        z=k[:len(base)-1]+rest[:bonus+1]
                    else:
                        z=k+(forward,)*max(0,len(base)+bonus+4-len(k))
                    return encode(z)
                rows=s.run_many([screen(k) for k in group],time=True,rows="last",
                                stop_on_room=True,stop_on_cutscene=False)
                passed=[]
                for k,v in zip(group,rows,strict=True):
                    counts["screen"]+=1
                    hit=next((t-origin for t,event,room in v.events if event=="room" and room==dest),None)
                    if not hit or v.warnings or v.time_reset or v.time>=goal:continue
                    j=len(base)-1 if fixed else hit-bonus
                    if j<1:continue
                    patch=k[:j]+(forward,)*max(0,j-len(k))
                    if patch in seen:continue
                    seen.add(patch)
                    p=v.last
                    penalty=abs(p.x-exit0.x)+abs(p.y-exit0.y)+.012*(abs(p.vx-exit0.vx)+abs(p.vy-exit0.vy))
                    saved=(goal-v.time)//TICK
                    passed.append((patch,saved,penalty))
                counts["early"]+=len(passed)
                passed.sort(key=lambda t:t[2]-.8*t[1])
                if not passed:return
                # Test the fixed suffix for 120 steps, then from the real checkpoint to completion.
                stop=min(len(rest),120+bonus)
                short=encode(rest[:stop])
                tests=s.run_many([encode(k)+short for k,g,p in passed],rows="last",**OPTIONS)
                viable=[k for (k,g,p),v in zip(passed,tests,strict=True)
                        if v.stop in ("done","cutscene") and not v.warnings and not v.time_reset]
                counts["short"]+=len(viable)
                for q in viable[:4]:
                    if time.monotonic()>=limit:return
                    v=s.run(encode(q)+suffix_plan,rows="last",**OPTIONS)
                    counts["suffix"]+=1
                    if ((v.stop,v.room,v.detail)!=c.terminal or v.warnings or v.time_reset
                            or not v.time or v.time%TICK or v.count>len(q)+len(rest)):continue
                    gain=c.igt-(pre+v.time)//TICK
                    if gain>best:
                        best=gain
                        print(json.dumps(dict(patch=render(upstream+q+suffix),queries=sum(counts[k] for k in
                                              ("screen","early","suffix")))),flush=True)
            for keys in motions(base,forward,rng):
                if time.monotonic()>=limit:break
                batch.append(keys)
                if len(batch)>=40:
                    evaluate(batch)
                    batch=[]
                if len(windows)>1 and counts["screen"]>=200*(1+index):break
            if batch and time.monotonic()<limit:evaluate(batch)
        log(phase="finished",counts=counts,gain=best)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
