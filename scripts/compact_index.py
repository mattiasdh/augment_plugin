#!/usr/bin/env python3
"""Compact augment_wiki/index.jsonl from augment_wiki/history.jsonl (DREAM phase 4c).

history.jsonl is the append-only ledger: every STORE, PROCESS, MINT, FLAG and
status change appends a line, so an id appears as many times as it has changed.
index.jsonl is the current-state projection: exactly one line per id, its most
recent state. This script rebuilds that projection deterministically, keep the
last occurrence of each id in file order, so the index is never hand-edited
and never drifts from the ledger (CONTRACT §9; the same re-derivation discipline
the hasher follows).

Run markers (`kind` ending in `_run`: process_run, dream_run, mint_run,
digest_run, harvest_run, sweep_run, verify_run) are audit entries in the ledger
only; they are skipped, never projected into the index. An id whose latest entry
carries `retired: true` is dropped from the projection as well, for tooling state
that has finished (see is_retired). Wiki notes carry a
`type` field and no `kind`, source notes carry `kind: "note"`, and the scope
declaration carries `kind: "scope"`, all three are real state and are kept.

Written atomically (temp file + os.replace) so a crash mid-write cannot leave a
truncated index. Run from the vault root.

First it merges augment_wiki/history.pending/: ledger entries the remote
connector wrote, one small file per write, because GitHub cannot append to a
file. They are appended to history.jsonl in file-name order (each name starts
with its timestamp) and the merged files are removed: they are transport, not
records, and every line they carried now stands in the ledger.

Merging is idempotent per file. The name and sha-256 of every pending file folded
in is appended to a sidecar, `augment_wiki/history.jsonl.merged` (and
`augment_wiki/usage.jsonl.merged` for the usage ledger), one `<name> <sha256>` line
each; the sidecars are append-only. A pending file a sync restores later, same name
and same bytes, is removed without being appended again. The sidecars must be
committed and synced together with history.jsonl / usage.jsonl: a clone that lacks
them would merge a restored file a second time.

History is read leniently. A non-blank line of history.jsonl that is not valid JSON
is a torn line: the script prints `history.jsonl:<line number>` for each to stderr,
exits non-zero and does not write the index (the ledger is never rewritten; restore
the line from git). Blank lines are skipped. A line that is not a JSON object, or has
no non-empty string `id`, is reported as `LEGACY-REFUSED <line> <problem>` on stdout
and cannot be compacted; any object with an id is compacted, whatever else it holds.

Usage is the second ledger. augment_wiki/usage.pending/, written by
`usage_log.py` and the connector, is merged the same way into the append-only
augment_wiki/usage.jsonl, and each wiki note's index entry is given a `used`
field, `{"opens", "cites", "last_opened", "last_cited"}`, recomputed from that
ledger on every run and absent when the note was never used. A reader therefore
never writes the index; it drops a file, and this script projects it.
"""
import _cli
import hashlib, json, os, sys, tempfile

ROOT = _cli.vault_arg()
HIST = os.path.join(ROOT, "augment_wiki/history.jsonl")
IDX = os.path.join(ROOT, "augment_wiki/index.jsonl")
PENDING = os.path.join(ROOT, "augment_wiki/history.pending")
USAGE = os.path.join(ROOT, "augment_wiki/usage.jsonl")
USAGE_PENDING = os.path.join(ROOT, "augment_wiki/usage.pending")


def _sha(path):
    with open(path, "rb") as h:
        return hashlib.sha256(h.read()).hexdigest()


def _merged_marks(path):
    """{"<file name> <sha256>"} for the pending files already folded into the target."""
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as h:
        return {l.strip() for l in h if l.strip()}


def merge_pending(pending=PENDING, target=HIST):
    """Append the parked files in `pending` to `target`, then remove them. Returns the line count.

    Idempotent per file: the name and sha-256 of every file folded in is recorded, append-only,
    in `<target>.merged`. A file a sync restores after it was merged (same name, same bytes) is
    removed without being appended again. The target itself is only ever appended to.
    """
    if not os.path.isdir(pending):
        return 0
    marks_path = target + ".merged"
    marks = _merged_marks(marks_path)
    files = sorted(f for f in os.listdir(pending) if f.endswith(".jsonl"))
    lines, new_marks = [], []
    for f in files:
        path = os.path.join(pending, f)
        mark = f"{f} {_sha(path)}"
        if mark in marks:
            continue
        new_marks.append(mark)
        with open(path, encoding="utf-8") as h:
            for line in h:
                if line.strip():
                    json.loads(line)          # a torn file stops the merge before anything is written
                    lines.append(line.rstrip("\n") + "\n")
    if lines:
        gap = False
        if os.path.exists(target):
            with open(target, "rb") as h:
                size = h.seek(0, 2)
                if size:
                    h.seek(-1, 2)
                    gap = h.read(1) != b"\n"
        with open(target, "a", encoding="utf-8", newline="\n") as h:
            if gap:
                h.write("\n")
            h.writelines(lines)
    if new_marks:
        with open(marks_path, "a", encoding="utf-8", newline="\n") as h:
            h.write("".join(m + "\n" for m in new_marks))
    for f in files:
        os.remove(os.path.join(pending, f))
    if not os.listdir(pending):
        os.rmdir(pending)
    return len(lines)


