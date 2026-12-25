"""Time a trusted local optimizer on Linux. Not an untrusted submission sandbox."""
import argparse
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import tempfile
import time

MAX_PROPOSALS = 64
MAX_LINE = 2_000_000
MAX_OUTPUT = 16_000_000


def capture(command, seconds, env, grace=1, *, ready_timeout=None):
    """Time one process. Optional READY record starts a separate search budget."""
    import resource

    usage0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    deadline = seconds+grace if ready_timeout is None else ready_timeout
    marker = 0
    log = []
    errors = bytearray()
    output = bytearray()
    total = 0
    timed_out = overflow = False
    with selectors.DefaultSelector() as sel:
        start = time.monotonic_ns()
        proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=env, start_new_session=True)
        try:
            sel.register(proc.stdout, selectors.EVENT_READ)
            sel.register(proc.stderr, selectors.EVENT_READ)
            while sel.get_map() or proc.poll() is None:
                remaining = deadline-(time.monotonic_ns()-start)/1e9
                if remaining <= 0:
                    timed_out = True
                    break
                for key, _ in sel.select(min(remaining, .05)):
                    chunk = os.read(key.fd, 65536)
                    at = time.monotonic_ns()-start
                    if not chunk:
                        sel.unregister(key.fileobj)
                    elif key.fileobj is proc.stderr:
                        errors.extend(chunk)
                        del errors[:-65536]
                    else:
                        total += len(chunk)
                        output.extend(chunk)
                        while b"\n" in output:
                            line, _, rest = output.partition(b"\n")
                            output = rest
                            if ready_timeout is not None and not log:
                                if line != b"READY":
                                    raise ValueError("missing READY marker")
                                if at>ready_timeout*1e9:
                                    timed_out=True
                                    break
                                marker=1
                                deadline=at/1e9+seconds+grace
                            if len(log)-marker >= MAX_PROPOSALS or len(line) > MAX_LINE:
                                overflow = True
                                break
                            log.append(dict(ns=at, line=line.decode("utf8", "replace")))
                if timed_out:
                    break
                if overflow or len(output) > MAX_LINE or total-6*marker > MAX_OUTPUT:
                    overflow = True
                    break
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            proc.stdout.close()
            proc.stderr.close()
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(code=proc.returncode, timeout=timed_out, overflow=overflow,
                partial_bytes=len(output), log=log, stderr=errors.decode("utf8", "replace"),
                elapsed_ns=time.monotonic_ns()-start,
                cpu=usage.ru_utime-usage0.ru_utime+usage.ru_stime-usage0.ru_stime,
                max_rss_kib=usage.ru_maxrss if not usage0.ru_maxrss else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("entry",type=Path)
    p.add_argument("case",type=Path)
    p.add_argument("seconds",type=int)
    p.add_argument("seed",type=int)
    p.add_argument("cpu",type=int)
    args = p.parse_args()
    if args.seconds < 1 or args.cpu not in os.sched_getaffinity(0):
        p.error("invalid budget or cpu")
    # Only two files are supplied. Trusted programs read the matching engine,
    # never the desk's own base or notebook, which might contain an answer.
    with tempfile.TemporaryDirectory() as tmp:
        card = Path(tmp)/"case"
        card.mkdir()
        for name in ("base.tas","case.json"):
            (card/name).write_bytes((args.case/name).read_bytes())
        env = dict(os.environ, DOTNET_PROCESSOR_COUNT="1", DOTNET_EnableDiagnostics="0",
                   OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                   PYTHONHASHSEED="0", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
                   TMPDIR=tmp, PYTHONPATH=str(Path.cwd()))
        command = ["taskset","-c",str(args.cpu),sys.executable,"-B",str(args.entry.resolve()),
                   "--case",str(card),"--seconds",str(args.seconds),"--seed",str(args.seed)]
        result = capture(command,args.seconds,env)
        print(json.dumps(result,allow_nan=False))


if __name__ == "__main__":
    main()
