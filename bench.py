"""Public host tools: verify, rank and materialize digital TAS development cases."""
from collections import defaultdict
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from taslab.bench import Case, digest
from taslab.fieldkit.desk.tape import buttons, LIMIT

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read_table(name):
    with (DATA / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def cases():
    result = {}
    for line in (DATA / "recipes.jsonl").read_text(encoding="utf8").splitlines():
        item = json.loads(line)
        key = item["id"]
        check(re.fullmatch(r"[A-Za-z0-9_-]+", key) and key not in result, f"bad id: {key}")
        check(0 <= item["begin"] < item["end"] <= item["length"] <= LIMIT, key)
        check(0 < item["target"] < item["frames"], key)
        check(re.fullmatch("[a-f0-9]{64}", item["base"]), key)
        result[key] = item
    return result


def ranking(catalog, rows):
    """Count coverage, reference hits and per-task capped score, never sum frames."""
    totals = defaultdict(lambda: [0, 0, 0, 0., 0])
    tasks = defaultdict(set)
    for row in rows:
        case = row["case"]
        goal = catalog[case]["target"]
        points = int(row["gain"])
        key = (row["panel"], int(row["seconds"]), row["program"])
        check(case not in tasks[key], f"duplicate result: {key} {case}")
        check(points >= 0 and 0 < key[1] and points < catalog[case]["frames"], f"invalid score: {row}")
        tasks[key].add(case)
        stat = totals[key]
        stat[0] += 1
        stat[1] += int(points > 0)
        stat[2] += int(points >= goal)
        stat[3] += min(1, points / goal)
        stat[4] += int(row["status"] != "ok")
    common = {}
    for (panel, t, prog), ids in tasks.items():
        check(common.setdefault((panel, t), ids) == ids, f"unmatched panel: {panel}/{t}/{prog}")
    result = []
    for (panel, t, prog), (n, hits, ref, score, flags) in totals.items():
        result.append((panel, t, prog, n, hits, ref, round(score, 5), flags))
    return sorted(result, key=lambda r: (r[0], r[1], -r[4], -r[5], -r[6], r[2]))


def decode_source(raw):
    """Only expand digital input records following the first room marker. Never run commands."""
    active = False
    repeat = None
    tape = []
    for line in raw.decode("utf-8-sig").splitlines():
        s = line.strip()
        if s.startswith("#lvl_"):
            active = True
        if not active or not s or s.startswith("#"):
            continue
        if s.startswith(("ChapterTime:", "FileTime:")):
            break
        if match := re.fullmatch(r"repeat[ ,]+(\d{1,3})", s, re.I):
            check(repeat is None and int(match[1]) > 0, "nested or empty repeat")
            repeat = len(tape), int(match[1])
            continue
        if s.lower() == "endrepeat":
            check(repeat is not None, "unpaired repeat")
            start, count = repeat
            check(len(tape) + (len(tape)-start)*(count-1) <= LIMIT, "large repeat")
            tape.extend(tape[start:] * (count-1))
            repeat = None
            continue
        if s.startswith("RecordCount:"):
            continue
        match = re.fullmatch(r"(\d{1,4})((?:,[A-Z])*)", s.upper().replace(" ", ""))
        check(match is not None, "unsupported digital source line")
        tape.extend([buttons(match[2].replace(",", ""))] * int(match[1]))
        check(len(tape) <= LIMIT, "large source")
    check(active and repeat is None and tape, "incomplete source")
    return tuple(tape)


def read_blob(row, repo, archive):
    src = row["source"]
    if src["kind"] == "git":
        oid = src["blob"]
        check(re.fullmatch(r"[0-9a-f]{40}", oid), "invalid blob")
        check(repo is not None, "--git is required for a historical task")
        env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
        proc = subprocess.run(["git", "--no-optional-locks", "--no-replace-objects", "-C", str(repo),
                               "cat-file", "blob", oid], env=env, capture_output=True, timeout=20)
        check(proc.returncode == 0, f"{row['id']}: missing blob {oid} at {src['commit']}")
        raw = proc.stdout
        check(hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == oid, "blob mismatch")
    else:
        check(src["kind"] == "atelier" and archive is not None, "--archive is required")
        check(re.fullmatch("[a-f0-9]{64}", src["sha256"]), "invalid source digest")
        raw = (archive / (src["sha256"] + ".tas")).read_bytes()
        check(hashlib.sha256(raw).hexdigest() == src["sha256"], "wrong Atelier snapshot")
    return raw


def rebuild(row, raw):
    x = decode_source(raw)
    a, b = row["skip"], row["trim"]
    check(0 <= a < len(x) and 0 <= b < len(x)-a, "bad bounds")
    x = list(x[a:len(x)-b])
    edge = len(x)
    for i, j, actions in reversed(row["edits"]):
        check(0 <= i <= j <= edge, "overlapping edit")
        check(all(type(n) is int and 0 < n <= LIMIT for n, _ in actions), "bad count")
        check(len(x) - j + i + sum(n for n, _ in actions) <= LIMIT, "oversized edit")
        x[i:j] = [buttons(key) for n, key in actions for _ in range(n)]
        edge = i
    check(len(x) == row["length"] and digest(x) == row["base"], f"{row['id']}: input mismatch")
    return tuple(x)


def make_case(row, keys, desk):
    check(re.fullmatch(r"[A-Za-z0-9_-]+", desk), "invalid desk id")
    return Case(keys, row["begin"], row["end"], row["frames"], row["chapter"],
                tuple(row["terminal"]), desk, row["seal"], consume_all=row["consume_all"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("check")
    ranks = commands.add_parser("rank")
    ranks.add_argument("--panel")
    ranks.add_argument("--seconds", type=int)
    show = commands.add_parser("list")
    show.add_argument("--chapter")
    show.add_argument("--fold")
    for name in ("verify", "materialize"):
        p = commands.add_parser(name)
        p.add_argument("ids", nargs="+", help="task ids, or git for every pinned Git task")
        p.add_argument("--git", type=Path, help="existing historical Git object database")
        p.add_argument("--archive", type=Path, help="directory of <sha256>.tas sources")
        if name == "materialize":
            p.add_argument("--desk", help="local calibrated desk name, defaults to the recorded desk")
    args = parser.parse_args()
    catalog = cases()
    if args.cmd in ("rank", "check"):
        events = read_table("results.csv")
        result = ranking(catalog, events)
        if args.cmd == "check":
            flat = read_table("tasks.csv")
            check(len(catalog) == len(flat) and {r["id"] for r in flat} == set(catalog), "task index mismatch")
            for row in flat:
                check(all(str(catalog[row["id"]][k]) == v for k, v in row.items()), "metadata mismatch")
            check(all((ROOT/"algorithms"/r[2]/"main.py").is_file() for r in result), "missing entry")
            for path, expected in json.loads((DATA/"checksums.json").read_text("utf8")).items():
                check(hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == expected, path)
            print(f"{len(catalog)} tasks, {len(events)} score rows, {len(result)} rankings verified.")
            return
        print("panel seconds program tasks improved reached score flags")
        for row in result:
            if args.panel and row[0] != args.panel or args.seconds and row[1] != args.seconds:
                continue
            print(*row)
    elif args.cmd == "list":
        for key, row in catalog.items():
            if args.chapter and row["chapter"] != args.chapter or args.fold and row["fold"] != args.fold:
                continue
            print(key, row["site"], row["fold"], row["frames"], row["end"]-row["begin"])
    else:
        ids = args.ids
        if ids == ["git"]:
            ids = [n for n, r in catalog.items() if r["source"]["kind"] == "git"]
        for name in ids:
            check(name in catalog, f"unknown case: {name}")
            row = catalog[name]
            keys = rebuild(row, read_blob(row, args.git, args.archive))
            if args.cmd == "materialize":
                out = ROOT/".local"/"cases"/name
                make_case(row, keys, args.desk or row["desk"]).write(out)
                print(out)
        print(len(ids), "mother tapes verified")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(str(exc))
