#!/usr/bin/env python3
"""Write one run marker (`<op>_run`) to the ledger in the one shape the profile allows.

A run marker closes a cycle's work in `augment_wiki/history.jsonl`: id `<op>-run-<date>`
(lettered `b`, `c`, ... when the ledger already holds that id), `kind` `<op>_run`, `ran`
the date or `YYYY-MM-DD HH:MM` it ran. Never a `date` key; `ledger.py` refuses it. Anything
else the run reports goes in `--field` pairs or `--phases`; the shape around the core stays open.

    python3 run_marker.py <vault> <op> [--ran DATE] [--id ID] [--field k=v ...] [--phases JSON]
    python3 run_marker.py <vault> <op> --next-id

    <op>       process, dream, mint, verify, digest, ... (lowercase letters)
    --ran      `YYYY-MM-DD` or `YYYY-MM-DD HH:MM`; default the current local time
    --field    one extra key. The value is read as JSON when it parses (3, true, ["a"]),
               otherwise kept as the string. Repeatable.
    --phases   a JSON object of per-phase results, stored as the `phases` key
    --next-id  print the id the next marker for <op> today would get, and write nothing
    --id       write the marker with exactly this id (`<op>-run-...`), refused when the
               ledger already holds it; how a cycle closes under the run id it fixed with
               --next-id at its start and stamped on every write since, even past midnight

Prints the new marker's id. Run `compact_index.py` afterwards: markers are skipped by the
index, but the compaction folds in anything else the session appended.

    python3 run_marker.py . verify --field summary="weekly sweep" --field held=2
    python3 run_marker.py . dream --ran "2026-12-03 04:10" --phases '{"detect": "3 stale", "regenerate": "ok"}'

Exit 0 written, 1 refused (nothing written; the problems are on stderr), 2 usage error.
"""
import _cli
import datetime, json, os, re, sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger


def parse_value(text):
    """JSON when `text` parses as JSON, else the string itself."""
    try:
        return json.loads(text)
    except ValueError:
        return text


def parse_pairs(pairs):
    out = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            sys.exit(f"run_marker.py: --field wants key=value, got {pair!r}")
        out[key] = parse_value(value)
    return out


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2 or args[0].startswith("-") or args[1].startswith("-"):
        print("usage: run_marker.py <vault> <op> [--ran DATE] [--field k=v ...] [--phases JSON]", file=sys.stderr)
        return 2
    vault, op, rest = args[0], args[1], args[2:]
    ran, fields, phases, fixed, next_id = None, [], None, None, False
    while rest:
        a = rest.pop(0)
        if a == "--next-id":
            next_id = True
            continue
        if a in ("--ran", "--field", "--phases", "--id") and not rest:
            print(f"run_marker.py: {a} needs a value", file=sys.stderr)
            return 2
        if a == "--ran":
            ran = rest.pop(0)
        elif a == "--field":
            fields.append(rest.pop(0))
        elif a == "--phases":
            phases = rest.pop(0)
        elif a == "--id":
            fixed = rest.pop(0)
        else:
            print(f"run_marker.py: unknown option {a!r}. Try --help.", file=sys.stderr)
            return 2
    if not re.fullmatch(r"[a-z]+", op):
        print(f"run_marker.py: <op> must be lowercase letters, got {op!r}", file=sys.stderr)
        return 2
    if next_id:
        if fixed or fields or phases is not None:
            print("run_marker.py: --next-id writes nothing and takes no other option but --ran", file=sys.stderr)
            return 2
        day = (ran or datetime.date.today().isoformat())[:10]
        print(ledger.run_marker(vault, op, day)["id"])
        return 0
    if fixed is not None and not re.fullmatch(rf"{op}-run-\d{{4}}-\d{{2}}-\d{{2}}[a-z0-9-]*", fixed):
        print(f"run_marker.py: --id must be {op}-run-<date>[suffix], got {fixed!r}", file=sys.stderr)
        return 2
    extra = parse_pairs(fields)
    if phases is not None:
        value = parse_value(phases)
        if not isinstance(value, dict):
            print("run_marker.py: --phases must be a JSON object", file=sys.stderr)
            return 2
        extra["phases"] = value
    ran = ran or datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if not re.match(r"\d{4}-\d{2}-\d{2}", ran):
        print(f"run_marker.py: ran must start with YYYY-MM-DD, got {ran!r}", file=sys.stderr)
        return 1
    try:
        entry = ledger.run_marker(vault, op, ran, **extra)
        if fixed is not None:
            if fixed in ledger._ledger_ids(vault):
                print(f"run_marker.py: {fixed} is already in the ledger; nothing written", file=sys.stderr)
                return 1
            entry["id"] = fixed
        ledger.append(vault, [entry])
    except ValueError as e:                       # a --field that sets an id, kind or ran
        print(f"run_marker.py: {e}", file=sys.stderr)
        return 1
    except ledger.LedgerError as e:
        for p in e.problems:
            print(f"refused: {p}", file=sys.stderr)
        return 1
    print(entry["id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
