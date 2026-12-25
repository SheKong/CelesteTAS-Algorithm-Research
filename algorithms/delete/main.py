"""Cup control: one deletion per distinct run, from the end backwards."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from taslab.bench import Case
from taslab.fieldkit.desk.tape import plan, render


def deletions(keys):
    return (i for i in reversed(range(len(keys))) if i == 0 or keys[i] != keys[i-1])


def main():
    started = time.monotonic()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",type=Path,required=True)
    cli.add_argument("--seconds",type=int,required=True)
    cli.add_argument("--seed",type=int,required=True)
    args = cli.parse_args()
    case = Case.load(args.case)
    run = Path(".local/fieldkit/runs")/case.desk
    sys.path.insert(0,str(run/"sim"))
    os.environ["CELESTE_SIM_MAPS"] = str((run/"desk/maps").resolve())
    import sim

    window = case.base[case.begin:case.end]
    suffix = plan(case.base[case.end:])
    opt = dict(time=True,stop_on_room=False,stop_on_cutscene=False)
    best = queries = prefix_ticks = 0
    with sim.Sim(str(run/"desk/start.state")) as engine, tempfile.TemporaryDirectory() as tmp:
        if case.begin:
            original = engine.run(plan(case.base),**opt)
            if (original.time != case.igt*170000 or len(original.frames)<=case.begin
                    or original.warnings or original.time_reset):
                raise ValueError("mother not reproducible")
            prefix_ticks = original.times[case.begin-1]
            engine.load(original.save(str(Path(tmp)/"start.cp"),case.begin))
        indices = list(deletions(window))
        for j in range(0,len(indices),8):
            if time.monotonic()-started > args.seconds-.3:
                break
            patches = [window[:i]+window[i+1:] for i in indices[j:j+8]]
            results = engine.run_many([plan(p)+suffix for p in patches],rows="last",**opt)
            queries += len(results)
            for patch,r in zip(patches,results,strict=True):
                used = case.begin+(r.count if r.count is not None else len(r.frames))
                if ((r.stop,r.room,r.detail)!=case.terminal or r.warnings or r.time_reset
                        or used > len(case.base)-1 or (case.consume_all and used!=len(case.base)-1)
                        or not r.time or r.time%170000):
                    continue
                gain = case.igt-(prefix_ticks+r.time)//170000
                if gain>best:
                    best=gain
                    print(json.dumps(dict(patch=render(patch) if patch else "",queries=queries)),flush=True)
    print(json.dumps(dict(queries=queries,domain=len(indices),best=best)),file=sys.stderr)


if __name__=="__main__":
    main()
