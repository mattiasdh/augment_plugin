#!/usr/bin/env python3
"""Close a weekly sweep: regenerate, check, archive, mark the run, commit and push.

    python3 sweep_close.py <vault> --summary TEXT [--branch main] [--trailer TEXT ...]
            [--accept-defect TEXT ...] [--id RUN_ID] [--no-push | --no-commit]

The steps run in this order, and a sweep that stops early leaves a valid working tree and
no marker, never half a close:

 1. Freshness (`check_freshness.py`). Behind the remote: refuse, pull first. A fetch that
    fails (no remote, offline) cannot confirm the clone is current: refuse too, unless
    `--no-push` says the close stays local.
 2. Compaction, `sync_source_state`, the generated views (sources, timeline, theme bodies,
    hubs, the verify-queue header, search.json) and conformance. `gen_relations.py` is not
    run: its candidate lanes are the nightly cycle's, and redrawing them turned sweeps that
    wrote nothing into commits. A queue header whose only change is its `Last regenerated:`
    time is put back. These steps come BEFORE the marker, so a refusal never leaves a marker
    for a close that did not happen. A conformance defect, a refused source-state write or a
    generator that fails stops here, exit 1, nothing committed. A defect the person has seen
    and decided to carry is passed as `--accept-defect '<substring of the defect> -- <reason>'`
    (the reason is required, else exit 2). Each defect line an accept matched is recorded on
    the marker as `accepted_defects: [{"defect": <line>, "reason": <reason>}]`. An accept that
    matched no defect is reported and not recorded.
 3. `sweep_queue.py archive`: resolved queue items leave the live queue for the archive.
 4. The set to stage is computed now (see 6). When it is empty the sweep wrote nothing the
    plugin owns: exit 0, "nothing to commit", no marker, no commit. One exception, with
    `--id`: a sweep that committed each answer as it went leaves nothing to stage, yet it
    happened, so when an answer on channel `sweep` is recorded in the queue (live or archive)
    that no earlier `sweep_run`/`verify_run` marker covers, the marker is written
    and committed anyway. Answers on channel `tick` never count. Without `--id`, or with no
    such answer, the rule above stands. A marker lists the answers it covers in `answers:
    [{"id", "date", "rev"}]` (a marker without the field, an older one, covers those dated before
    its day), so a second close on the same day counts only an answer made since the first.
 5. The `sweep_run` marker (`ledger.run_marker` + `ledger.append`: id `sweep-run-<date>`, or
    exactly `--id RUN_ID`, the id the sweep fixed with `run_marker.py <vault> sweep --next-id`
    and stamped on its writes, refused before anything runs when malformed (exit 2) or already in
    the ledger (exit 1); `ran`, `summary`, `accepted_defects` if any), then compaction again and one more run of the
    verify-queue header generator, which reads the latest marker.
 6. Commit `SWEEP YYYY-MM-DD: <summary>`, a blank line, then the trailer lines. The close
    refuses to start when the index already holds staged paths. It stages every change under
    `augment_wiki/`, under `augment_memory/` (cards written, offers removed) and under the
    skills root `config.yaml` declares (reference edits, CHANGELOG lines, packages), tracked,
    new or deleted; a new note under `notes/_inbox/` whose frontmatter carries `assisted_by:`
    (a capture the sweep made through write); under `notes/`, the file side of a rename,
    restore or deletion `record_rename.py` recorded since HEAD, with the recorded hash (the
    reversal and recovery commands the plugin prints never stage, so the close does); elsewhere
    under `notes/` only a tracked note whose change is frontmatter alone (same `hash_source`
    content hash as in HEAD), while a note with its body edited is printed `left for you: <path>
    (body edited)`, a deleted or moved one `(deleted or moved)`, and never staged; any other
    new note, and anything outside those trees (`.obsidian/`, say), is never staged. The staged paths
    are added literally (never read as globs), printed, and exactly that set is committed. It refuses when `augment_wiki/.ledger.lock` or
    any other `*.lock` would be part of it.
 7. Push `HEAD` to `origin <branch>` (default `main`, the vault's rule; a session pinned to
    another branch passes it). A rejected push fetches that branch, merges it with
    `git merge --no-edit FETCH_HEAD` (never a rebase, never a force) and tries again, up to 4
    pushes in all. A merge conflict stops with exit 1 and leaves the merge for the person,
    with `git merge --abort` as the way back; a merge git refuses before starting (a file the
    close leaves uncommitted, which the remote also changed) stops with exit 1 and git's own
    message naming the files, with nothing to abort. After a pushed close the working tree equals the
    pushed HEAD; what a merge brought in (pending files, say) is folded by the next compaction.
    `--no-push` stops after the commit.

`--no-commit` runs every step up to and including the marker and the compaction after it,
then prints `would stage: <path>` for each path step 6 would commit (and the notes left for
the person) and commits nothing: the Tier 2 close, where Obsidian Git is the only thing that
commits (`obsidian-git:commit-and-sync` follows). The freshness step treats it as `--no-push`.

`--trailer TEXT` is repeatable: each one becomes a line of the commit's trailer block, in
order (`--trailer "Co-Authored-By: ..." --trailer "Claude-Session: ..."`). A literal `\\n`
inside a value also starts a new line, so one quoted text can carry the whole block.

Exit 0 closed (or nothing to commit), 1 refused or stopped (the reason is printed), 2 usage.
"""
import _cli
import argparse, datetime, json, os, re, subprocess, sys
_cli.help_guard()
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ledger
from hash_source import content_hash_bytes

