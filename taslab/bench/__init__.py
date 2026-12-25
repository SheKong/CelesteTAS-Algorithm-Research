"""Open development cases: digital TAS from the first controllable input."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from taslab.fieldkit.desk.tape import LIMIT, parse, render

FORMAT = "taslab.edit/1"
INPUT = "fieldkit.digital/1"


def digest(keys):
    return sha256(render(keys).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Case:
    """A single replacement. All coordinates refer to the expanded mother tape."""
    base: tuple[str, ...]
    begin: int
    end: int
    igt: int
    chapter: str
    terminal: tuple[str, str, str]
    desk: str
    seal: str
    room_events: tuple[str, ...] = ()
    consume_all: bool = False

    def __post_init__(self):
        if not (type(self.begin) is type(self.end) is int and 0 <= self.begin < self.end <= len(self.base)):
            raise ValueError("invalid edit interval")
        if type(self.igt) is not int or self.igt <= 0:
            raise ValueError("invalid mother time")
        if type(self.consume_all) is not bool:
            raise ValueError("expected a boolean consumption rule")
        if self.room_events and (len(self.room_events) < 2 or
                not all(isinstance(v, str) and v for v in self.room_events) or
                len(set(self.room_events)) != len(self.room_events)):
            raise ValueError("expected distinct room transition targets")
        if tuple(parse(render(self.base))) != self.base:
            raise ValueError("expected canonical digital input")

    @classmethod
    def load(cls, folder):
        meta = json.loads((folder/"case.json").read_bytes())
        if meta["format"] != FORMAT or meta["clock"] != "ChapterTime" or meta["offset"] != 0:
            raise ValueError("unsupported case format or clock")
        if meta.get("input_format", INPUT) != INPUT:
            raise ValueError("expected digital TAS, not simulator input")
        events = meta.get("room_events", [])
        if not isinstance(events, list):
            raise ValueError("expected a list of room events")
        base = tuple(parse((folder/"base.tas").read_text(encoding="ascii")))
        if digest(base) != meta["base"]:
            raise ValueError("mother input mismatch")
        a, b = meta["replace"]
        case = cls(base, a, b, meta["igt"], meta["chapter"], tuple(meta["terminal"]),
                   meta["desk"], meta["seal"], tuple(events), meta.get("consume_all", False))
        if meta.get("case_id", case.id) != case.id:
            raise ValueError("case rules or edit interval changed")
        return case

    @property
    def id(self):
        values = [FORMAT, INPUT, self.seal, self.chapter, self.terminal, digest(self.base),
                  self.igt, self.begin, self.end, self.room_events, self.consume_all]
        return sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()

    def write(self, folder: Path):
        folder.mkdir(parents=True)
        meta = dict(format=FORMAT, case_id=self.id, input_format=INPUT, base=digest(self.base), chapter=self.chapter,
                    clock="ChapterTime", offset=0, igt=self.igt, terminal=self.terminal,
                    desk=self.desk, seal=self.seal, replace=[self.begin, self.end],
                    room_events=self.room_events, consume_all=self.consume_all)
        (folder/"base.tas").write_bytes(render(self.base).encode("ascii"))
        (folder/"case.json").write_text(json.dumps(meta, indent=2)+"\n", encoding="utf8")

    def submit(self, text, *, whole=False):
        """Return the full immutable input. An empty snippet is an explicit deletion."""
        prefix = self.base[:self.begin]
        suffix = self.base[self.end:]
        if whole:
            keys = tuple(parse(text))
            if (len(keys) < len(prefix)+len(suffix) or keys[:self.begin] != prefix
                    or keys[len(keys)-len(suffix):] != suffix):
                raise ValueError("changed fixed input outside the edit interval")
        else:
            part = tuple(parse(text)) if text.strip() else ()
            keys = prefix+part+suffix
        if not 0 < len(keys) <= LIMIT:
            raise ValueError("invalid full tape length")
        return keys
