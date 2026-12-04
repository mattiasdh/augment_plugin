#!/usr/bin/env python3
"""What a promotion run would do, per (augment item, aa file) pair: read-only (design §4 step 1, §6).

For each item it reads the pair records (`ledger.promotion_state`), hashes the item now
(`promote_hash.py`) and compares the aa file on the clone's `origin/main` with the record's
`aa_blob`, the blob promotion itself last pushed. It writes nothing: not the ledger, not the
vault, not the clone (no fetch unless `--fetch`). A move it finds is reported for the skill to
record with `promote_record.py move`.

**Items:** a wiki path (`augment_wiki/concept/x.md`, a project entity for its identity pair),
a memory card path (`augment_memory/card/<type>/x.md`), or `<entity path>#decisions` for the
entity's `## Decisions` lines (one row per line, keyed `<date>|<source>|<hash8>`).

**Status** per row, checked in this order:

  item-missing      the item is not on disk and no move could be followed; `candidates` lists
                    what was found when more than one place fits (never guessed). An item path
                    holding whitespace is reported here too, with a `reason`: aa's `origin` line
                    reads a path as `\\S+`, so it cannot be promoted under that name
  decision-changed  no decision line matches the record (see "Decision matching"); `candidates`
                    are the unmatched lines of the same date, for mdh to confirm; they are not
                    also offered as new
  mr-open           the pair is `proposed`: its MR is still open; do not stack a new one
  new               no record, or a record whose aa file was never pushed to `main`
  aa-missing        the aa file promotion pushed is gone from `origin/main` (deleted or moved)
  aa-superseded     the aa card's `state` on `origin/main` is superseded or contested
  aa-changed        the aa file's blob on `origin/main` is none of: the record's `aa_blob`, its
                    `pending_blob` (promotion's own push in an open MR, `refresh-blob`), and, while
                    that MR is open, the file on the MR's branch (`refs/merge-requests/<iid>/head`,
                    fetched with `--fetch`). Someone else's edit; `aa_diff` shows it. Skipped for a
                    `closed` pair never merged, whose pushed blob never reached `main` (a closed
                    pair once merged carries its merged `aa_blob` again and is checked)
  unchanged         the item hash equals the record's `item_hash`, or its `held_hash` (a `held`
                    pair held at this version)
  update            the item hash differs (a `linked` pair, which has no hash, is an update)

**Decision matching.** A decision record's `item_hash` is the 8-hex hash of the line's
normalised text (the last part of a decision key); its id keeps the key of the first
promotion. A line matches when, in order: its key is the record's key; or its date is the
key's, its source is the key's source or a name the ledger's `renamed_to` lines gave that
source since, and its text hash is the key's or the record's `item_hash`; or, ignoring the
source, exactly one line of that date has that text hash (a renamed source the ledger does
not know).

**Moves:** an item not on disk is followed through, in order: the pair's own `moved` line in
the ledger; the ledger's `renamed_to` lines; for a memory card, the same slug in another type
folder (or the flat `card/` layout); for a wiki note, a rename git shows between the record's
`vault_commit` and `HEAD`. Exactly one match is followed and reported as `move: {item, to,
aa_path}` (record it with `promote_record.py <vault> move --item ITEM --aa-path A --to TO
[--key K]`); more than one is `item-missing` with the candidates.

**Diffs:** `augment_diff` is `git -C <vault> diff <vault_commit> -- <item>` (old and new path
after a move) when the vault is a git repository and the record names a commit it knows, else
null. `aa_diff` is the diff from the record's `aa_blob` to the file on `origin/main`, for
aa-changed and aa-superseded, else null.

    python3 promote_plan.py <vault> <item>... --aa <clone> [--fetch] [--json]

Each row: item (as asked), item_now (its path on disk now), status, aa_path (null for a new item: the skill proposes the destination),
record (the pair's last ledger line or null), item_hash_now, augment_diff, aa_diff, and where
they apply key, decision, candidates, move, aa_state. Text output prints one line per
row. Exit 0, 2 on a usage error, a clone without `origin/main`, or a failed `--fetch`.

Importable: `plan(vault, items, aa_clone=None, fetch=False) -> [row]`, `hash_kind(path)`,
`match_decision(lines, rec, renames)`, `source_renames(history)`, `PlanError`.
"""
import _cli
import argparse, glob, json, os, re, subprocess, sys, unicodedata
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
import promote_hash

