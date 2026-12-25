"""Optional Q1 challengers: nonlinear preferences and redundancy-aware ordering."""
import argparse
import csv
from pathlib import Path
from statistics import median
import time

from bench import DATA, check, cases
from rerank import read_candidates, folds, fitted, ranks, PRIOR


def rank_coverage(matrix, scores, ordinals, np):
    """Select a budgeted prefix without feedback from the replay labels."""
    # Include the edit category, which gives a natural penalty for spending
    # most of a tight budget on a single category at nearly the same position.
    distances = np.abs(matrix[:,None,:]-matrix[None,:,:])
    distances[:,:,19] *= 6
    similarity = np.exp(-distances.sum(axis=2)/2.)
    covered = np.zeros(len(scores))
    available = np.ones(len(scores), dtype=bool)
    result = []
    for _ in range(len(scores)):
        utility = (scores+.001) * (1.-.85*covered)
        utility[~available] = -np.inf
        i = min(np.flatnonzero(utility == utility.max()), key=lambda j: ordinals[j])
        result.append(i)
        covered = np.maximum(covered, similarity[i])
        available[i] = False
    return result


def predict(train, test, groups):
    import numpy as np
    from sklearn.ensemble import ExtraTreesClassifier

    features, labels, weights = [], [], []
    for key in sorted(train):
        opts = groups[key]
        positives = sum(x.gain > 0 for x in opts)
        for item in opts:
            features.append(item.values)
            labels.append(int(item.gain > 0))
            weights.append(1 / (positives if item.gain else len(opts)-positives))
    learner = ExtraTreesClassifier(n_estimators=96, min_samples_leaf=3, random_state=122503, n_jobs=1)
    learner.fit(features, labels, sample_weight=weights)
    # The ordering functions receive only candidate features, not test labels.
    for name in sorted(test):
        arr = np.asarray([x.values for x in groups[name]])
        ordinals = [x.ordinal for x in groups[name]]
        scores = learner.predict_proba(arr)[:,1]
        direct = sorted(range(len(scores)), key=lambda j: (-scores[j], ordinals[j]))
        diverse = rank_coverage(arr, scores, ordinals, np)
        yield name, direct, diverse


def trial():
    import sklearn
    import numpy

    t = time.monotonic()
    print(f"scikit-learn {sklearn.__version__}; numpy {numpy.__version__}")
    groups = read_candidates(DATA/"candidates.csv")
    index = {k: v for k, v in cases().items() if k != "H03"}
    check(set(groups) == set(index), "wrong Q1 release")
    rows = []
    for chapter, train, test in folds(index):
        weights = fitted({k:groups[k] for k in train})
        for name, direct, diverse in predict(train, test, groups):
            options = groups[name]
            def first(order):
                check(sorted(order)==list(range(len(options))), "non-permutation")
                return next((i for i,j in enumerate(order,1) if options[j].gain), None)
            rows.append(dict(case=name, chapter=chapter, prior=ranks(options, PRIOR),
                             linear=ranks(options, weights), forest=first(direct), diverse=first(diverse)))
    print("method top1 top4 top8 top16 median_first_solvable added8_vs_linear lost8_vs_linear")
    for label in ("prior","linear","forest","diverse"):
        hits = [r[label] for r in rows if r[label] is not None]
        extra = [r["case"] for r in rows if r[label] and r[label] <= 8 < r["linear"]]
        lost = [r["case"] for r in rows if r[label] and r["linear"] <= 8 < r[label]]
        print(label, *(sum(rank <= n for rank in hits) for n in (1,4,8,16)), median(hits), len(extra), len(lost))
    print("seconds", round(time.monotonic()-t, 2))
    return rows


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    args=p.parse_args()
    rows=trial()
    if args.out:
        with args.out.open("x", encoding="utf8", newline="") as f:
            output=csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            output.writeheader()
            output.writerows(rows)
