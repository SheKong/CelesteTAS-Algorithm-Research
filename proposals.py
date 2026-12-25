"""Reconstruct the Q1 proposal menu from an authorized single-task mother."""
import argparse
import random
import json

from algorithms.W1.rank import FEATURES, PRIOR, menu
from bench import cases, read_blob, rebuild
from pathlib import Path
from taslab.bench import digest


def select(keys):
    options = list(menu(keys))
    order = sorted(range(len(options)), key=lambda i: -sum(x*w for x,w in zip(options[i][1],PRIOR)))
    chosen = order[:24]
    for kind in (0, 1, 2, 3, 5, 6):
        chosen.extend([i for i in order if options[i][0][0] == kind and i not in chosen][:(16 if not kind else 8)])
    rest = [i for i in order if i not in chosen]
    random.Random(122503).shuffle(rest)
    chosen.extend(rest[:96-len(chosen)])
    for index in sorted(chosen):
        (_, a, b, y), values = options[index]
        yield index, keys[:a]+y+keys[b:], tuple(map(float, values))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case")
    p.add_argument("--git", type=Path)
    p.add_argument("--archive", type=Path)
    args = p.parse_args()
    row = cases()[args.case]
    base = rebuild(row, read_blob(row, args.git, args.archive))
    for number, patch, features in select(base[row["begin"]:row["end"]]):
        print(json.dumps(dict(ordinal=number, patch_digest=digest(patch), features=dict(zip(FEATURES, features)))))
