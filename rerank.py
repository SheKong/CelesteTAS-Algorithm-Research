"""CPU-only leave-one-chapter-out reranking. No TAS source or simulator required."""
import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass
import math
from pathlib import Path
import random
from statistics import median

from algorithms.W1.rank import FEATURES, PRIOR
from bench import DATA, cases, check


@dataclass(frozen=True)
class Proposal:
    ordinal: int
    values: tuple
    gain: int


def read_candidates(path):
    groups = defaultdict(list)
    seen = set()
    with path.open(encoding="utf8", newline="") as f:
        reader = csv.DictReader(f)
        check(reader.fieldnames == ["case", "ordinal", "outcome", "gain", *FEATURES], "invalid header")
        for row in reader:
            name = row["case"]
            ordinal = int(row["ordinal"])
            check((name, ordinal) not in seen, "duplicate proposal")
            seen.add((name, ordinal))
            delta = int(row["gain"] or 0)
            check((row["outcome"] == "faster") == (delta > 0), "inconsistent label")
            features = tuple(float(row[key]) for key in FEATURES)
            check(all(math.isfinite(x) for x in features), "non-finite value")
            groups[name].append(Proposal(ordinal, features, max(0, delta)))
    return dict(groups)


def score(weights, features):
    return sum(w*v for w, v in zip(weights, features, strict=True))


def fitted(training, seed=0):
    """Pairwise logistic ranking. Each task gets equal total weight per epoch."""
    w = list(PRIOR)
    rng = random.Random(seed)
    examples = []
    for key in sorted(training):
        proposals = training[key]
        positive = [item for item in proposals if item.gain]
        if not positive:
            continue
        pairs = [(a, b) for a in positive for b in proposals if a.gain > b.gain]
        if pairs:
            examples.append(pairs)
    for epoch in range(24):
        rng.shuffle(examples)
        step = .18 / math.sqrt(epoch+1)
        for pairs in examples:
            # Sample a bounded number of preferences, with a small prior penalty.
            selected = rng.sample(pairs, min(12, len(pairs)))
            delta = [0.] * len(w)
            for a, b in selected:
                diff = [x-y for x, y in zip(a.values, b.values)]
                rate = 1 / (1+math.exp(max(-50., min(50., score(w, diff)))))
                for j, x in enumerate(diff):
                    delta[j] += rate*x
            for j in range(len(w)):
                w[j] += step*(delta[j]/len(selected) - .02*(w[j]-PRIOR[j]))
    return tuple(w)


def parent(meta):
    source = meta["source"]
    return source.get("commit", source.get("sha256"))


def folds(index):
    for chapter in sorted({item["chapter"] for item in index.values()}):
        test = {k for k, row in index.items() if row["chapter"] == chapter}
        excluded = {parent(index[k]) for k in test}
        train = {k for k, row in index.items() if k not in test and parent(row) not in excluded}
        yield chapter, train, test


def ranks(options, weights):
    # No labels in sorting or tie-breaking. An integer rank starts at 1.
    order = sorted(options, key=lambda x: (-score(weights, x.values), x.ordinal))
    return next((i for i, x in enumerate(order, 1) if x.gain), None)


def evaluate(index, groups):
    check(set(index) == set(groups), "incomplete candidate coverage")
    rows = []
    for chapter, train, test in folds(index):
        weights = fitted({k: groups[k] for k in train})
        for key in sorted(test):
            options = groups[key]
            rows.append(dict(chapter=chapter, case=key, train=len(train), candidates=len(options),
                             positive=sum(x.gain > 0 for x in options),
                             prior=ranks(options, PRIOR), learned=ranks(options, weights)))
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="write per-task ranks to a NEW local CSV")
    args = cli.parse_args()
    # Q1 was locked before H03 arrived. Never use a later case as a silent replacement.
    catalog = {k:v for k,v in cases().items() if k!="H03"}
    groups = read_candidates(DATA/"candidates.csv")
    results = evaluate(catalog, groups)
    print(len(results), "tasks;", sum(len(x) for x in groups.values()), "proposals;",
          sum(x["positive"] > 0 for x in results), "tasks with a positive candidate")
    print("method top1 top4 top8 top16 median_first_among_solvable")
    for key in ("prior", "learned"):
        hit = [x[key] for x in results if x[key] is not None]
        print(key, *(sum(r <= n for r in hit) for n in (1, 4, 8, 16)), median(hit) if hit else "-")
    for n in (1, 4, 8, 16):
        def won(x, key):
            return x[key] is not None and x[key] <= n
        added = [x["case"] for x in results if won(x, "learned") and not won(x, "prior")]
        lost = [x["case"] for x in results if won(x, "prior") and not won(x, "learned")]
        print(f"top{n}: +{len(added)} -{len(lost)}")
    if args.out:
        with args.out.open("x", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(results[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(results)


if __name__ == "__main__":
    main()
