"""Run a trusted single-card entry on Linux and independently replay its timed output."""
import argparse
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from bench import ROOT, cases, check, make_case, read_blob, rebuild
from taslab.bench import digest
from taslab.bench.worker import capture
from taslab.fieldkit.desk.tape import plan, verdict


def replay(sim, card, keys):
    result = sim.run(plan(keys), time=True, stop_on_room=False, stop_on_cutscene=False)
    row = verdict(dict(end=list(card.terminal), igt=card.igt, offset=0), result)
    ok = (row["valid"] and row["igt"] > 0 and row["used"] <= len(keys)
          and (not card.consume_all or row["used"] == len(keys)))
    return dict(valid=ok, used=row["used"], supplied=len(keys), end=row["end"],
                saved=row["saved"] if ok else None, input_sha256=digest(keys),
                warnings=row["warnings"], deaths=row["deaths"])


def check_desk(desk, card):
    """A local port may differ from the measured build. Never label it as that build."""
    for file in ("desk/start.state", "desk/tape.py", "desk/maps", "sim/sim.py", "sim/celeste-sim"):
        check((desk/file).exists(), f"missing local engine dependency: {desk/file}")
    info = desk/"desk/task.json"
    if info.is_file():
        meta = json.loads(info.read_bytes())
        check(meta["chapter"] == card.chapter and tuple(meta["end"]) == card.terminal
              and meta["offset"] == 0, "wrong chapter, terminal or offset")


def evaluate(args):
    check(sys.platform == "linux", "Linux/WSL required for the measured entrants")
    check(args.cpu in os.sched_getaffinity(0) and args.seconds > 0, "invalid CPU or time budget")
    entry = ROOT/"algorithms"/args.program/"main.py"
    check(entry.is_file() and entry.parent.parent == ROOT/"algorithms", "unknown entry")
    row = cases()[args.case]
    keys = rebuild(row, read_blob(row, args.git, args.archive))
    card = make_case(row, keys, args.desk or row["desk"])
    work = args.workspace.resolve()
    desk = work/".local"/"fieldkit"/"runs"/card.desk
    check_desk(desk, card)
    # Only the single input and its rules are copied into the entrant directory.
    # This is a local benchmark, NOT a sandbox for untrusted programs.
    dest = ROOT/".local"/"runs"/f"{time.time_ns()}-{args.program}-{args.case}"
    dest.mkdir(parents=True)
    os.chdir(work)
    with tempfile.TemporaryDirectory() as temp:
        problem = Path(temp)/"case"
        card.write(problem)
        env = dict(os.environ, DOTNET_PROCESSOR_COUNT="1", DOTNET_EnableDiagnostics="0",
                   OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
                   PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
                   PYTHONPATH=str(ROOT), TMPDIR=temp)
        cmd = ["taskset", "-c", str(args.cpu), sys.executable, "-B", str(entry),
               "--case", str(problem), "--seconds", str(args.seconds), "--seed", str(args.seed)]
        raw = capture(cmd, args.seconds, env)
    (dest/"raw.json").write_text(json.dumps(raw, indent=2), "utf8")
    sys.path.insert(0, str(desk/"sim"))
    os.environ.update(CELESTE_SIM_MAPS=str(desk/"desk/maps"), DOTNET_PROCESSOR_COUNT="1",
                      DOTNET_EnableDiagnostics="0")
    engine = importlib.import_module("sim")
    accepted = []
    with engine.Sim(str(desk/"desk/start.state")) as simulator:
        base = replay(simulator, card, card.base)
        check(base["valid"] and base["saved"] == 0, f"invalid mother: {base}")
        for i, event in enumerate(raw["log"]):
            if event["ns"] > args.seconds * 10**9:
                accepted.append(dict(status="late"))
                continue
            try:
                patch = json.loads(event["line"])["patch"]
                check(isinstance(patch, str), "invalid patch")
                tape = card.submit(patch)
            except (TypeError, KeyError, ValueError):
                accepted.append(dict(status="malformed"))
                continue
            grade = replay(simulator, card, tape)
            if grade["valid"] and grade["saved"] > 0:
                (dest/f"proposal-{i}.tas").write_text(patch, "ascii")
            accepted.append(dict(status="replayed", ns=event["ns"], **grade))
    best = max([0] + [item["saved"] for item in accepted if item.get("valid")])
    flags = [k for k in ("timeout","overflow","partial_bytes") if raw[k]]
    if raw["code"]:
        flags.append(f"exit:{raw['code']}")
    report = dict(mode="local unsealed simulation", program=args.program, case=args.case, cpu=args.cpu,
                  seconds=args.seconds, seed=args.seed, base=base, best=best, flags=flags,
                  events=accepted)
    (dest/"report.json").write_text(json.dumps(report, indent=2), "utf8")
    print(json.dumps(dict(best=best, flags=flags, output=str(dest))))
    return int(bool(flags))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case")
    cli.add_argument("program")
    cli.add_argument("--git", type=Path)
    cli.add_argument("--archive", type=Path)
    cli.add_argument("--workspace", type=Path, default=ROOT)
    cli.add_argument("--desk")
    cli.add_argument("--cpu", type=int, default=0)
    cli.add_argument("--seconds", type=int, default=30)
    cli.add_argument("--seed", type=int, default=0)
    try:
        sys.exit(evaluate(cli.parse_args()))
    except (KeyError, ValueError, OSError) as exc:
        sys.exit(str(exc))