DECISIONS = "#decisions"
REF = "origin/main"
AA_STOP_STATES = ("superseded", "contested")
_SPACE = re.compile(r"\s")


class PlanError(Exception):
    pass


def _git(repo, *args):
    """stdout of a git command, or None when it fails or `repo` is not a repository."""
    try:
        p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def source_renames(history):
    """{source basename: {later basenames}} from the ledger's `renamed_to` lines, chained."""
    step = {}
    for e in history:
        if e.get("renamed_to") and isinstance(e.get("id"), str):
            step.setdefault(promote_hash._basename(e["id"]), set()).add(
                promote_hash._basename(e["renamed_to"]))
    out = {}
    for start in step:
        seen, todo = set(), [start]
        while todo:
            for n in step.get(todo.pop(), ()):
                if n not in seen and n != start:
                    seen.add(n)
                    todo.append(n)
        out[start] = seen
    return out


def match_decision(lines, rec, renames=None):
    """The decision line of `lines` the record `rec` (with a `key`) stands for, or None."""
    key = rec["key"]
    date, source, kh = key.split("|", 2)
    hashes = {kh, rec.get("item_hash")} - {None, ""}
    for l in lines:
        if l["key"] == key:
            return l
    sources = {source} | set((renames or {}).get(source, ()))
    for l in lines:
        if l["date"] == date and l["source"] in sources and _text_hash(l["key"]) in hashes:
            return l
    loose = [l for l in lines if l["date"] == date and _text_hash(l["key"]) in hashes]
    return loose[0] if len(loose) == 1 else None


def _norm(path):
    path = unicodedata.normalize("NFC", path.replace("\\", "/"))
    while path.startswith("./"):
        path = path[2:]
    return path


def hash_kind(path):
    return promote_hash._infer_kind(path)


def _is_git(vault):
    return (_git(vault, "rev-parse", "--is-inside-work-tree") or "").strip() == "true"


# ---- moves ----

def _history(vault):
    return [e for _, e in ledger._jsonl(os.path.join(vault, ledger.HISTORY)) if isinstance(e, dict)]


def _follow(vault, item, recs, state, history):
    """(new path or None, candidates). Exactly one live match is followed; several are returned."""
    seen, cur = set(), item
    # the pair's own recorded move, then ledger rename lines, chained
    while cur not in seen:
        seen.add(cur)
        tos = {e.get("to") for e in state.values() if e.get("item") == cur and e.get("state") == "moved"}
        tos |= {e.get("renamed_to") for e in history if e.get("id") == cur and e.get("renamed_to")}
        tos.discard(None)
        if len(tos) != 1:
            break
        cur = _norm(tos.pop())
        if os.path.isfile(os.path.join(vault, cur)):
            return cur, []
    found = []
    parts = item.split("/")
    if parts[0] == "augment_memory" and "card" in parts:
        slug = parts[-1]
        root = os.path.join(vault, "augment_memory", "card")
        hits = glob.glob(os.path.join(root, "*", slug)) + glob.glob(os.path.join(root, slug))
        found = sorted(_norm(os.path.relpath(p, vault)) for p in hits if os.path.isfile(p))
    elif _is_git(vault):
        bases = sorted({r.get("vault_commit") for r in recs if r.get("vault_commit")})
        for base in bases:
            out = _git(vault, "diff", "-M", "--diff-filter=R", "--name-status", base, "HEAD") or ""
            for line in out.splitlines():
                f = line.split("\t")
                if len(f) == 3 and f[0].startswith("R") and _norm(f[1]) == item:
                    found.append(_norm(f[2]))
        found = sorted({p for p in found if os.path.isfile(os.path.join(vault, p))})
    found = [p for p in found if p != item]
    if len(found) == 1:
        return found[0], []
    return None, found


# ---- aa side ----

def _aa_file(clone, aa_path):
    """(blob, text) of aa_path on origin/main, (None, None) when absent."""
    blob = _git(clone, "rev-parse", "--verify", "-q", f"{REF}:{aa_path}")
    if not blob:
        return None, None
    return blob.strip(), _git(clone, "show", f"{REF}:{aa_path}") or ""


def _aa_state(text):
    lines = (text or "").replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("state:"):
            return line.split(":", 1)[1].strip().strip("'\"") or None
    return None


def _aa_diff(clone, old_blob, aa_path):
    return _git(clone, "diff", old_blob, f"{REF}:{aa_path}")


def mr_ref(iid):
    return f"refs/remotes/origin/merge-requests/{iid}"


