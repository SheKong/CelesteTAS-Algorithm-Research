"""Self-contained teaching example; the integers here are not recorded inputs."""
import unittest

from phase_bucket import Observation, first_conflict, select


def sample(name, cart_x, switch_time, actor_x=8):
    return Observation(name, 20, (actor_x, 0), (1, 0), "moving", 0,
                       switch_time, (cart_x, 0))


def proposals():
    return [
        sample("first", 12, 5),
        sample("duplicate", 12, 5),
        sample("later", 10, 7),
        sample("other", 16, 9, actor_x=7),
    ]


def contact_after_one_step(row):
    # A toy cart and the actor move toward each other by one unit each.
    return row.position[0] + row.velocity[0] == row.target_position[0] - 1


def evaluate(rows, phase, budget=2):
    checked = []
    for decision in select(rows, include_phase=phase):
        if decision.kept and len(checked) < budget:
            item = rows[decision.ordinal]
            checked.append((item.proposal, contact_after_one_step(item)))
    return checked


class PhaseTests(unittest.TestCase):
    def test_conflict_has_an_explicit_representative(self):
        small, large = first_conflict(proposals())
        self.assertEqual((small.ordinal, small.proposal, small.representative),
                         (2, "later", "first"))
        self.assertFalse(small.kept)
        self.assertTrue(large.kept)

    def test_same_order_and_suffix_budget(self):
        rows = proposals()
        self.assertEqual(evaluate(rows, False), [("first", False), ("other", False)])
        self.assertEqual(evaluate(rows, True), [("first", False), ("later", True)])

    def test_order_matters(self):
        a, duplicate, b, c = proposals()
        reverse = [b, a, duplicate, c]
        self.assertEqual(evaluate(reverse, False)[0], ("later", True))

    def test_phase_is_not_a_dominance_proof(self):
        # Different phase can use up a small budget even when neither cart works.
        rows = [sample("a", 14, 1), sample("b", 13, 2), sample("c", 9, 3, actor_x=7)]
        self.assertIn(("c", True), evaluate(rows, False))
        self.assertFalse(any(ok for _, ok in evaluate(rows, True)))

    def test_both_extra_coordinates_have_effect(self):
        for other in (sample("tick", 12, 7), sample("space", 10, 5)):
            self.assertIsNotNone(first_conflict([proposals()[0], other]))
        self.assertIsNone(first_conflict(proposals()[:2]))
        self.assertIsNone(first_conflict([]))


if __name__ == "__main__":
    unittest.main()
