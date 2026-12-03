#!/usr/bin/env python3
"""Lift an autonomous cycle's writes back out, by run id (CONTRACT §12).

DREAM applies its own convergence and anchoring verdicts now, without waiting for
confirmation, which trades a night's delay for an error rate: the cycle's proposals
ran at roughly nine in ten approved over the three sweeps before autonomy was
granted, so about one write a night is one the person would have declined. That
trade only holds while the tenth write is cheap to undo, and "cheap" has to mean one
command against a batch, not a hand-audit of twenty notes.

So every autonomous write carries `"auto": true` and a `"run"` id in its history
entry (`apply_keywords.py --auto --run`), and this reads them back:

    undo_run.py . dream-run-2026-09-13              # revert that night's keyword writes
    undo_run.py . dream-run-2026-09-13 --dry-run    # say what it would revert
    undo_run.py . dream-run-2026-09-13 --only some-note::some-anchor  # one write, not the batch

**It reverts tags and aliases, and only reports mints.** A keyword is unsourced and carries no
claim, so removing one restores the prior state exactly (§7). A minted note is a
compiled artefact with sources behind it and possibly tags pointing at it, and
CONTRACT's never-delete rule is not suspended because the cycle rather than a person
wrote it: retiring one is a supersession, which is the person's call at VERIFY (§2).
This prints those for that decision rather than making it.

An alias write is reverted by restoring the note's `aliases:` to the `prev` list its
ledger line carries, through apply_aliases' own writer, with a ledger line of its own
(`prev` = the list replaced, `aliases` = the restored list, `run` = `undo-<run>`). Three things are not reverted and
are printed as `NOT REVERTED: <what>`: an alias line with no `prev` or no `aliases` (the list it wrote, which the run is compared against, never the prose) (written with
`--record-only`, the earlier list unknown), aliases the person has changed since the
run wrote them (never overwritten), and mints. Anything else autonomous that is neither
a tag nor an alias nor a mint is listed the same way.

**Renames, deletions and restores (`record_rename.py`) are reversed by recording the
reverse, never in the ledger alone**: the disk still shows the move, so a ledger-only
revert would be re-recorded by the next detect. Each is printed `NOT REVERTED: <what>`
with the exact commands that reverse it on the lines below, for the person to run from the
vault: a rename, `mkdir -p` of OLD's folder and `mv NEW OLD`, then `record_rename.py <vault>
NEW '=>' OLD` (which repoints the citing notes and rewrites their citation text back); a
deletion, `git restore --source=<commit>^ --worktree -- OLD` (the deleting commit, or HEAD
while it is uncommitted) then `record_rename.py <vault> --restore OLD`; a restore, `rm OLD`
then `record_rename.py <vault> --deleted OLD`. None of them stages anything, so the sweep's
`verify_close.py` (which refuses a pre-staged index) commits the files the ledger records as
moved, restored or deleted. The vault path in them is absolute, and a file path is the name
on disk or in git (NFD where the file came from macOS), so the commands find it. The citing notes' lines of the same operation
(repointed or keep-marked) are named as reversed with it. Undoing a tag passes `--no-link`,
so the pair is also recorded as a `no-link` dismissal in `relations_dismissed.jsonl`.

The reverting write is itself recorded, as an ordinary confirmed removal rather than
an autonomous one, because the person asked for it.
"""
import _cli
import json, os, re, shlex, subprocess, sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
import apply_aliases
import record_rename
from detect_changes import on_disk, git_deletion
from _gen_util import stamp

GAINED = re.compile(r"Keyword \[\[([^\]]+)\]\] gained")
HERE = os.path.dirname(os.path.abspath(__file__))


def base(i):
    return os.path.splitext(os.path.basename(str(i)))[0]


def _q(s):
    return shlex.quote(str(s))


def source_op(d, root):
    """(what, commands) for a record_rename source line of a run, or None for any other line.

    The new path's line of a rename returns ("", []): it is reversed with the old path's."""
    i, st, note = str(d.get("id", "")), d.get("status"), str(d.get("note", ""))
    if i.startswith("augment_wiki/"):
        if "rewrote" in d or note.startswith("citation repointed: "):
            return f"{i} (citation repointed by a rename; reversed with it)", []
        if re.match(r"source .* (deleted|restored)[;:]", note):
            return f"{i} ({note[:120]}; reversed with its source)", []
        return None
    rr = f"python3 {_q(os.path.join(HERE, 'record_rename.py'))} {_q(os.path.abspath(root))}"
    if st == "renamed" and d.get("renamed_to"):
        new = d["renamed_to"]
        parent = os.path.dirname(i)
        return (f"{i} renamed to {new}",
                ([f"mkdir -p {_q(parent)}"] if parent else [])
                + [f"mv {_q(on_disk(root, new))} {_q(i)}", f"{rr} {_q(new)} '=>' {_q(i)}"])
    if note.startswith("renamed from "):
        return "", []
    if st == "deleted" and d.get("deleted"):
        commit, stored = git_deletion(root, i)
        return f"{i} recorded deleted", [record_rename.restore_command(commit, [stored]),
                                         f"{rr} --restore {_q(i)}"]
    if note.startswith("restored ("):
        return f"{i} restored", [f"rm {_q(on_disk(root, i))}", f"{rr} --deleted {_q(i)}"]
    return None