ATTEMPTS = 4
VIEWS = ("gen_sources.py", "gen_timeline.py", "gen_themes.py", "gen_hubs.py",
         "gen_verify_queue.py", "gen_search.py")
QUEUE_REL = "augment_wiki/verify-queue.md"
WIKI_DIR, NOTES_DIR = "augment_wiki/", "notes/"
MEMORY_DIR, INBOX_DIR = "augment_memory/", "notes/_inbox/"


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
        say("sweep_close: refused. The clone is behind the remote: pull first, then close again.")
        return False
    if "UNVERIFIED" in out:
        if no_push:
            say("sweep_close: cannot confirm the clone is current (see above); going on locally because of --no-push.")
            return True
        say("sweep_close: refused. Cannot confirm the clone is current with the remote; "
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
    """(substring to match, reason) from `<substring> -- <reason>`; None when either part is empty."""
    match, sep, reason = text.partition(" -- ")
    match, reason = match.strip(), reason.strip()
    return (match, reason) if sep and match and reason else None


def settle(defects, accepts):
    """(unaccepted defects, accepted [{"defect", "reason"}], accepts that matched no defect)."""
    unaccepted, accepted, used = [], [], set()
    for d in defects:
        hits = [a for a in accepts if split_accept(a)[0] in d]
        if not hits:
            unaccepted.append(d)
        for a in hits:
            used.add(a)
            accepted.append({"defect": d, "reason": split_accept(a)[1]})
    return unaccepted, accepted, [a for a in accepts if a not in used]


def uncovered_sweep_answers(vault):
    """The answers on channel `sweep` the queue (live items and the archive) records that no earlier
    sweep marker covers, as [{"id", "date", "rev"}] in queue order.

    A marker covers the answers listed in its `answers` field. One written before that field existed
    covers by day: answers dated before its day are covered, those on or after it are not."""
    import sweep_queue as SQ
    import _queue_items as qi
    covered, since = set(), ""
    for _, e in ledger._jsonl(os.path.join(vault, ledger.HISTORY)):
        if isinstance(e, dict) and e.get("kind") in ledger.SWEEP_KINDS:
            if isinstance(e.get("answers"), list):
                covered |= {(a.get("id"), a.get("date"), a.get("rev")) for a in e["answers"] if isinstance(a, dict)}
            else:
                since = str(e.get("ran", ""))[:10]
    blocks = [b for s in SQ.Queue.read(vault).sections if s.name not in (SQ.OBS, SQ.RUNLOG) for b in s.blocks()]
    blocks += SQ.parse_blocks(SQ.archive_text(vault).split("\n"))
    out, seen = [], set()
    for b in blocks:
        if not b.id:
            continue
        for a in qi.Item(b.lines).answers():
            key = (b.id, a["date"], a["rev"])
            if a["channel"] == "sweep" and a["date"] >= since and key not in covered and key not in seen:
                seen.add(key)
                out.append({"id": b.id, "date": a["date"], "rev": a["rev"]})
    return out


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


def head_bytes(vault, path):
    """The file as HEAD has it, or None."""
    r = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=vault, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def frontmatter_only(vault, path):
    """True when the working note differs from HEAD in its frontmatter alone (same content hash)."""
    old = head_bytes(vault, path)
    try:
        with open(os.path.join(vault, path), "rb") as f:
            new = f.read()
    except OSError:
        return False
    return old is not None and content_hash_bytes(new) == content_hash_bytes(old)


def owned_dirs(vault):
    """The trees whose every change is the plugin's: the wiki, the memory, the skills root."""
    from _gen_util import skills_root
    try:
        root = skills_root(vault)
    except Exception:                       # an unreadable config declares no skills root
        root = ""
    return [WIKI_DIR, MEMORY_DIR] + ([root + "/"] if root else [])


def assisted_capture(vault, path):
    """True when the file's frontmatter block carries `assisted_by:` (a capture Claude made)."""
    try:
        with open(os.path.join(vault, path), encoding="utf-8-sig") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return False
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:]:
        if line.strip() == "---":
            return False
        if line.startswith("assisted_by:"):
            return True
    return False


