"""Pair edits using their measured effects at a common replay checkpoint.

All coordinates are zero-based offsets in one unmodified input window.
The order below is a proposal heuristic, never a substitute for replay.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, order=True)
class Edit:
    start: int
    stop: int
    keys: tuple[str, ...]

    def __post_init__(self):
        if type(self.start) is not int or type(self.stop) is not int or not 0 <= self.start < self.stop:
            raise ValueError("expected a nonempty interval")
        if not isinstance(self.keys, tuple) or not all(isinstance(k, str) for k in self.keys):
            raise ValueError("expected expanded inputs")


@dataclass(frozen=True)
class Probe:
    edit: Edit
    gain: int
    delta: tuple[float, ...]

    def __post_init__(self):
        if type(self.gain) is not int or len(self.delta) != 7 or not all(map(isfinite, self.delta)):
            raise ValueError("expected a signed tick gain and seven finite residuals")


def residual(frame, reference):
    """Motion error in pixels and pixels per update, plus discrete state costs."""
    return (frame.x - reference.x, frame.y - reference.y,
            (frame.vx - reference.vx) / 60, (frame.vy - reference.vy) / 60,
            7 * (frame.state != reference.state), 6 * (frame.dashes - reference.dashes),
            2 * (int(frame.on_ground) - int(reference.on_ground)))


def distance(delta):
    x, y, vx, vy, state, dashes, ground = delta
    projected = abs(x + 3 * vx) + abs(y + 3 * vy)
    return (abs(x) + abs(y) + .5 * projected + 1.6 * (abs(vx) + abs(vy))
            + abs(state) + abs(dashes) + abs(ground))


def combine(keys, first, second):
    """Apply both edits in the original coordinates, including variable lengths."""
    a, b = sorted((first, second))
    if a.stop > b.start or b.stop > len(keys):
        raise ValueError("overlapping or out-of-window edits")
    return keys[:a.start] + a.keys + keys[a.stop:b.start] + b.keys + keys[b.stop:]


def rank_pairs(keys, measurements):
    """Return distinct tapes ordered by predicted cancellation of signed errors.

    One probe must already lead in chapter time; its partner must be neutral.
    Measurements must use the same reference event, including any time shift
    introduced by the input splice. Only supply legal, observed probes.
    """
    keys = tuple(keys)
    fast, neutral = [], []
    for p in measurements:
        if p.edit.stop > len(keys):
            raise ValueError("out-of-window probe")
        cost = distance(p.delta)
        if .002 < cost < 65 and p.gain >= 0:
            (fast if p.gain else neutral).append((p, cost))

    best = {}
    for p, error in fast:
        for q, correction in neutral:
            a, b = p.edit, q.edit
            if a.start < b.stop and b.start < a.stop:
                continue
            tape = combine(keys, a, b)
            if tape == keys or not tape:
                continue
            # First-order superposition can fail at collisions. Break near ties
            # in favor of smaller perturbations and actual observed lead.
            prediction = tuple(x + y for x, y in zip(p.delta, q.delta, strict=True))
            value = distance(prediction) + .025 * (error + correction) - .12 * min(p.gain, 4)
            proposal = value, a, b
            if tape not in best or proposal < best[tape]:
                best[tape] = proposal
    return sorted(best, key=best.__getitem__)