def main():
    args = [a for a in sys.argv[1:]]
    dry = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    only = None
    if "--only" in args:
        i = args.index("--only")
        only = args[i + 1]
        del args[i:i + 2]
    pos = [a for a in args if not a.startswith("--")]
    if len(pos) < 2:
        sys.exit("usage: undo_run.py . <run-id> [--only slugA::slugB] [--dry-run]")
    root, run = pos[0], pos[1]

    hist = os.path.join(root, "augment_wiki/history.jsonl")
    pairs, mints, others, moves = [], [], [], []
    aliases = {}                       # rel -> [first line, last line] of this run
    for line in open(hist, encoding="utf-8"):
        if not line.strip():
            continue
        d = json.loads(line)
        if d.get("run") != run or not d.get("auto"):
            continue
        slug = base(d.get("id"))
        note = str(d.get("note", ""))
        op = source_op(d, root)
        if op is not None:
            if op[0]:
                moves.append(op)
            continue
        if d.get("kind") == "mint" or note.startswith("MINT"):
            mints.append((d.get("id"), note))
            continue
        if note.startswith("Aliases "):
            aliases.setdefault(d.get("id"), []).append(d)
            continue
        found = GAINED.findall(note)
        for target in found:
            pairs.append((slug, target))
        if not found and not note.startswith("Keyword "):
            others.append((d.get("id"), note))

    if only:
        want = tuple(only.split("::", 1))
        pairs = [p for p in pairs if p == want]
        if not pairs:
            sys.exit(f"error: {only!r} is not an autonomous write of run {run!r}")

    if only:
        aliases, others, moves = {}, [], []
    if not pairs and not mints and not aliases and not others and not moves:
        sys.exit(f"nothing to undo: run {run!r} recorded no autonomous writes")

    for a, b in pairs:
        print(f"{a} loses Keyword: {b}  (applied by {run})")
    for nid, note in mints:
        print(f"NOT REVERTED: {nid} (a mint)\n    {note[:160]}")
    if mints:
        print("a minted note is superseded at VERIFY, never deleted here (CONTRACT §2)")
    for nid, note in others:
        print(f"NOT REVERTED: {nid} ({note[:120]})")
    for what, cmds in moves:
        print(f"NOT REVERTED: {what}" + ("; reverse it by recording the reverse, run from the vault:"
                                         if cmds else ""))
        for c in cmds:
            print(f"  {c}")

    plans = []                          # (rel, path, prev, current)
    for rel, lines in aliases.items():
        slug = base(rel)
        path = os.path.join(root, rel)
        first, last = lines[0], lines[-1]
        if "prev" not in first or not isinstance(first["prev"], list):
            print(f"NOT REVERTED: aliases on {slug} (no prior list recorded)")
            continue
        try:
            cur = apply_aliases.current_aliases(path)
        except OSError:
            print(f"NOT REVERTED: aliases on {slug} (note not found)")
            continue
        if not isinstance(last.get("aliases"), list):
            print(f"NOT REVERTED: aliases on {slug} (no written list recorded)")
            continue
        if cur != last["aliases"]:
            print(f"NOT REVERTED: aliases on {slug} changed since {run}")
            continue
        if cur == first["prev"]:
            continue
        print(f"{slug} aliases back to: {', '.join(first['prev']) or '(none)'}  (applied by {run})")
        plans.append((rel, path, first["prev"], cur))

    if dry:
        print(f"dry run: {len(pairs)} tag(s) and {len(plans)} alias list(s) would be reverted, nothing written")
        return
    for rel, path, prev, cur in plans:
        what = f"Aliases set: {', '.join(prev)}" if prev else "Aliases removed"
        entry = ledger.wiki_entry(root, rel, f"{what}. Reverted at the person's request: written without "
                                  f"confirmation by {run}, undone with undo_run.py.",
                                  run=f"undo-{run}", prev=cur, aliases=list(prev))
        try:
            text = apply_aliases.render_aliases(open(path, encoding="utf-8").read(), prev, stamp())
            ledger.append(root, [entry])
        except (ValueError, ledger.LedgerError) as e:
            print(f"NOT REVERTED: aliases on {base(rel)} ({e})")
            continue
        if text is not None:
            apply_aliases.put(path, text)
        print(f"{base(rel)}: aliases restored")
    if plans:
        subprocess.run([sys.executable, os.path.join(HERE, "compact_index.py"), root], check=False)
    if not pairs:
        return

    cmd = [sys.executable, os.path.join(HERE, "apply_keywords.py"), root, "--remove", "--no-link",
           "--reason", f"Reverted at the person's request: applied without confirmation by {run}, "
                       f"undone with undo_run.py.",
           "--run", f"undo-{run}"] + [f"{a}::{b}" for a, b in pairs]
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