HISTORY_REL = "augment_wiki/history.jsonl"
RETIRED = ("renamed", "deleted")


def recorded_moves(vault):
    """{NFC path: last entry} for the source lines appended to history.jsonl since HEAD that
    record a rename (both paths), a restore or a deletion: what `record_rename.py` writes after
    a move, a restore or a removal on disk that nothing has staged."""
    from detect_changes import nfc
    head = head_bytes(vault, HISTORY_REL) or b""
    try:
        with open(os.path.join(vault, HISTORY_REL), "rb") as f:
            cur = f.read()
    except OSError:
        return {}
    if cur.startswith(head):
        new = cur[len(head):].splitlines()
    else:                                   # not a pure append: every line HEAD lacks
        seen = set(head.splitlines())
        new = [l for l in cur.splitlines() if l not in seen]
    out = {}
    for line in new:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict) or not isinstance(e.get("id"), str) or e["id"].startswith(WIKI_DIR):
            continue
        note = str(e.get("note", ""))
        if e.get("status") in RETIRED or note.startswith(("renamed from ", "restored (")):
            out[nfc(e["id"])] = e
    return out


def recorded_move(vault, status, path, moves):
    """True when the change to `path` is the file side of a move, restore or deletion the ledger
    recorded since HEAD, with the recorded hash: a file on disk carries the live entry's hash, a
    file gone from disk is retired in the ledger and HEAD's copy carried the retired entry's hash."""
    from detect_changes import nfc
    from hash_source import content_hash
    e = moves.get(nfc(path))
    if e is None:
        return False
    full = os.path.join(vault, path)
    if os.path.exists(full):
        return e.get("status") not in RETIRED and bool(e.get("hash")) and content_hash(full) == e["hash"]
    if e.get("status") not in RETIRED:
        return False
    old = head_bytes(vault, path)
    return old is not None and (not e.get("hash") or content_hash_bytes(old) == e["hash"])


def plan(vault):
    """(paths to stage, notes left for the person as (path, why)).

    Everything under augment_wiki/, augment_memory/ and the declared skills root (tracked,
    new or deleted). A new note under notes/_inbox/ carrying `assisted_by:`. Under notes/, the
    file side of a rename, restore or deletion the ledger records since HEAD with the matching
    hash (`recorded_move`: the reversal and recovery commands the plugin prints never stage).
    Elsewhere under notes/, a tracked note only when its change is frontmatter alone, which is
    what the plugin's own state writes are; a note with its body edited, deleted or moved is
    left for the person, and any other new note is never staged. Nothing outside those trees
    is touched."""
    stage, left = [], []
    owned = owned_dirs(vault)
    moves = recorded_moves(vault)
    for status, path in changed_paths(vault):
        if path.startswith(tuple(owned)):
            stage.append(path)
        elif path.startswith(NOTES_DIR) and recorded_move(vault, status, path, moves):
            stage.append(path)
        elif status == "??" and path.startswith(INBOX_DIR):
            if assisted_capture(vault, path):
                stage.append(path)
        elif path.startswith(NOTES_DIR) and status != "??":
            if frontmatter_only(vault, path):
                stage.append(path)
            else:
                left.append((path, "body edited" if os.path.exists(os.path.join(vault, path))
                             else "deleted or moved"))
    return stage, left


