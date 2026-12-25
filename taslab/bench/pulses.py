"""Price pause schedules on a fixed motion trace, never score them as a replay.

Coordinates are zero-based *inputs with the menus removed*. A pulse at i
precedes input i. Only normal time-scale gameplay between transitions is
modelled. A jump buffer, camera change or different collision can invalidate
the assumed motion. Always submit actual keys to the full simulator.
"""
from collections import Counter
from dataclasses import dataclass
from math import floor, isfinite
from struct import Struct


_F = Struct("f")


def _f32(value):
    return _F.unpack(_F.pack(value))[0]


DT = _f32(.0166667)
INTERVAL = _f32(.05)


@dataclass(frozen=True)
class Gate:
    """On [first, last) a check would enable a spinner before contact.

    For a stationary spinner with uninterrupted visibility and proximity:
    first is the first in-range update with visibility already true.
    last is the final overlapping player update. Spinner.Update happens
    after the player, so a check *on* last is harmless for this overlap.
    """
    name: str
    offset: float
    first: int
    last: int


@dataclass(frozen=True)
class Schedules:
    pulses: int
    count: int
    example: tuple[int, ...]


def place(motion, slots, *, previous=""):
    """Expand ordinary two-update TAS stun pulses, preserving jump holds."""
    motion = tuple(motion)
    slots = tuple(slots)
    if (tuple(sorted(set(slots))) != slots
            or any(type(i) is not int or not 0 <= i < len(motion) for i in slots)
            or any(b-a < 2 for a, b in zip(slots, slots[1:]))):
        raise ValueError("invalid pulse positions")
    if any("S" in k for k in motion):
        raise ValueError("expected inputs with all menus removed")
    result = []
    selected = set(slots)
    for i, key in enumerate(motion):
        if i in selected:
            prior = motion[i-1] if i else previous
            hold = ("J" if "J" in prior else "") + ("K" if "K" in prior else "")
            result.append("SN")
            result.extend([hold if "J" in hold else hold+"O"]*10)
        result.append(key)
    return tuple(result)


class Projection:
    """Which checks would hit under a fixed sequence of active updates?"""

    def __init__(self, start, length, gates, *, frozen=(), limit):
        if (type(length) is not int or length < 1 or type(limit) is not int
                or limit < 0 or not isfinite(start) or start < 0):
            raise ValueError("invalid clock, length or budget")
        frozen = frozenset(frozen)
        gates = tuple(gates)
        if any(type(i) is not int or not 0 <= i < length for i in frozen):
            raise ValueError("invalid freeze input")
        if any(type(g.first) is not int or type(g.last) is not int
               or not 0 <= g.first <= g.last < length
               or not isfinite(g.offset) for g in gates):
            raise ValueError("invalid spinner interval")
        self.length = length
        self.limit = limit
        self.frozen = frozen
        self._updates = {}
        # SN and nine unpause ticks advance TimeActive. Menu close does not.
        # The score clock charges all eleven inputs. Repeated float additions
        # matter at the boundary between seconds with different precisions.
        ticks = [_f32(start)]
        for _ in range(length-len(frozen)+10*limit):
            ticks.append(_f32(ticks[-1]+DT))
        self.checks = {}
        active = 0
        for i in range(length):
            if i in frozen:
                continue
            active += 1
            self._updates[i] = active
            relevant = [(g.name, _f32(g.offset)) for g in gates if g.first <= i < g.last]
            if not relevant:
                continue
            for n in range(limit+1):
                t = ticks[active+10*n]
                collisions = tuple(name for name, offset in relevant
                                   if floor((t-offset-DT)/INTERVAL) < floor((t-offset)/INTERVAL))
                if collisions:
                    self.checks[i, n] = collisions

    def conflict(self, slots):
        """Return the first failed constraint, not a predicted frame of death."""
        slots = tuple(slots)
        if (tuple(sorted(set(slots))) != slots or len(slots) > self.limit
                or any(type(i) is not int or not 0 <= i < self.length or i in self.frozen for i in slots)):
            raise ValueError("invalid slot or budget")
        if any(self._updates[b]-self._updates[a] < 2 for a,b in zip(slots, slots[1:])):
            raise ValueError("two active updates required between pulses")
        used = 0
        for i in range(self.length):
            if i in self.frozen:
                continue
            if used < len(slots) and slots[used] == i:
                used += 1
            if (i, used) in self.checks:
                return i, self.checks[i, used]
        return None

    def solve(self, *, allowed=None):
        """Count feasible schedules by cost, retaining a representative for each."""
        if allowed is None:
            allowed = set(range(self.length))-self.frozen
        else:
            allowed = set(allowed)
            if any(type(i) is not int or not 0 <= i < self.length or i in self.frozen for i in allowed):
                raise ValueError("invalid allowed position")
        # Under this projection future checks depend only on input, pulse
        # count and cooldown. Never use this equivalence for real sim states.
        paths = {(0, False): ()}
        counts = Counter({(0, False): 1})
        for i in range(self.length):
            if i in self.frozen:
                continue
            next_paths = {}
            next_counts = Counter()
            for (n, cool), pos in paths.items():
                for take in (False, True):
                    if take and (cool or n == self.limit or i not in allowed):
                        continue
                    if (i, n+take) in self.checks:
                        continue
                    state = n+take, take
                    next_counts[state] += counts[n, cool]
                    next_paths.setdefault(state, pos+(i,) if take else pos)
            paths, counts = next_paths, next_counts
        result = []
        for n in sorted({n for n, _ in paths}):
            example = paths[n, False] if (n, False) in paths else paths[n, True]
            result.append(Schedules(n, counts[n, False]+counts[n, True], example))
        return result
