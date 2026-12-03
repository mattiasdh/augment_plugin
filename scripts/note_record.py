#!/usr/bin/env python3
"""Append one source or wiki-note line to the ledger, built with the same builders every writer uses.

The process and mint skills record each source and each note with this, so the line has the
one shape `schema/write-profile.json` allows and a malformed one is refused before anything
is written (`ledger.append`, all or nothing). Run `compact_index.py` afterwards to project it
into the index.

    python3 note_record.py <vault> source --id PATH --kind K --hash H --status S [--processed DATE]
            [--produced WIKI_PATH ...] [--add-produced WIKI_PATH ...] [--note TEXT]
            [--renamed-to PATH] [--auto] [--run RUN_ID] [--set key=value ...] [--dry-run]
    python3 note_record.py <vault> wiki --rel WIKI_PATH --note TEXT [--auto] [--run RUN_ID]
            [--set key=value ...] [--dry-run]

`source` mirrors `ledger.source_entry`: `--id` is the vault-relative path, `--kind` one of
session|note|reference|correction, `--hash` 8 hex, `--status` processed|excluded|renamed|deleted,
`--processed` the date, `--produced` the wiki notes it produced (several paths after one flag).
`--processed` may be left out where the profile does not want it (status `excluded`).

A source the ledger already holds starts from its current entry (`ledger.current_entry`:
index, history, then pending), and only the flags given change it; the previous write's
`note`, `auto` and `run` are dropped. So a re-stamp after a rebuild is
`source --id PATH --hash H --processed DATE [--auto --run ID]`, and its `produced` list is
kept. `--add-produced` appends wiki paths to that list, skipping any already there (a mint
giving a source a new citing note); `--produced` replaces the list. A source with no entry
needs `--kind`, `--hash` and `--status`.

`wiki` mirrors `ledger.wiki_entry`: the entry is the note's current ledger state (title,
status, compiled_from, flags, ...) with this write's `--note`, `--auto` and `--run` stamped on.
`--set key=value` overrides or adds any other key (`flags=2`, `status=#stale`, `compiled=2026-12-03`),
and `--set key=null` removes it. A value is read as JSON when it parses (2, true, ["a"], {"k": 1}),
otherwise it is the string. `--set status=...` also writes the note's frontmatter `status:`
line, after the ledger line, through the same writer `record_rename.py` uses, so the two never
disagree. `--dry-run` prints the entry and writes nothing.

    python3 note_record.py . source --id "notes/10-19 Practice/meeting.md" --kind note \\
        --hash 0a1b2c3d --status processed --processed 2026-12-03 \\
        --produced augment_wiki/concept/pace-layering.md --run process-run-2026-12-03
    python3 note_record.py . wiki --rel augment_wiki/concept/pace-layering.md \\
        --note "rebuilt from the meeting note" --run process-run-2026-12-03 --set 'compiled=2026-12-03'

Exit 0 written (the entry is printed as JSON), 1 refused (nothing written; each problem on
stderr), 2 usage error.
"""
import _cli
import argparse, json, os, sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
from _note_status import write_status


def parse_value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def parse_sets(pairs):
    out = {}
    for pair in pairs or []:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            sys.exit(f"note_record.py: --set wants key=value, got {pair!r}")
        out[key] = parse_value(value)
    return out


def build_parser():
    ap = argparse.ArgumentParser(prog="note_record.py", description=__doc__.strip().splitlines()[0])
    ap.add_argument("vault")
    sub = ap.add_subparsers(dest="kind", required=True)
    s = sub.add_parser("source")
    s.add_argument("--id", required=True)
    s.add_argument("--kind", dest="source_kind")
    s.add_argument("--hash")
    s.add_argument("--status")
    s.add_argument("--processed")
    s.add_argument("--produced", nargs="*")
    s.add_argument("--add-produced", nargs="+", action="extend", default=[], dest="add_produced")
    s.add_argument("--note")
    s.add_argument("--renamed-to", dest="renamed_to")
    w = sub.add_parser("wiki")
    w.add_argument("--rel", required=True)
    w.add_argument("--note", required=True)
    for p in (s, w):
        p.add_argument("--auto", action="store_true")
        p.add_argument("--run")
        p.add_argument("--set", action="append", default=[])
        p.add_argument("--dry-run", action="store_true")
    return ap


def build(args):
    extra = parse_sets(args.set)
    if args.kind == "source":
        cur = ledger.current_entry(args.vault, args.id)
        if cur is not None:
            return restamp(cur, args, extra)
        missing = [f for f, v in (("--kind", args.source_kind), ("--hash", args.hash), ("--status", args.status)) if not v]
        if missing:
            print(f"note_record.py: {args.id} has no ledger entry yet, so {', '.join(missing)} must be given",
                  file=sys.stderr)
            sys.exit(2)
        args.produced = list(args.produced or [])
        for p in args.add_produced:
            if p not in args.produced:
                args.produced.append(p)
        e = ledger.source_entry(args.id, args.source_kind, args.hash, args.status, args.processed or "",
                                args.produced, note=args.note, renamed_to=args.renamed_to)
        if not args.processed:
            e.pop("processed")
            if not args.produced:
                e.pop("produced")
        if args.auto:
            e["auto"] = True
        if args.run:
            e["run"] = args.run
        for k, v in extra.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        return e
    return ledger.wiki_entry(args.vault, args.rel, args.note, auto=args.auto, run=args.run, **extra)


PER_WRITE = ("note", "auto", "run")


def restamp(cur, args, extra):
    """The source's current entry with the given flags applied; the last write's note, auto, run dropped."""
    e = {k: v for k, v in cur.items() if k not in PER_WRITE and k != "used"}
    for key, value in (("kind", args.source_kind), ("hash", args.hash), ("status", args.status),
                       ("processed", args.processed), ("renamed_to", args.renamed_to), ("note", args.note)):
        if value:
            e[key] = value
    if args.produced is not None:
        e["produced"] = list(args.produced)
    if args.add_produced:
        produced = list(e.get("produced") or [])
        for p in args.add_produced:
            if p not in produced:
                produced.append(p)
        e["produced"] = produced
    if args.auto:
        e["auto"] = True
    if args.run:
        e["run"] = args.run
    for k, v in extra.items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    return e


def main(argv=None):
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    entry = build(args)
    problems = ledger.validate(entry)
    if problems:
        for p in problems:
            print(f"refused: {p}", file=sys.stderr)
        return 1
    if not args.dry_run:
        try:
            ledger.append(args.vault, [entry])
        except ledger.LedgerError as e:
            for p in e.problems:
                print(f"refused: {p}", file=sys.stderr)
            return 1
        status = entry.get("status")
        if args.kind == "wiki" and "status" in parse_sets(args.set) and isinstance(status, str):
            write_status(os.path.join(args.vault, args.rel), status)    # the note says what the ledger says
    print(json.dumps(entry, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