def say_left(left):
    for p, why in left:
        say(f"left for you: {p} ({why})")


def is_lock(path):
    return path.endswith(".lock")


def trailer_lines(values):
    lines = []
    for v in values or []:
        lines += v.replace("\\n", "\n").splitlines()
    return lines


def refuse_locks(locks):
    say("sweep_close: refused to commit: a lock file would be part of the commit: " + ", ".join(locks))
    say("  A lock is left by a writer still running or one that died; remove it once no writer is "
        "running, then close again.")


def staged_paths(vault):
    return [p for p in git(vault, "diff", "--cached", "--name-only", "-z").stdout.split("\0") if p]


def commit(vault, summary, trailers, day):
    """Stage the planned paths and commit exactly them. 0 committed, 1 refused or failed."""
    stage, left = plan(vault)
    locks = [p for p in stage if is_lock(p)]
    if locks:
        refuse_locks(locks)
        return 1
    say_left(left)
    if not stage:
        say("sweep_close: nothing to stage after the marker; not committing.")
        return 1
    r = git(vault, "--literal-pathspecs", "add", "--", *stage)     # a path is a name, never a glob
    if r.returncode != 0:
        say("sweep_close: git add failed:\n" + r.stderr.strip())
        return 1
    say(f"staged {len(stage)} path(s):")
    for p in stage:
        say("  " + p)
    message = f"SWEEP {day}: {summary}"
    if trailers:
        message += "\n\n" + "\n".join(trailers)
    r = git(vault, "commit", "-q", "-F", "-", stdin=message + "\n")
    if r.returncode != 0:
        say("sweep_close: git commit failed:\n" + (r.stdout + r.stderr).strip())
        return 1
    say(f"committed: SWEEP {day}: {summary}")
    return 0


