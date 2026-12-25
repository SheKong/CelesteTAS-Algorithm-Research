"""Deterministic first-representative filter for ordered trajectory proposals."""
from dataclasses import dataclass
from typing import Hashable, Iterable, Iterator


@dataclass(frozen=True)
class Observation:
    # One stream belongs to one room, checkpoint, target object and event ordinal.
    proposal: Hashable
    tick: int
    position: tuple[float, float]
    velocity: tuple[float, float]
    movement: Hashable
    charges: int
    trigger_tick: int
    target_position: tuple[float, float]

    def key(self, include_phase: bool) -> tuple:
        motion = (self.tick, self.position, self.velocity, self.movement, self.charges)
        if include_phase:
            return motion + (self.trigger_tick, self.target_position)
        return motion


@dataclass(frozen=True)
class Decision:
    ordinal: int
    proposal: Hashable
    representative: Hashable
    kept: bool


def select(stream: Iterable[Observation], *, include_phase: bool) -> Iterator[Decision]:
    """Emit one auditable decision per proposal. No suffix information is used."""
    representatives = {}
    for index, item in enumerate(stream):
        key = item.key(include_phase)
        kept = key not in representatives
        if kept:
            representatives[key] = item.proposal
        yield Decision(index, item.proposal, representatives[key], kept)


def first_conflict(stream: Iterable[Observation]) -> tuple[Decision, Decision] | None:
    """Find the first item suppressed by motion-only but kept with phase."""
    rows = tuple(stream)
    compact = select(rows, include_phase=False)
    extended = select(rows, include_phase=True)
    return next(((a, b) for a, b in zip(compact, extended) if a.kept != b.kept), None)
