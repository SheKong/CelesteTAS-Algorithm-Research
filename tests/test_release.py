"""No game, history archive, credentials, network or paid service is needed."""
from pathlib import Path
import unittest

import bench
from taslab.bench import Case, digest
from taslab.bench.pulses import place
from taslab.fieldkit.desk.tape import parse, render
from taslab.search.response import Edit, Probe, rank_pairs


class PublicData(unittest.TestCase):
    def test_rebuild(self):
        data = b"console load 1\n 3\n#lvl_fixture\nRepeat 2\n 2,R\n 1,J\nEndRepeat\n 1\n"
        expected = ("R", "R", "K", "R", "R", "J")
        row = dict(id="toy", skip=0, trim=1, edits=[[2, 3, [[1, "K"]]]],
                   base=digest(expected), length=6)
        self.assertEqual(bench.rebuild(row, data), expected)
        with self.assertRaises(ValueError):
            bench.rebuild(dict(row, base="wrong"), data)
        with self.assertRaises(ValueError):
            bench.decode_source(b"#lvl_bad\nRead,other\n")

    def test_data(self):
        catalog = bench.cases()
        view = bench.read_table("tasks.csv")
        self.assertEqual(len(view), len(catalog))
        self.assertEqual({r["id"] for r in view}, set(catalog))
        for row in view:
            for field, value in row.items():
                self.assertEqual(value, str(catalog[row["id"]][field]))
        by_program = {}
        results = bench.read_table("results.csv")
        for name in {row["program"] for row in results}:
            self.assertTrue((bench.ROOT/"algorithms"/name/"main.py").is_file(), name)
        for row in sorted(results, key=lambda r: int(r["seconds"])):
            key = row["panel"], row["program"], row["case"]
            self.assertGreaterEqual(int(row["gain"]), by_program.get(key, 0))
            by_program[key] = int(row["gain"])
        self.assertTrue(bench.ranking(catalog, results))

    def test_comparable(self):
        catalog = {"a": dict(target=2, frames=21), "b": dict(target=1, frames=20)}
        first = dict(panel="toy", program="A", case="a", seconds=10, gain=3, status="ok")
        second = dict(first, program="B", case="b")
        self.assertEqual(bench.ranking(catalog, [first])[0][6], 1.)
        for bad in ([first, first], [first, second]):
            with self.assertRaises(ValueError):
                bench.ranking(catalog, bad)

    def test_fixed_exterior(self):
        base = ("R", "R", "J", "")
        self.assertEqual(tuple(parse(render(base))), base)
        c = Case(base, 1, 3, 4, "toy", ("end", "x", "y"), "demo", "test")
        self.assertEqual(c.submit("1,K"), ("R", "K", ""))
        with self.assertRaises(ValueError):
            c.submit("1,L\n2,J", whole=True)

    def test_response(self):
        a, b = Edit(0, 1, ()), Edit(2, 3, ("K",))
        probes = [Probe(a, 1, (1, 0, 0, 0, 0, 0, 0)), Probe(b, 0, (-1, 0, 0, 0, 0, 0, 0))]
        self.assertEqual(rank_pairs(("R", "R", "J"), probes), [("R", "K")])
        self.assertEqual(len(place(("R", "J", ""), [1])), 14)


if __name__ == "__main__":
    unittest.main()