def push(vault, branch):
    """0 pushed, 1 stopped."""
    for attempt in range(1, ATTEMPTS + 1):
        r = git(vault, "push", "origin", f"HEAD:refs/heads/{branch}")
        if r.returncode == 0:
            say(f"pushed to origin/{branch}" + (f" (attempt {attempt})" if attempt > 1 else ""))
            return 0
        say(f"push to origin/{branch} was rejected (attempt {attempt} of {ATTEMPTS}): "
            + (r.stderr.strip().splitlines() or ["no reason given"])[-1])
        if attempt == ATTEMPTS:
            break
        f = git(vault, "fetch", "origin", branch)
        if f.returncode != 0:
            say("sweep_close: could not fetch the remote to merge: " + f.stderr.strip())
            return 1
        m = git(vault, "merge", "--no-edit", "FETCH_HEAD")
        if m.returncode != 0:
            if git(vault, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode == 0:
                say("sweep_close: merging origin/" + branch + " conflicted. The merge is left in place for you to resolve;")
                say("  to go back to the committed close: git merge --abort")
            else:
                say("sweep_close: git refused to merge origin/" + branch + " before starting, so nothing was merged "
                    "and the close stays committed locally. Commit or set aside the files it names below "
                    "(edits the close does not commit), then fetch, merge and push:")
            say((m.stdout + m.stderr).strip())
            return 1
        say(f"merged origin/{branch} (no rebase); pushing again")
    say(f"sweep_close: gave up after {ATTEMPTS} pushes. The close is committed locally; fetch, merge and push by hand.")
    return 1


# ---- the close ----

def main(argv=None):
    ap = argparse.ArgumentParser(prog="sweep_close.py", add_help=False)
    ap.add_argument("vault")
    ap.add_argument("--summary", required=True)
    ap.add_argument("--branch", default="main")
    ap.add_argument("--trailer", action="append", default=[])
    ap.add_argument("--accept-defect", action="append", default=[], dest="accept")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--no-commit", action="store_true")
    ap.add_argument("--id", dest="run_id")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    vault = args.vault
    if not args.summary.strip():
        say("sweep_close: --summary must not be empty")
        return 2
    for a in args.accept:
        if split_accept(a) is None:
            say(f"sweep_close: --accept-defect {a!r} needs a reason: '<text of the defect> -- <reason>'")
            return 2
    if args.run_id is not None and not re.fullmatch(r"(?:sweep|verify)-run-\d{4}-\d{2}-\d{2}[a-z0-9-]*", args.run_id):
        say(f"sweep_close: --id must be sweep-run-<date>[suffix], got {args.run_id!r}")
        return 2
    if args.run_id is not None and args.run_id.startswith("verify-run-"):
        say("sweep_close: a verify-run id cannot name a sweep marker; fix the id with run_marker.py <vault> sweep --next-id")
        return 2
    if not os.path.isfile(os.path.join(vault, "augment_wiki", "config.yaml")):
        say(f"sweep_close: {vault} is not a vault (no augment_wiki/config.yaml)")
        return 1
    top = git(vault, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(vault):
        say(f"sweep_close: {vault} must be the root of its git working tree")
        return 1

    if args.run_id is not None and args.run_id in ledger._ledger_ids(vault):
        say(f"sweep_close: refused: {args.run_id} is already in the ledger; fix a new id with "
            "run_marker.py <vault> sweep --next-id")
        return 1

    pre = staged_paths(vault)
    if pre:
        say("sweep_close: refused: the index already holds staged paths, which a close would commit "
            "under its own message. Commit or unstage them first:")
        for p in pre:
            say("  " + p)
        return 1

    if not freshness(vault, args.branch, args.no_push or args.no_commit):
        return 1

    stops = regenerate(vault)
    if stops:
        say("sweep_close: stopped before writing a marker:")
        for s in stops:
            say("  - " + s)
        return 1
    _, defects, out = conformance(vault)
    unaccepted, accepted, unmatched = settle(defects, args.accept)
    for a in unmatched:
        say(f"sweep_close: --accept-defect {a!r} matched no defect; not recorded")
    if unaccepted:
        say(f"sweep_close: stopped before writing a marker: {len(unaccepted)} conformance defect(s)")
        for d in unaccepted:
            say("  - " + d)
        say("  The regenerated files are valid, uncommitted state. Fix the defects, or carry one with "
            "--accept-defect '<text of the defect> -- <reason>', then close again.")
        return 1
    if accepted:
        say(f"carrying {len(accepted)} accepted defect(s)")

    r = script("sweep_queue.py", vault, "archive")
    echo(r)
    if r.returncode != 0:
        say("sweep_close: stopped before writing a marker: the queue archive failed:\n" + tail(r))
        return 1

    answers = uncovered_sweep_answers(vault)
    stage, left = plan(vault)               # before the marker: a refusal or an empty set must not leave one
    locks = [p for p in stage if is_lock(p)]
    if locks:
        refuse_locks(locks)
        return 1
    if not stage:
        say_left(left)
        if not (args.run_id is not None and answers):
            say("nothing to commit: the sweep wrote nothing the plugin owns, so there is no marker and no commit.")
            return 0
        say(f"nothing left to stage, but {len(answers)} sweep answer(s) are not covered by a sweep marker yet: "
            "writing the marker for them.")

    today = datetime.date.today()
    fields = {"summary": args.summary, "answers": answers}
    if accepted:
        fields["accepted_defects"] = accepted
    try:
        marker = ledger.run_marker(vault, "sweep", datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), **fields)
        if args.run_id is not None:
            marker["id"] = args.run_id
        ledger.append(vault, [marker])
    except ledger.LedgerError as e:
        say("sweep_close: the ledger refused the marker:\n  " + "\n  ".join(e.problems))
        return 1
    say(f"marker: {marker['id']}")
    r = script("compact_index.py", vault)
    echo(r)
    if r.returncode != 0:
        say("sweep_close: compaction after the marker failed:\n" + tail(r))
        return 1
    # the queue header reads the latest sweep_run marker, so it is refreshed once more here:
    # committed as it was before the marker, the next close would find it changed and never be clean
    r = script("gen_verify_queue.py", vault)
    if r.returncode != 0:
        say("sweep_close: the verify-queue header failed to regenerate after the marker:\n" + tail(r))
        return 1

    if args.no_commit:
        stage, left = plan(vault)
        say_left(left)
        for p in stage:
            say(f"would stage: {p}")
        say(f"--no-commit: {len(stage)} path(s) ready, nothing committed. Commit them with "
            "obsidian-git:commit-and-sync (Tier 2) or git.")
        return 0
    if commit(vault, args.summary, trailer_lines(args.trailer), today.isoformat()):
        return 1
    if args.no_push:
        say("--no-push: committed locally, not pushed.")
        return 0
    return push(vault, args.branch)


if __name__ == "__main__":
    sys.exit(main())
