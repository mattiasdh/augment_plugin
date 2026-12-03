#!/usr/bin/env python3
"""Close a weekly sweep: regenerate, check, archive, mark the run, commit and push.

    python3 verify_close.py <vault> --summary TEXT [--branch main] [--trailer TEXT ...]
            [--accept-defect TEXT ...] [--no-push]

The steps run in this order, and a sweep that stops early leaves a valid working tree and
no marker, never half a close:

 1. Freshness (`check_freshness.py`). Behind the remote: refuse, pull first. A fetch that
    fails (no remote, offline) cannot confirm the clone is current: refuse too, unless
    `--no-push` says the close stays local.
 2. Compaction, `sync_source_state`, the generated views (sources, timeline, relations,
    theme bodies, hubs, the verify-queue header, search.json; a queue header whose only change
    is its `Last regenerated:` time is put back, so a sweep that wrote nothing stays clean) and conformance. These are
    the same regeneration any session may run, and they come BEFORE the marker, so a
    refusal never leaves a marker for a close that did not happen. A conformance defect, a
    refused source-state write or a generator that fails stops here, exit 1, nothing
    committed. A defect the person has seen and decided to carry is passed as
    `--accept-defect TEXT`: TEXT matches a defect line by substring (whatever follows a
    ` -- ` is the reason and is not matched), and every accepted text that matched is
    recorded on the marker as `accepted_defects`. An accept that matched no defect is
    reported and not recorded.
 3. `verify_queue.py archive`: resolved queue items leave the live queue for the archive.
 4. A tree with nothing changed after steps 2 and 3 commits nothing: exit 0, "nothing to
    commit", no marker.
 5. The `verify_run` marker (`ledger.run_marker` + `ledger.append`: id `verify-run-<date>`,
    `ran`, `summary`, `accepted_defects` if any), then compaction again and one more run of the
    verify-queue header generator, which reads the latest marker.
 6. Commit `VERIFY YYYY-MM-DD: <summary>`, a blank line, then the trailer lines. Stages the
    tracked changes (frontmatter edits in `notes/`, the ledger, the views) and new files under
    `augment_wiki/`; it never stages anything else, and refuses to commit when
    `augment_wiki/.ledger.lock` or any other `*.lock` would be part of it.
 7. Push `HEAD` to `origin <branch>` (default `main`, the vault's rule; a session pinned to
    another branch passes it). A rejected push fetches that branch, merges it with
    `git merge --no-edit FETCH_HEAD` (never a rebase, never a force) and tries again, up to 4
    pushes in all. A merge conflict stops with exit 1 and leaves the merge for the person,
    with `git merge --abort` as the way back. `--no-push` stops after the commit.

`--trailer TEXT` is repeatable: each one becomes a line of the commit's trailer block, in
order (`--trailer "Co-Authored-By: ..." --trailer "Claude-Session: ..."`). A literal `\\n`
inside a value also starts a new line, so one quoted text can carry the whole block.

Exit 0 closed (or nothing to commit), 1 refused or stopped (the reason is printed), 2 usage.
"""
import _cli
import argparse, datetime, os, subprocess, sys
_cli.help_guard()
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ledger

ATTEMPTS = 4
VIEWS = ("gen_sources.py", "gen_timeline.py", "gen_relations.py", "gen_themes.py", "gen_hubs.py",
         "gen_verify_queue.py", "gen_search.py")
QUEUE_REL = "augment_wiki/verify-queue.md"
PUSH_DIRS = ("augment_wiki/",)      # new (untracked) files the close may stage; tracked changes always


def say(text=""):
    print(text, flush=True)


def script(name, vault, *args):
    """Run a sibling script against the vault; the completed process."""
    return subprocess.run([sys.executable, os.path.join(HERE, name), vault, *args],
                          capture_output=True, text=True)


def git(vault, *args, stdin=None):
    return subprocess.run(["git", *args], cwd=vault, capture_output=True, text=True, input=stdin)


def echo(r):
    out = (r.stdout or "").strip()
    if out:
        say(out)
    return out


def tail(r):
    return "\n".join(((r.stdout or "") + (r.stderr or "")).strip().splitlines()[-8:])


# ---- step 1: freshness ----

def freshness(vault, branch, no_push):
    """True when the close may go on. Behind refuses; an unconfirmable clone refuses unless --no-push."""
    r = subprocess.run([sys.executable, os.path.join(HERE, "check_freshness.py"), vault, "--branch", branch],
                       capture_output=True, text=True)
    out = echo(r)
    if r.returncode != 0:
        say("verify_close: refused. The clone is behind the remote: pull first, then close again.")
        return False
    if "UNVERIFIED" in out:
        if no_push:
            say("verify_close: cannot confirm the clone is current (see above); going on locally because of --no-push.")
            return True
        say("verify_close: refused. Cannot confirm the clone is current with the remote; "
            "reach it and close again, or pass --no-push to close locally.")
        return False
    return True


# ---- step 2: regenerate and check ----

