"""Direct weight-space search for early coverage on a fixed, labelled training menu."""
import argparse
import csv
import os
from pathlib import Path
import time

for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

from bench import DATA, check
from rerank import fitted, folds, ranks, read_candidates, edition


def search(groups, baseline, seed):
    import numpy as np

    rows = [sorted(values, key=lambda x:x.ordinal) for _, values in sorted(groups.items())
            if any(r.gain for r in values)]
    if not rows:
        return baseline
    x = np.asarray([[item.values for item in row] for row in rows])
    y = np.asarray([[item.gain > 0 for item in row] for row in rows])
    w0 = np.asarray(baseline)
    columns = np.arange(x.shape[1])[None,:,None]
    rng = np.random.default_rng(seed)

    def objective(population):
        # Stable rank of the first positive: count preceding scores and
        # exact ties whose original ordinal is smaller. Only training rows.
        scores = x @ population.T
        winners = np.where(y[:,:,None], scores, -np.inf)
        position = winners.argmax(axis=1)[:,None,:]
        best = winners.max(axis=1)[:,None,:]
        rank = 1 + ((scores > best) | ((scores == best) & (columns < position))).sum(axis=1)
        quality = sum(cost * (rank <= k) for k,cost in ((1,.15),(4,.2),(8,.45),(16,.2)))
        penalty = .001 * ((population-w0)**2).mean(axis=1)
        return (quality+.0001/np.minimum(rank,17)).mean(axis=0)-penalty

    w = w0.copy()
    for radius in (.35,.22,.15,.10,.06,.04,.02,.01):
        population = np.vstack([w, w+rng.normal(size=(24,len(w)))*radius])
        w = population[objective(population).argmax()].copy()
    return tuple(w.tolist())


def evaluate(index, groups):
    check(set(index) == set(groups), "incomplete Q1 edition")
    result = []
    for chapter, train, test in folds(index):
        training = {name:groups[name] for name in sorted(train)}
        baseline = fitted(training)
        pool = [search(training,baseline,seed) for seed in (71,72,73)]
        averaged = tuple(sum(v)/len(v) for v in zip(*pool,strict=True))
        for name in sorted(test):
            result.append(dict(chapter=chapter,case=name,linear=ranks(groups[name],baseline),
                               direct=ranks(groups[name],pool[0]),mean3=ranks(groups[name],averaged)))
    return result


def main():
    import numpy as np
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    start = time.monotonic()
    catalog = edition()
    rows = evaluate(catalog,read_candidates(DATA/"candidates.csv"))
    print("numpy",np.__version__)
    print("method top1 top4 top8 top16 median added8_vs_linear lost8_vs_linear")
    for key in ("linear","direct","mean3"):
        scores = [x[key] for x in rows if x[key]]
        added = [r["case"] for r in rows if r[key] and r[key]<=8<r["linear"]]
        lost = [r["case"] for r in rows if r[key] and r["linear"]<=8<r[key]]
        print(key, *(sum(n<=k for n in scores) for k in (1,4,8,16)), np.median(scores),len(added),len(lost))
    if args.out:
        with args.out.open("x", encoding="utf8", newline="") as f:
            w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    print("elapsed", round(time.monotonic()-start,2))


if __name__=="__main__":
    main()