def usage_by_id(path=USAGE):
    """{id: {"opens", "cites", "applies", "last_opened", "last_cited", "last_applied"}} from the usage ledger."""
    out = {}
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        kind, i, at = d.get("kind"), d.get("id"), str(d.get("at", ""))
        if not i or kind not in ("open", "cite", "apply"):
            continue
        u = out.setdefault(i, {})
        n, last = {"open": ("opens", "last_opened"), "cite": ("cites", "last_cited"),
                   "apply": ("applies", "last_applied")}[kind]
        u[n] = u.get(n, 0) + 1
        if at > u.get(last, ""):
            u[last] = at
    return out


def is_run_marker(entry):
    return str(entry.get("kind", "")).endswith("_run")


def is_promotion(entry):
    """A promotion record is read from the ledger (`ledger.promotion_state`), never from the index."""
    return entry.get("kind") == "promotion"


def is_retired(entry):
    """Tooling state whose job is finished, dropped from the projection.

    This is not a deletion and does not touch "never delete" (CONTRACT §9): every
    line the id ever had stays in the ledger, and only the current-state projection
    stops carrying it, which is the whole point of splitting the two. It exists for
    state that is real while a pass is running and duplicated bookkeeping once it
    is not, the RESTYLE queue being the case: mid-pass it is the only record of
    which notes are rebuilt, and closed it says nothing history does not already
    hold in the per-note lines and the `restyle_run` markers.
    """
    return entry.get("retired") is True


def main():
    merged = merge_pending()
    if merged:
        print(f"merged {merged} pending ledger line(s) from the connector into history.jsonl")
    used_merged = merge_pending(USAGE_PENDING, USAGE)
    if used_merged:
        print(f"merged {used_merged} usage line(s) into usage.jsonl")
    usage = usage_by_id()
    latest = {}          # id -> most recent entry
    order = []           # first-seen order of ids, for a stable index
    seen = set()
    kept = skipped = 0
    torn = []
    with open(HIST, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue                      # blank lines are legitimate, never torn
            try:
                entry = json.loads(line)
            except ValueError as e:
                torn.append(f"history.jsonl:{n}: not valid JSON ({e})")
                continue
            i = entry.get("id") if isinstance(entry, dict) else None
            if not isinstance(i, str) or not i:
                what = "not a JSON object" if not isinstance(entry, dict) else "no non-empty string id"
                print(f"LEGACY-REFUSED {n} {what}")
                continue                      # no id: it cannot be compacted
            if is_run_marker(entry) or is_promotion(entry):
                skipped += 1
                continue
            if i not in seen:
                seen.add(i); order.append(i)
            latest[i] = entry
            kept += 1
    if torn:
        for t in torn:
            print(t, file=sys.stderr)
        print(f"{len(torn)} torn line(s) in history.jsonl; the index was not written. Repair the "
              "line(s) named above (the ledger is append-only: restore it from git, do not rewrite it).",
              file=sys.stderr)
        sys.exit(1)

    retired = {i for i, e in latest.items() if is_retired(e)}
    order = [i for i in order if i not in retired]

    tmp_fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(IDX) or ".", suffix=".tmp")
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as out:
            for i in order:
                e = dict(latest[i])
                e.pop("used", None)          # usage is projected here only, never carried from a ledger line
                if i in usage and i.startswith("augment_wiki/"):
                    e["used"] = usage[i]
                out.write(json.dumps(e, ensure_ascii=False) + "\n")
        os.replace(tmp_path, IDX)
    except BaseException:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    print(f"compacted index: {len(order)} entries "
          f"({kept} ledger lines folded, {skipped} run-markers and promotion lines skipped, "
          f"{len(retired)} retired)")


if __name__ == "__main__":
    main()
