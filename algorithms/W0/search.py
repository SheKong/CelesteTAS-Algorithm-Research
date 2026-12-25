"""Fixed trained ranking followed by identical S3 fallback in both arms."""
from wave import Wave, gap, fingerprint, TICK
from rank import ordered
from pathlib import Path
import json


def solve(s):
    from wave import solve as sprint
    w=Wave(s)
    weights=json.loads(Path(__file__).with_name("weights.json").read_bytes())
    t=s.elapsed()
    w.scan(ordered(w.k,weights),"ranking",t+.55*(s.limit-t),look=40,fast=True)
    if s.elapsed()<s.limit:
        sprint(s)