def regenerate(vault):
    """Compaction, source state, the views. A list of hard-stop problems, [] when all ran."""
    stops = []
    os.makedirs(os.path.join(vault, "augment_wiki", "view"), exist_ok=True)
    os.makedirs(os.path.join(vault, "augment_wiki", "hub"), exist_ok=True)
    r = script("compact_index.py", vault)
    echo(r)
    if r.returncode != 0:
        return [f"compact_index.py failed:\n{tail(r)}"]
    import sync_source_state
    written, unchanged = sync_source_state.sync(vault)
    say(f"state: {written} written, {unchanged} unchanged")
    stops += [f"source state: a write would move the content hash of {i}" for i in sync_source_state.sync.refused]
    for name in VIEWS:
        r = script(name, vault)
        if r.returncode != 0:
            stops.append(f"{name} failed:\n{tail(r)}")
    drop_stamp_only_change(vault, QUEUE_REL)
    return stops


def drop_stamp_only_change(vault, rel):
    """Restore `rel` from HEAD when regeneration changed nothing but its `Last regenerated:` stamp.

    The queue header carries a time of day, so every regeneration would otherwise dirty the
    file and no sweep could ever be a clean tree. A real change, or the person's own uncommitted
    edit to the queue, shows up as another changed line and is left alone."""
    r = git(vault, "diff", "-U0", "HEAD", "--", rel)
    if r.returncode != 0:
        return
    changed = [l for l in r.stdout.splitlines()
               if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    if changed and all(l[1:].startswith("Last regenerated:") for l in changed):
        git(vault, "checkout", "HEAD", "--", rel)


def conformance(vault):
    """(returncode, defect lines). Defects are the `  - ` lines under CONFORMANCE DEFECTS."""
    r = script("conformance.py", vault)
    out = r.stdout or ""
    defects, inside = [], False
    for line in out.splitlines():
        if line.startswith("CONFORMANCE DEFECTS"):
            inside = True
        elif inside and line.startswith("  - "):
            defects.append(line[4:].strip())
        elif inside and line.strip() and not line.startswith(" "):
            inside = False
    if r.returncode != 0 and not defects:
        defects = [f"conformance.py failed without naming a defect:\n{tail(r)}"]
    return r.returncode, defects, out


def split_accept(text):
    """(substring to match, the whole text) for an --accept-defect; a reason follows ` -- `."""
    return text.split(" -- ", 1)[0].strip(), text


def settle(defects, accepts):
    """(unaccepted defects, accepts that matched, accepts that matched nothing)."""
    unaccepted, used = [], set()
    for d in defects:
        hit = [a for a in accepts if split_accept(a)[0] and split_accept(a)[0] in d]
        if hit:
            used.update(hit)
        else:
            unaccepted.append(d)
    return unaccepted, [a for a in accepts if a in used], [a for a in accepts if a not in used]


# ---- steps 6 and 7: commit and push ----

def changed_paths(vault):
    """[(status, path)] from `git status --porcelain -z -uall`."""
    r = git(vault, "status", "--porcelain", "-z", "-uall")
    if r.returncode != 0:
        raise RuntimeError("git status failed: " + r.stderr.strip())
    out, parts = [], r.stdout.split("\0")
    i = 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if status[0] in "RC":
            i += 1                      # the rename's source path follows
        out.append((status, path))
    return out


def stageable(changes):
    """The paths a close may stage: any tracked change, and new files under augment_wiki/."""
    return [p for s, p in changes if s != "??" or p.startswith(PUSH_DIRS)]


def is_lock(path):
    return path.endswith(".lock")


def trailer_lines(values):
    lines = []
    for v in values or []:
        lines += v.replace("\\n", "\n").splitlines()
    return lines


def locks_in_commit(vault):
    """The lock files a commit would carry: stageable in the working tree, or already staged."""
    cached = [p for p in git(vault, "diff", "--cached", "--name-only", "-z").stdout.split("\0") if p]
    return sorted({p for p in stageable(changed_paths(vault)) + cached if is_lock(p)})


def refuse_locks(locks):
    say("verify_close: refused to commit: a lock file would be part of the commit: " + ", ".join(locks))
    say("  A lock is left by a writer still running or one that died; remove it once no writer is "
        "running, then close again.")


def commit(vault, summary, trailers, day):
    """Stage and commit. 0 committed, 1 refused or failed."""
    locks = locks_in_commit(vault)
    if locks:
        refuse_locks(locks)
        return 1
    paths = stageable(changed_paths(vault))
    if paths:
        r = git(vault, "add", "--", *paths)
        if r.returncode != 0:
            say("verify_close: git add failed:\n" + r.stderr.strip())
            return 1
    message = f"VERIFY {day}: {summary}"
    if trailers:
        message += "\n\n" + "\n".join(trailers)
    r = git(vault, "commit", "-q", "-F", "-", stdin=message + "\n")
    if r.returncode != 0:
        say("verify_close: git commit failed:\n" + (r.stdout + r.stderr).strip())
        return 1
    say(f"committed: VERIFY {day}: {summary}")
    return 0


def push(vault, branch):
    """0 pushed, 1 stopped."""
    merged = False
    for attempt in range(1, ATTEMPTS + 1):
        r = git(vault, "push", "origin", f"HEAD:refs/heads/{branch}")
        if r.returncode == 0:
            say(f"pushed to origin/{branch}" + (f" (attempt {attempt})" if attempt > 1 else ""))
            if merged:
                script("compact_index.py", vault)
                if git(vault, "status", "--porcelain", "--", "augment_wiki/index.jsonl").stdout.strip():
                    say("note: the merge brought in ledger lines the index does not have yet; "
                        "compact_index.py has rewritten it. Commit it with the next change.")
            return 0
        say(f"push to origin/{branch} was rejected (attempt {attempt} of {ATTEMPTS}): "
            + (r.stderr.strip().splitlines() or ["no reason given"])[-1])
        if attempt == ATTEMPTS:
            break
        f = git(vault, "fetch", "origin", branch)
        if f.returncode != 0:
            say("verify_close: could not fetch the remote to merge: " + f.stderr.strip())
            return 1
        m = git(vault, "merge", "--no-edit", "FETCH_HEAD")
        if m.returncode != 0:
            say("verify_close: merging origin/" + branch + " conflicted. The merge is left in place for you to resolve;")
            say("  to go back to the committed close: git merge --abort")
            say((m.stdout + m.stderr).strip())
            return 1
        merged = True
        say(f"merged origin/{branch} (no rebase); pushing again")
    say(f"verify_close: gave up after {ATTEMPTS} pushes. The close is committed locally; fetch, merge and push by hand.")
    return 1


# ---- the close ----

def main(argv=None):
    ap = argparse.ArgumentParser(prog="verify_close.py", add_help=False)
    ap.add_argument("vault")
    ap.add_argument("--summary", required=True)
    ap.add_argument("--branch", default="main")
    ap.add_argument("--trailer", action="append", default=[])
    ap.add_argument("--accept-defect", action="append", default=[], dest="accept")
    ap.add_argument("--no-push", action="store_true")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    vault = args.vault
    if not args.summary.strip():
        say("verify_close: --summary must not be empty")
        return 2
    if not os.path.isfile(os.path.join(vault, "augment_wiki", "config.yaml")):
        say(f"verify_close: {vault} is not a vault (no augment_wiki/config.yaml)")
        return 1
    top = git(vault, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(vault):
        say(f"verify_close: {vault} must be the root of its git working tree")
        return 1

    if not freshness(vault, args.branch, args.no_push):
        return 1

    stops = regenerate(vault)
    if stops:
        say("verify_close: stopped before writing a marker:")
        for s in stops:
            say("  - " + s)
        return 1
    _, defects, out = conformance(vault)
    unaccepted, accepted, unmatched = settle(defects, args.accept)
    for a in unmatched:
        say(f"verify_close: --accept-defect {a!r} matched no defect; not recorded")
    if unaccepted:
        say(f"verify_close: stopped before writing a marker: {len(unaccepted)} conformance defect(s)")
        for d in unaccepted:
            say("  - " + d)
        say("  The regenerated files are valid, uncommitted state. Fix the defects, or carry one with "
            "--accept-defect '<text of the defect> -- <reason>', then close again.")
        return 1
    if accepted:
        say(f"carrying {len(accepted)} accepted defect(s)")

    r = script("verify_queue.py", vault, "archive")
    echo(r)
    if r.returncode != 0:
        say("verify_close: stopped before writing a marker: the queue archive failed:\n" + tail(r))
        return 1

    locks = locks_in_commit(vault)          # before the marker: a refusal must not leave one behind
    if locks:
        refuse_locks(locks)
        return 1
    if not stageable(changed_paths(vault)):
        say("nothing to commit: the sweep wrote nothing, so there is no marker and no commit.")
        return 0

    today = datetime.date.today()
    fields = {"summary": args.summary}
    if accepted:
        fields["accepted_defects"] = accepted
    try:
        marker = ledger.run_marker(vault, "verify", datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), **fields)
        ledger.append(vault, [marker])
    except ledger.LedgerError as e:
        say("verify_close: the ledger refused the marker:\n  " + "\n  ".join(e.problems))
        return 1
    say(f"marker: {marker['id']}")
    r = script("compact_index.py", vault)
    echo(r)
    if r.returncode != 0:
        say("verify_close: compaction after the marker failed:\n" + tail(r))
        return 1
    # the queue header reads the latest verify_run marker, so it is refreshed once more here:
    # committed as it was before the marker, the next close would find it changed and never be clean
    r = script("gen_verify_queue.py", vault)
    if r.returncode != 0:
        say("verify_close: the verify-queue header failed to regenerate after the marker:\n" + tail(r))
        return 1

    if commit(vault, args.summary, trailer_lines(args.trailer), today.isoformat()):
        return 1
    if args.no_push:
        say("--no-push: committed locally, not pushed.")
        return 0
    return push(vault, args.branch)


if __name__ == "__main__":
    sys.exit(main())
