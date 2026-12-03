#!/usr/bin/env python3
"""Log a System observation without touching the queue: a bug, a friction, a proposed fix.

A session that finds a plugin script failing, a rule that cannot be followed or a
manual step that should be a command records it here and carries on. It never edits
`augment_wiki/verify-queue.md`. The next `gen_verify_queue.py` run merges every pending
observation into that file's `## System observations` section and deletes the pending
file, as `history.pending/` is merged into the ledger, so two sessions that log at once
cannot overwrite each other and nothing is lost to a stale working copy.

    python3 observe.py <vault> add --where WHERE --what WHAT --fix FIX

`--where` names the script and line or the file; `--what` says what broke or what is
awkward; `--fix` is the proposed fix, a diff when it is small (several lines are kept, in
a fence if you give one). Writes `augment_wiki/observations.pending/<YYYYMMDDHHMMSS>-<6
hex>.md`, one bullet, and prints its path. The fix itself waits for the person's sign-off.
A subagent does not call this: it reports the observation in its result and its parent
logs it.

Importable: `write_observation(vault, where, what, fix, now=None)` returns the file path.
Exit 0 on success, 2 on a usage error.
"""
import _cli
import argparse, datetime, os, re, secrets, sys
_cli.help_guard()

PENDING = os.path.join("augment_wiki", "observations.pending")


def _one_line(value):
    return re.sub(r"\s+", " ", value).strip()


def format_observation(where, what, fix, day):
    """The bullet that `gen_verify_queue.py` merges: what, where and when, then the fix."""
    what, where = _one_line(what), _one_line(where)
    if not (what and where and fix.strip()):
        raise ValueError("--where, --what and --fix must each say something")
    head = f"- **{what}** Noticed {day.isoformat()} ({where}). Proposed fix: "
    fix_lines = fix.strip("\n").split("\n")
    first = fix_lines[0].strip()
    rest = ["  " + l if l.strip() else "" for l in fix_lines[1:]]
    tail = " Awaiting the person's sign-off."
    if rest:
        return "\n".join([head + first] + rest + ["  Awaiting the person's sign-off."]) + "\n"
    return head + first + tail + "\n"


def write_observation(vault, where, what, fix, now=None):
    """Write one pending observation; return its path."""
    now = now or datetime.datetime.now()
    body = format_observation(where, what, fix, now.date())
    d = os.path.join(vault, PENDING)
    os.makedirs(d, exist_ok=True)
    while True:
        path = os.path.join(d, f"{now.strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3)}.md")
        if not os.path.exists(path):
            break
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="observe.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("vault")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--where", required=True)
    a.add_argument("--what", required=True)
    a.add_argument("--fix", required=True)
    args = ap.parse_args(argv)
    try:
        print(write_observation(args.vault, args.where, args.what, args.fix))
    except ValueError as err:
        print(f"observe.py: {err}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