def fetch_mr(clone, iid):
    """Best effort: the MR's head as `mr_ref(iid)`; False when GitLab or the remote has none."""
    return _git(clone, "fetch", "-q", "origin", f"+refs/merge-requests/{iid}/head:{mr_ref(iid)}") is not None


def _mr_blob(clone, iid, aa_path):
    b = _git(clone, "rev-parse", "--verify", "-q", f"{mr_ref(iid)}:{aa_path}")
    return b.strip() if b else None


def _augment_diff(vault, rec, paths, is_git):
    commit = rec.get("vault_commit") if rec else None
    if not (is_git and commit):
        return None
    return _git(vault, "diff", "-M", commit, "--", *paths)


def _pair_status(rec, hash_now, clone, ctx=None):
    """(status, aa_state, aa_diff) for a recorded live pair."""
    ctx = ctx or {}
    st = rec.get("state")
    if st == "proposed":
        return "mr-open", None, None
    if clone:
        blob, text = _aa_file(clone, rec["aa_path"])
        never_reached_main = st == "closed" and rec["id"] not in ctx.get("once_merged", ())
        if blob is None:
            if rec.get("aa_blob") and not never_reached_main:
                return "aa-missing", None, None
            return "new", None, None
        aa_state = _aa_state(text)
        old = rec.get("aa_blob")
        if aa_state in AA_STOP_STATES:
            return "aa-superseded", aa_state, (_aa_diff(clone, old, rec["aa_path"]) if old else None)
        if old and blob != old and not never_reached_main:
            ours = {rec.get("pending_blob")}
            iid = rec.get("pending_mr_iid")
            if iid is not None and iid in ctx.get("open_iids", ()):
                ours.add(_mr_blob(clone, iid, rec["aa_path"]))
            if blob not in ours:
                return "aa-changed", aa_state, _aa_diff(clone, old, rec["aa_path"])
    if hash_now and hash_now in {rec.get("item_hash"), rec.get("held_hash")}:
        return "unchanged", None, None
    return "update", None, None


def _row(item, status, aa_path=None, record=None, hash_now=None, augment_diff=None, aa_diff=None, **extra):
    r = {"item": item, "item_now": None, "status": status, "aa_path": aa_path, "record": record,
         "item_hash_now": hash_now, "augment_diff": augment_diff, "aa_diff": aa_diff}
    r.update({k: v for k, v in extra.items() if v is not None})
    return r


# ---- items ----

def _locate(vault, item, recs, state, history):
    """(path now, move target or None, candidates). path now is None when not found."""
    if os.path.isfile(os.path.join(vault, item)):
        return item, None, []
    new, cands = _follow(vault, item, recs, state, history)
    return new, new, cands


def _plan_file(vault, item, live, state, history, clone, is_git, ctx=None):
    recs = [e for e in live if e.get("item") == item and not e.get("key")]
    now, moved_to, cands = _locate(vault, item, recs, state, history)
    if now is None:
        if not recs:
            return [_row(item, "item-missing", candidates=cands)]
        return [_row(item, "item-missing", r["aa_path"], r, candidates=cands) for r in recs]
    hash_now = promote_hash.item_hash(os.path.join(vault, now), hash_kind(now))
    if not recs and moved_to:       # a move already recorded: the live pair is under the new path
        recs = [e for e in live if e.get("item") == now and not e.get("key")]
        if recs:
            moved_to = None
    if not recs:
        return [_row(item, "new", hash_now=hash_now, item_now=now)]
    paths = [item, now] if now != item else [item]
    rows = []
    for r in recs:
        status, aa_state, aa_diff = _pair_status(r, hash_now, clone, ctx)
        move = {"item": item, "to": moved_to, "aa_path": r["aa_path"]} if moved_to else None
        rows.append(_row(item, status, r["aa_path"], r, hash_now, _augment_diff(vault, r, paths, is_git),
                         aa_diff, item_now=now, move=move, aa_state=aa_state))
    return rows


def _text_hash(key):
    return key.split("|")[2]


