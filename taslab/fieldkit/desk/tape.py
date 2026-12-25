"""Expanded TAS inputs from the controllable start; no arbitrary TAS commands."""
import itertools
import re

ORDER = "LRUDJKXCZVGSON"
MAP = {"C": "Y,B", "X": "X,T,B", "S": "P", "O": "C", "N": "N,T", "J": "J,C"}
LIMIT = 50000
FEATHER = re.compile(r"F,[0-9]{1,3}(?:\.[0-9]{1,8})?(?:,(?:0\.[0-9]{1,8}|1))?")


def buttons(s):
    if not isinstance(s, str) or len(set(s)) != len(s) or set(s) - set(ORDER):
        raise ValueError(f"invalid digital TAS buttons: {s!r}")
    if set("LR") <= set(s) or set("UD") <= set(s):
        raise ValueError("opposed directions")
    return "".join(k for k in ORDER if k in s)


def parse(text, axes=()):
    keys = []
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        count, sep, rest = s.partition(",")
        if not re.fullmatch(r"[1-9][0-9]{0,3}", count):
            raise ValueError(f"line {n}: expected a frame count")
        if rest in axes and FEATHER.fullmatch(rest):
            k = rest
        elif not sep or re.fullmatch(r"[A-Z](?:,[A-Z])*", rest):
            k = buttons(rest.replace(",", ""))
        else:
            raise ValueError(f"line {n}: unsupported key or analog input")
        keys.extend([k] * int(count))
        if len(keys) > LIMIT:
            raise ValueError("input limit")
    if not keys:
        raise ValueError("empty tape")
    return keys


def groups(keys):
    for k, runs in itertools.groupby(keys):
        count = sum(1 for _ in runs)
        while count:
            yield min(9999, count), k
            count -= min(9999, count)


def render(keys):
    if not 0 < len(keys) <= LIMIT:
        raise ValueError("input limit")
    return "".join(f"{n:4}" + (","+k if FEATHER.fullmatch(k) else "".join(","+b for b in buttons(k))) + "\n"
                   for n, k in groups(keys))


def plan(keys, axes=None):
    out = []
    for n, k in groups(keys):
        if axes and k in axes:
            out.append(f"{n},{axes[k]}")
        else:
            codes = (code for c in buttons(k) for code in MAP.get(c, c).split(","))
            out.append(str(n) + "".join("," + code for code in dict.fromkeys(codes)))
    return out


def verdict(task, r):
    deaths = sum(k == "death" for _, k, _ in r.events)
    elapsed, remainder = divmod(r.time, 170000)
    end = [r.stop, r.room, r.detail]
    valid = (end == task["end"] and not deaths and not r.time_reset and not r.warnings and not r.partial
             and not remainder and elapsed > 0 and 0 < len(r.frames) == len(r.times) and r.times[-1] == r.time)
    return dict(valid=valid, end=end, deaths=deaths, igt=elapsed, reset=r.time_reset,
                warnings=r.warnings, used=len(r.frames), saved=task["igt"] - elapsed if valid else None,
                chapter_igt=elapsed+task["offset"] if valid else None)
