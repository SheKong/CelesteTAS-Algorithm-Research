import unittest

from rerank import FEATURES, Proposal, fitted, folds, ranks, read_candidates, edition
from bench import DATA, cases, read_table
from proposals import select


class Ranking(unittest.TestCase):
    def test_measured_table(self):
        groups = read_candidates(DATA/"candidates.csv")
        self.assertEqual(set(groups), set(edition()))
        self.assertTrue({"H03","Z001","Z012"} <= set(cases())-set(groups))
        self.assertEqual(len(groups), 155)
        self.assertTrue(all(len(rows)==96 for rows in groups.values()))
        self.assertEqual(sum(item.gain>0 for rows in groups.values() for item in rows), 484)
        self.assertEqual(sum(any(item.gain for item in rows) for rows in groups.values()), 75)
        hits = read_table("first_hits.csv")
        self.assertEqual(set(groups), {r["case"] for r in hits})
        for field, expected in (("prior",38), ("linear",52), ("forest",49), ("diverse",46)):
            self.assertEqual(sum(0 < int(r[field] or 0) <= 8 for r in hits), expected)

    def test_public_menu(self):
        k = ("R", "RJ", "RJ", "R", "R", "RDX", "RDX", "K") * 4
        rows = list(select(k))
        self.assertEqual(rows, list(select(k)))
        self.assertEqual(len(rows), 96)
        self.assertEqual(len(set(z for i,z,v in rows)), len(rows))
        self.assertTrue(all(len(v) == len(FEATURES) for i,z,v in rows))

    def test_shared_parent_excluded(self):
        rows = {
            "A": dict(chapter="2A", source={"commit": "shared"}),
            "B": dict(chapter="3A", source={"commit": "shared"}),
            "C": dict(chapter="1B", source={"sha256": "different"}),
        }
        _, training, test = next(t for t in folds(rows) if t[0]=="2A")
        self.assertEqual(test, {"A"})
        self.assertEqual(training, {"C"})

    def test_equal_scores_use_ordinal_not_reward(self):
        vector = (0.,)*len(FEATURES)
        options = [Proposal(21, vector, 1), Proposal(12, vector, 0)]
        self.assertEqual(ranks(options, vector), 2)
        self.assertIsNone(ranks(options[1:], vector))

    def test_deterministic_fit(self):
        vector = (0.,)*len(FEATURES)
        source = {"A": [Proposal(3, (1.,)+vector[1:], 2), Proposal(1, vector, 0)]}
        self.assertEqual(fitted(source), fitted(source))
        self.assertEqual(ranks(source["A"], fitted(source)), 1)