def _plan_decisions(vault, entity, live, state, history, clone, is_git, ctx=None):
    recs = [e for e in live if e.get("item") == entity and e.get("key")]
    now, moved_to, cands = _locate(vault, entity, recs, state, history)
    if now is None:
        if not recs:
            return [_row(entity, "item-missing", candidates=cands)]
        return [_row(entity, "item-missing", r["aa_path"], r, key=r["key"], candidates=cands) for r in recs]
    lines = promote_hash.decision_lines(os.path.join(vault, now))
    item_now = now
    paths = [entity, now] if now != entity else [entity]
    matched, rows, changed = set(), [], []
    renames = source_renames(history)
    for r in recs:
        line = match_decision([l for l in lines if l["key"] not in matched], r, renames)
        if line is None:
            changed.append(r)
            continue
        matched.add(line["key"])
        hash_now = _text_hash(line["key"])
        status, aa_state, aa_diff = _pair_status(r, hash_now, clone, ctx)
        move = {"item": entity, "to": moved_to, "aa_path": r["aa_path"], "key": r["key"]} if moved_to else None
        rows.append(_row(entity, status, r["aa_path"], r, hash_now, _augment_diff(vault, r, paths, is_git),
                         aa_diff, item_now=item_now, key=r["key"], decision=line, move=move,
                         aa_state=aa_state))
    unmatched = [l for l in lines if l["key"] not in matched]
    offered = set()
    for r in changed:
        date = r["key"].split("|", 1)[0]
        same = [l for l in unmatched if l["date"] == date]
        offered |= {l["key"] for l in same}
        move = {"item": entity, "to": moved_to, "aa_path": r["aa_path"], "key": r["key"]} if moved_to else None
        rows.append(_row(entity, "decision-changed", r["aa_path"], r, None,
                         _augment_diff(vault, r, paths, is_git), None, item_now=item_now, key=r["key"],
                         candidates=same, move=move))
    for l in unmatched:
        if l["key"] not in offered:
            rows.append(_row(entity, "new", hash_now=_text_hash(l["key"]), item_now=item_now,
                             key=l["key"], decision=l))
    return rows


def plan(vault, items, aa_clone=None, fetch=False):
    """One row per (item, aa file); see the module docstring. Writes nothing."""
    vault = str(vault)
    clone = str(aa_clone) if aa_clone else None
    if clone:
        if fetch and _git(clone, "fetch", "-q", "origin", "main") is None:
            raise PlanError(f"git fetch origin main failed in {clone}")
        if _git(clone, "rev-parse", "--verify", "-q", REF) is None:
            raise PlanError(f"{clone} has no {REF}: not an aa clone, or never fetched")
    state = ledger.promotion_state(vault)
    live = [e for e in state.values() if e.get("state") != "moved"]
    history = _history(vault)
    is_git = _is_git(vault)
    ctx = {"once_merged": {e.get("id") for e in history
                           if e.get("kind") == "promotion" and e.get("state") == "merged"},
           "open_iids": {e.get("mr_iid") for e in live
                         if e.get("state") == "proposed" and e.get("mr_iid") is not None}}
    if clone and fetch:
        for iid in sorted({e.get("pending_mr_iid") for e in live} & ctx["open_iids"]):
            fetch_mr(clone, iid)
    rows = []
    for raw in items:
        item = _norm(raw)
        if _SPACE.search(item):
            rows.append(_row(item, "item-missing", reason="the path holds whitespace; aa's origin line "
                             "reads a path as \\S+, so rename the item first"))
        elif item.endswith(DECISIONS):
            rows += _plan_decisions(vault, item[:-len(DECISIONS)], live, state, history, clone, is_git, ctx)
        else:
            rows += _plan_file(vault, item, live, state, history, clone, is_git, ctx)
    return rows


def _text(row):
    what = row["item"] + (f" [{row['key']}]" if row.get("key") else "")
    out = f"{row['status']}\t{what} -> {row['aa_path'] or '(destination to propose)'}"
    if row.get("move"):
        m = row["move"]
        out += f"\n\tmove: promote_record.py <vault> move --item {m['item']} --aa-path {m['aa_path']} --to {m['to']}"
        if m.get("key"):
            out += f" --key '{m['key']}'"
    if row.get("reason"):
        out += f"\n\treason: {row['reason']}"
    if row.get("candidates"):
        for c in row["candidates"]:
            out += f"\n\tcandidate: {c['text'] + ' (' + c['date'] + ')' if isinstance(c, dict) else c}"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="promote_plan.py", description=__doc__.strip().splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("items", nargs="+")
    ap.add_argument("--aa", required=True, help="path of the aa clone")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--json", action="store_true")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    try:
        rows = plan(args.vault, args.items, args.aa, fetch=args.fetch)
    except PlanError as e:
        print(f"promote_plan.py: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print(_text(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
