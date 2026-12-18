"""Compare two shortlists or two equally timed searches using one verdict per job."""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

HEADERS = {
    "top10": ["job_id", "rank_a", "rank_b", "verdict"],
    "timed": ["job_id", "found_a", "found_b", "verdict"],
}
VERDICTS = ("useful", "unsuitable", "pending")
DEMO_RANKING = [
    ("r1", "1", "2", "useful"),
    ("r2", "2", "", "pending"),
    ("r3", "", "1", "useful"),
    ("r4", "3", "3", "pending"),
    ("r5", "", "4", "unsuitable"),
]
DEMO_SEARCH = [
    ("s1", "1", "1", "useful"),
    ("s2", "1", "0", "useful"),
    ("s3", "0", "1", "pending"),
    ("s4", "0", "1", "unsuitable"),
]


def _memberships(rows, mode):
    """Split the union once. Never count a posting twice within one route."""
    seen, slots = set(), (set(), set())
    groups = {(True, False): Counter(), (False, True): Counter(), (True, True): Counter()}
    for line, row in enumerate(rows, 2):
        if len(row) != 4:
            raise ValueError(f"Row {line}: expected four fields")
        job_id, a, b, verdict = (v.strip() for v in row)
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", job_id) or job_id in seen:
            raise ValueError(f"Row {line}: invalid or repeated job_id")
        seen.add(job_id)
        if verdict not in VERDICTS:
            raise ValueError(f"Row {line}: use useful, unsuitable or pending")
        if mode == "top10":
            membership = (bool(a), bool(b))
            for rank, used in zip((a, b), slots):
                if rank:
                    if not re.fullmatch(r"[1-9]|10", rank) or rank in used:
                        raise ValueError(f"Row {line}: expected an unused rank from 1 to 10")
                    used.add(rank)
        else:
            if a not in ("0", "1") or b not in ("0", "1"):
                raise ValueError(f"Row {line}: found flags must be 0 or 1")
            membership = (a == "1", b == "1")
        if not any(membership):
            raise ValueError(f"Row {line}: neither route contains this job")
        groups[membership][verdict] += 1
    if not seen:
        raise ValueError("No observations. A blank file cannot establish a zero result")
    return groups[True, False], groups[False, True], groups[True, True]


def _counts(group):
    return {verdict: group[verdict] for verdict in VERDICTS}


def compare(mode, rows, minutes_a=None, minutes_b=None):
    if mode not in HEADERS:
        raise ValueError("Choose top10 or timed")
    if mode == "timed":
        if (type(minutes_a) is not int or type(minutes_b) is not int
                or minutes_a <= 0 or minutes_a != minutes_b):
            raise ValueError("Both routes require the same positive number of person-minutes")
    elif minutes_a is not None or minutes_b is not None:
        raise ValueError("Timing belongs to a separate search trial")

    only_a, only_b, shared = _memberships(rows, mode)
    delta = only_b["useful"] - only_a["useful"]
    # One blind verdict for each shared posting cancels even if it is pending.
    low = delta - only_a["pending"]
    high = delta + only_b["pending"]
    result = {
        "mode": mode,
        "distinct_jobs": only_a.total() + only_b.total() + shared.total(),
        "shared": _counts(shared), "A_only": _counts(only_a), "B_only": _counts(only_b),
        "useful_delta_B_minus_A": delta,
        "possible_delta_if_resolved": [low, high],
        "lead_despite_pending": "B" if low > 0 else "A" if high < 0 else None,
    }
    for name, group in (("A", only_a + shared), ("B", only_b + shared)):
        record = _counts(group)
        if mode == "top10":
            record["empty"] = 10 - group.total()
            record["useful_per_10"] = group["useful"] / 10
            record["useful_share_of_listed"] = (
                round(group["useful"] / group.total(), 4) if group.total() else None)
        else:
            record["person_minutes"] = minutes_a
            record["useful_per_person_hour"] = round(60 * group["useful"] / minutes_a, 4)
        result[name] = record
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("demo", help="Run two unrelated, fictional examples")
    for name, columns in HEADERS.items():
        command = commands.add_parser(name, help=f"CSV columns: {','.join(columns)}")
        command.add_argument("csv", type=Path)
        if name == "timed":
            command.add_argument("--minutes-a", type=int, required=True)
            command.add_argument("--minutes-b", type=int, required=True)
    args = parser.parse_args(argv)
    if args.mode == "demo":
        output = {"synthetic_only": True, "top10": compare("top10", DEMO_RANKING),
                  "timed": compare("timed", DEMO_SEARCH, 30, 30)}
    else:
        try:
            with args.csv.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.reader(handle, strict=True)
                if next(reader, None) != HEADERS[args.mode]:
                    raise ValueError("Expected CSV header " + ",".join(HEADERS[args.mode]))
                output = compare(args.mode, reader, getattr(args, "minutes_a", None),
                                 getattr(args, "minutes_b", None))
        except (OSError, UnicodeError, csv.Error):
            parser.error("Cannot read the input as a UTF-8 CSV file")
        except ValueError as error:
            parser.error(str(error))
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
