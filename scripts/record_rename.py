#!/usr/bin/env python3
"""Record source renames, deletions and restores, with every citation they touch.

Most moves, renames and deletions happen in Obsidian, outside Claude, so the nightly
cycle is where they are first seen and recorded. This is the one command that records
them; nothing hand-writes these ledger lines.

**A rename** (`OLD => NEW`) appends, through `ledger.py`, in one all-or-nothing write:
the old entry `renamed` with `renamed_to` and the date; the new entry with the old kind,
processed date and produced list, and the old hash (an excluded source keeps its status and
`declared` date, and has no citing notes; renaming a deleted entry, the sweep correcting a
nightly deletion, makes the new one `processed`); and every citing wiki note's entry
(the union of the index's `compiled_from` citations and the source's `produced`) with
`compiled_from` repointed, keeping the hash it was compiled from. Where the basename
changed, the citation text in each citing note is rewritten too, in three places only:
the frontmatter `sources:` entry, `Source: [[...]]` lines under `## Links`, and wikilinks
in `## Decisions`. Exact targets only: `[[old|L]]` and `[[old#H]]` keep their label and
heading, `[[old-other]]` is left alone, an occurrence Obsidian already updated is skipped,
and line endings and a BOM are kept. Each citing note's ledger line carries the rewrite as
`rewrote: {"from": <old basename>, "to": <new basename>, "count": <n>}` (per write, never
carried) and names it in its note; the line is written before the note file.
A file whose content changed in the move is refused unless `--edited` (or `--from-detect`
recognising it): then the new hash is recorded and the citing notes are marked `#stale`
with a `stale_reason` naming the rename, for the cycle's rebuild phase.

**A deletion** (`--deleted OLD`, a processed or excluded source) records the entry `deleted` with the date, and the choice
for its citing notes: `--keep` (default; the nightly path) keeps the citation as a record
of what was read, adding OLD to the note's `keep_citation` list, which accumulates and is
carried from line to line; `--rebuild` marks them `#stale` to be rebuilt without it;
`--supersede` flags them (`#flagged`, a `flag_log` entry naming the source) for the
person to supersede. A file still on disk is refused.

**A restore** (`--restore PATH`) re-activates a deleted path that is back on disk: a
fresh `processed` entry carrying the recorded hash (so changed content shows as drift at
the next detect), and the keep mark for PATH dropped from every citing note.

**The nightly path** (`--from-detect`) reads `detect_changes.scan`. With `--auto --run ID`
it records every exact rename, every edited rename git shows as a move, every move across
scope folders (no candidate under the scope path, one unindexed exact-hash match vault-wide,
git showing the move, the new path in a folder config declares in scope), and every missing
source with no exact-hash candidate anywhere in the vault as a deletion with keep; each line
carries `auto: true` and the run id, for `undo_run.py` and the sweep's audit. Ambiguous
renames (several candidates), edited renames without git evidence, a vault-wide match git
does not show or that lies out of scope, sources the edited-rename check could not examine
(shallow clone) and reappeared paths are listed `NOT RECORDED` and never written; a listed
single match names the `record_rename.py` command that records it. Without `--auto` it writes nothing and prints `WOULD RECORD` lines. A deletion
is exceptional when a declared folder or subfolder (one that held two or more sources,
or a declared rule path) is left with no source, when 5 or more sources are deleted in
the run, or when a deleted source is cited; it is still recorded, and the signal names
the deleting commit and the `git restore --source=<commit>^ --worktree -- <paths>` line
that brings the files back into the working tree, never the index (`signal_lines`).

**Reversal is done by recording the reverse**, never by editing the ledger: undo a rename
with `mkdir -p` and `mv NEW OLD` and `record_rename.py <vault> NEW '=>' OLD` (which repoints
the citing notes and rewrites their citation text back), a deletion with `git restore
--source=<commit>^ --worktree -- OLD` and `--restore OLD`, a restore with `rm OLD` and
`--deleted OLD`. None of these stages anything; `verify_close.py` stages the moved, restored
or deleted files the ledger records. `undo_run.py <vault> <run>` prints those commands for a
night's writes.

Idempotent: a rename, deletion or restore already recorded is reported `already
recorded` and nothing is written. After any write the command runs compaction,
`sync_source_state.sync` and conformance, and prints their results (`--no-post` skips
them). Paths are compared and written in Unicode NFC. Freshness is the caller's job.

    python3 record_rename.py <vault> 'OLD' '=>' 'NEW' [--edited] [--auto --run ID]
    python3 record_rename.py <vault> 'OLD => NEW' [--edited]
    python3 record_rename.py <vault> --deleted OLD [--keep|--rebuild|--supersede]
    python3 record_rename.py <vault> --restore PATH
    python3 record_rename.py <vault> --repoint OLD [--auto --run ID]
    python3 record_rename.py <vault> --from-detect [--auto --run ID]

Quote the arrow: an unquoted `=>` is read by the shell as `=` and a redirection that
empties NEW; the script refuses a bare `=` and says so. Exit 0 when everything asked was
recorded or already was, 1 when something was refused (nothing written for it), 2 on a
usage error.

Importable: `find_citing(index, source_id)`, `rewrite_citations(note_path, old_base,
new_base)`, `rewrite_text(text, old_base, new_base)`, `exceptional(deleted_ids, index,
config)`, `signal_lines(reasons, commit, paths)`, `restore_command(commit, paths)`,
`record_pair`, `record_deletion`,
`record_restore`, `record_repoint`, `from_detect`.
"""
import _cli
import datetime, os, re, shlex, subprocess, sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
import detect_changes as dc
from detect_changes import nfc, resolve, RETIRED
from hash_source import content_hash
from _gen_util import load_config

HERE = os.path.dirname(os.path.abspath(__file__))
BULK = 5                 # deletions in one run that make it exceptional
CHOICES = ("keep", "rebuild", "supersede")


class Refused(Exception):
    """A request refused before anything was written."""


def today():
    return datetime.date.today().isoformat()


def clean(path):
    """A path argument as an id: NFC, slash-separated, without a leading `./`."""
    p = nfc(path.strip()).replace(os.sep, "/")
    return p[2:] if p.startswith("./") else p


def base(id_):
    """The wikilink target a source id is cited by: its basename without `.md`."""
    b = id_.rsplit("/", 1)[-1]
    return b[:-3] if b.endswith(".md") else b


def current_state(vault):
    """{NFC id: last entry}, from the index, history and history.pending/, later wins."""
    paths = [os.path.join(vault, ledger.INDEX), os.path.join(vault, ledger.HISTORY)]
    pending = os.path.join(vault, ledger.PENDING)
    if os.path.isdir(pending):
        paths += [os.path.join(pending, f) for f in sorted(os.listdir(pending)) if f.endswith(".jsonl")]
    out = {}
    for p in paths:
        for _, e in ledger._jsonl(p):
            if isinstance(e, dict) and isinstance(e.get("id"), str):
                out[nfc(e["id"])] = e
    return out


def find_citing(index, source_id):
    """Sorted wiki ids citing a source: `compiled_from` citations plus the source's `produced`."""
    sid = nfc(source_id)
    out = set()
    for k, e in index.items():
        k = nfc(k)
        if k == sid:
            out.update(nfc(p) for p in e.get("produced") or [] if isinstance(p, str))
        elif k.startswith("augment_wiki/"):
            for c in e.get("compiled_from") or []:
                if isinstance(c, dict) and nfc(str(c.get("source", ""))) == sid:
                    out.add(k)
    return sorted(p for p in out if p.startswith("augment_wiki/"))


# ---- citation text ----

LINK = re.compile(r"\[\[([^\]|#]*)((?:#[^\]|]*)?)((?:\|[^\]]*)?)\]\]")
QUOTED = re.compile(r'"[^"]*"|\'[^\']*\'')


def _swap(line, old, new):
    """(line, n): wikilinks whose target is exactly `old` pointed at `new`, label and heading kept."""
    n = [0]

    def rep(m):
        if nfc(m.group(1).strip()) != nfc(old):
            return m.group(0)
        n[0] += 1
        return f"[[{new}{m.group(2)}{m.group(3)}]]"
    return LINK.sub(rep, line), n[0]


def _target(item):
    m = LINK.search(item)
    return nfc(m.group(1).strip()) if m else item


def _dedupe_flow(line):
    """A flow-list `sources:` line with a repeated link target dropped, else unchanged."""
    body = line.rstrip("\r\n")
    eol = line[len(body):]
    m = re.fullmatch(r"(sources:\s*\[)(.*)(\]\s*)", body)
    if not m or not re.fullmatch(r"[\s,]*", QUOTED.sub("", m.group(2))):
        return line
    items, seen = [], set()
    for it in QUOTED.findall(m.group(2)):
        if _target(it) not in seen:
            seen.add(_target(it))
            items.append(it)
    if len(items) == len(QUOTED.findall(m.group(2))):
        return line
    return m.group(1) + ", ".join(items) + m.group(3) + eol


def rewrite_text(text, old_base, new_base):
    """(text, n): the citation text of one note pointed from `old_base` to `new_base`.

    Edits only the frontmatter `sources:` value (flow or block list; a duplicate the
    rewrite creates is dropped), `Source:` lines under `## Links`, and wikilinks under
    `## Decisions`. Everything else, line endings included, is kept byte for byte."""
    lines = text.splitlines(keepends=True)
    total = 0
    i = 0
    if lines and lines[0].rstrip("\r\n") == "---":
        end = next((j for j in range(1, len(lines)) if lines[j].rstrip("\r\n") == "---"), None)
        if end is not None:
            for j in range(1, end):
                if not lines[j].startswith("sources:"):
                    continue
                if lines[j][len("sources:"):].strip():
                    lines[j], n = _swap(lines[j], old_base, new_base)
                    if n:
                        lines[j] = _dedupe_flow(lines[j])
                    total += n
                else:
                    k, seen, drop = j + 1, set(), []
                    while k < end and re.match(r"\s+-", lines[k]):
                        lines[k], n = _swap(lines[k], old_base, new_base)
                        total += n
                        if _target(lines[k]) in seen and n:
                            drop.append(k)
                        seen.add(_target(lines[k]))
                        k += 1
                    for k in reversed(drop):
                        del lines[k]
                        end -= 1
                break
            i = end + 1
    section = None
    for j in range(i, len(lines)):
        m = re.match(r"(#{1,2})\s+(.*?)\s*$", lines[j])
        if m:
            section = m.group(2) if m.group(1) == "##" else None
            continue
        if (section == "Links" and re.match(r"\s*Source:", lines[j])) or section == "Decisions":
            lines[j], n = _swap(lines[j], old_base, new_base)
            total += n
    return "".join(lines), total


def _rewrite_bytes(raw, old_base, new_base):
    bom = raw.startswith(b"\xef\xbb\xbf")
    text, n = rewrite_text(raw[3 if bom else 0:].decode("utf-8"), old_base, new_base)
    return (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"), n


def rewrite_citations(note_path, old_base, new_base):
    """Rewrite one note's citation text in place (see `rewrite_text`); occurrences changed."""
    with open(note_path, "rb") as f:
        raw = f.read()
    out, n = _rewrite_bytes(raw, old_base, new_base)
    if n and out != raw:
        with open(note_path, "wb") as f:
            f.write(out)
    return n


def set_status_bytes(raw, status):
    """The note's bytes with its frontmatter `status:` line set to `status`: the one line
    changes (quote style and line ending kept), or is inserted after `type:`/`kind:` when
    absent. A note with no frontmatter is returned unchanged."""
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    lines = raw[len(bom):].decode("utf-8").splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        return raw
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r\n") == "---"), None)
    if end is None:
        return raw
    eol = "\r\n" if lines[0].endswith("\r\n") else "\n"
    for i in range(1, end):
        m = re.match(r"status:(\s*)(?:(['\"])[^'\"]*\2|\S*)(.*?)(\r?\n?)$", lines[i])
        if m:
            q = m.group(2) or ""
            lines[i] = f"status:{m.group(1) or ' '}{q}{status}{q}{m.group(3)}{m.group(4)}"
            break
    else:
        at = max([i for i in range(1, end) if re.match(r"(type|kind):", lines[i])] or [0]) + 1
        lines.insert(at, f'status: "{status}"{eol}')
    return bom + "".join(lines).encode("utf-8")


def stage_status(vault, files, w, status):
    """Add the note's frontmatter status write to `files` (folding into a staged rewrite)."""
    path = os.path.join(vault, w)
    staged = next((i for i, (p, _) in enumerate(files) if p == path), None)
    if staged is None and not os.path.exists(path):
        return
    if staged is None:
        with open(path, "rb") as f:
            files.append((path, set_status_bytes(f.read(), status)))
    else:
        files[staged] = (path, set_status_bytes(files[staged][1], status))


# ---- recording ----

def _mark(entry, auto, run):
    if auto:
        entry["auto"] = True
    if run:
        entry["run"] = run
    return entry


def _source(state, sid):
    e = state.get(sid)
    if e is None or sid.startswith("augment_wiki/"):
        raise Refused(f"{sid} has no source entry in the ledger")
    return e


def _citing(vault, state, sid):
    """Citing wiki ids that exist (an entry or a file), and those skipped."""
    ids = find_citing(state, sid)
    live = [w for w in ids if w in state or os.path.exists(os.path.join(vault, w))]
    return live, [w for w in ids if w not in live]


CARRY = ("kind", "hash", "processed", "produced", "declared")


def _carry(o, id_, status, note, **extra):
    """A source line for `id_` carrying what `o` had (kind, hash, processed, produced or,
    for an excluded source, declared), with the given status, note and extra keys."""
    e = {"id": id_}
    for k in CARRY:
        if k in o:
            e[k] = list(o[k]) if k == "produced" else o[k]
    e.update(status=status, note=note, **extra)
    return e


def _write(vault, entries, files):
    """Append the entries (all or nothing), then write the note files."""
    ledger.append(vault, entries)
    for path, data in files:
        with open(path, "wb") as f:
            f.write(data)


def record_pair(vault, old, new, edited=False, auto=False, run=None):
    """Record one rename; returns the lines to print. Raises Refused, ledger.LedgerError."""
    old, new = clean(old), clean(new)
    state = current_state(vault)
    o = _source(state, old)
    ne = state.get(new)
    if o.get("status") == "renamed":
        if nfc(str(o.get("renamed_to", ""))) == new and ne and ne.get("status") not in RETIRED:
            return [f"already recorded: {old} => {new}"]
        raise Refused(f"{old} is already recorded as renamed to {o.get('renamed_to')}")
    if o.get("status") not in ("processed", "excluded", "deleted"):
        raise Refused(f"{old} has status {o.get('status')!r}; only a processed, excluded or deleted "
                      "source is renamed")
    if resolve(vault, old):
        raise Refused(f"{old} still exists on disk; a rename leaves no file at the old path")
    np = resolve(vault, new)
    if not np:
        raise Refused(f"{new} is not on disk")
    if ne and ne.get("status") not in RETIRED:
        raise Refused(f"{new} is already a live source in the ledger")
    h = content_hash(np)
    changed = bool(o.get("hash")) and h != o.get("hash")      # an unhashed excluded source cannot be compared
    if changed and not edited:
        raise Refused(f"{new} hashes {h}, not the recorded {o.get('hash')}: its content changed in the "
                      "move; pass --edited to record the new hash and mark the citing notes #stale")
    d = today()
    label = "RENAME (edited)" if changed else "RENAME"
    old_e = _carry(o, old, "renamed", f"renamed to {new} ({d}, record_rename.py)", renamed_to=new, renamed=d)
    new_e = _carry(o, new, "processed" if o.get("status") == "deleted" else o.get("status"),
                   f"renamed from {old} ({d}, record_rename.py)"
                   + (f"; edited in the move, hash {o.get('hash')} -> {h}" if changed else ""))
    new_e["hash"] = h
    entries = [_mark(old_e, auto, run), _mark(new_e, auto, run)]
    files, out = [], [f"RECORDED  {label}  {old} => {new}"]
    ob, nb = base(old), base(new)
    citing, skipped = _citing(vault, state, old)
    for w in citing:
        cur = ledger.current_entry(vault, w) or {}
        cf = [dict(c, source=new) if isinstance(c, dict) and nfc(str(c.get("source", ""))) == old else c
              for c in cur.get("compiled_from") or []]
        n, path = 0, os.path.join(vault, w)
        if ob != nb and os.path.exists(path):
            with open(path, "rb") as f:
                raw = f.read()
            data, n = _rewrite_bytes(raw, ob, nb)
            if n:
                files.append((path, data))
        keep = [k for k in cur.get("keep_citation") or [] if nfc(k) != old]
        over = {"compiled_from": cf, "keep_citation": keep or None}
        if changed:
            over.update(status="#stale", stale_reason=f"source renamed and edited {d}: {old} => {new}, "
                                                      f"hash {o.get('hash')} -> {h}. Rebuild queued.")
        note = f"citation repointed: {old} => {new}" + (
            f"; {n} citation occurrence(s) rewritten in the note text" if n else "")
        over["rewrote"] = {"from": ob, "to": nb, "count": n}
        entries.append(ledger.wiki_entry(vault, w, note, auto, run, **over))
        if changed:
            stage_status(vault, files, w, "#stale")
        out.append(f"  repointed {w} (text: {n})" + ("  marked #stale" if changed else ""))
    out += [f"  skipped {w}: cited, but no ledger entry and no file" for w in skipped]
    _write(vault, entries, files)
    return out


def record_deletion(vault, old, choice="keep", auto=False, run=None):
    """Record one deletion with the choice for its citing notes; returns the lines to print."""
    if choice not in CHOICES:
        raise Refused(f"unknown choice {choice!r}; one of {CHOICES}")
    old = clean(old)
    state = current_state(vault)
    o = _source(state, old)
    if o.get("status") == "deleted":
        return _apply_choice(vault, state, old, choice, auto, run)
    if o.get("status") == "renamed":
        raise Refused(f"{old} is recorded as renamed to {o.get('renamed_to')}, not deleted")
    if o.get("status") not in ("processed", "excluded"):
        raise Refused(f"{old} has status {o.get('status')!r}; only a processed or excluded source "
                      "is recorded deleted")
    if resolve(vault, old):
        raise Refused(f"{old} still exists on disk")
    d = today()
    e = _carry(o, old, "deleted", f"deleted ({d}); citing notes: {choice}", deleted=d)
    entries = [_mark(e, auto, run)]
    citing, skipped = _citing(vault, state, old)
    out = [f"RECORDED  DELETED  {old}  ({choice}: {len(citing)} citing note(s))"]
    files = []
    for w in citing:
        entries.append(_choice_entry(vault, w, old, choice, auto, run, d))
        _stage_choice(vault, files, w, choice)
        out.append(f"  {choice} {w}")
    out += [f"  skipped {w}: cited, but no ledger entry and no file" for w in skipped]
    _write(vault, entries, files)
    return out


def _choice_entry(vault, w, old, choice, auto, run, d):
    """The citing note's ledger line carrying the deletion choice for `old`."""
    cur = ledger.current_entry(vault, w) or {}
    if choice == "keep":
        over = {"keep_citation": sorted({nfc(k) for k in cur.get("keep_citation") or []} | {old})}
        note = f"source {old} deleted; citation kept as a record of what was read"
    elif choice == "rebuild":
        over = {"status": "#stale", "stale_reason": f"source deleted {d}: {old}; rebuild without it."}
        note = f"source {old} deleted; marked #stale to rebuild without it"
    else:
        log = list(cur.get("flag_log") or []) + [{"date": d, "fault": "source-deleted", "source": old,
                                                  "action": "supersede"}]
        over = {"status": "#flagged", "flags": int(cur.get("flags") or 0) + 1, "flag_log": log}
        note = f"source {old} deleted; flagged for supersession"
    return ledger.wiki_entry(vault, w, note, auto, run, **over)


def _stage_choice(vault, files, w, choice):
    if choice in ("rebuild", "supersede"):
        stage_status(vault, files, w, "#stale" if choice == "rebuild" else "#flagged")


def _lacks_choice(cur, old, choice):
    if choice == "keep":
        return old not in {nfc(k) for k in cur.get("keep_citation") or []}
    if choice == "rebuild":
        return not (cur.get("status") == "#stale" and old in str(cur.get("stale_reason", "")))
    return not any(isinstance(f, dict) and f.get("source") == old and f.get("fault") == "source-deleted"
                   for f in cur.get("flag_log") or [])


def _apply_choice(vault, state, old, choice, auto, run):
    """The choice for a deletion already recorded: applied to the citing notes that lack it."""
    d = today()
    citing, _ = _citing(vault, state, old)
    todo = [w for w in citing if _lacks_choice(ledger.current_entry(vault, w) or {}, old, choice)]
    if not todo:
        return [f"already recorded: {old} deleted"]
    out = [f"RECORDED  DELETED  {old}  (already deleted; {choice} applied to {len(todo)} citing note(s))"]
    entries, files = [], []
    for w in todo:
        entries.append(_choice_entry(vault, w, old, choice, auto, run, d))
        _stage_choice(vault, files, w, choice)
        out.append(f"  {choice} {w}")
    _write(vault, entries, files)
    return out


def live_target(state, old):
    """Follow `renamed_to` from a renamed source to its live entry; Refused on a cycle or dead end."""
    seen, cur, chain = {old}, state.get(old), [old]
    while cur is not None and cur.get("status") == "renamed":
        nxt = nfc(str(cur.get("renamed_to", "")))
        if not nxt or nxt in seen:
            raise Refused(f"rename chain from {old} loops or has no target ({' => '.join(chain)})")
        seen.add(nxt)
        chain.append(nxt)
        cur = state.get(nxt)
    if cur is None or cur.get("status") in RETIRED:
        raise Refused(f"rename chain from {old} dead-ends at {chain[-1]}, which is "
                      f"{'not in the ledger' if cur is None else cur.get('status')}")
    return chain[-1], chain[:-1]


def record_repoint(vault, old, auto=False, run=None):
    """Repoint the notes still citing a renamed source to its live path; the lines to print."""
    old = clean(old)
    state = current_state(vault)
    o = _source(state, old)
    if o.get("status") != "renamed":
        raise Refused(f"{old} has status {o.get('status')!r}; --repoint is for a source recorded renamed")
    live, hops = live_target(state, old)
    le = state[live]
    d = today()
    entries, files, out = [], [], []
    lb = base(live)
    for w in find_citing(state, old):
        if not (w in state or os.path.exists(os.path.join(vault, w))):
            continue
        cur = ledger.current_entry(vault, w) or {}
        cited = [c for c in cur.get("compiled_from") or []
                 if isinstance(c, dict) and nfc(str(c.get("source", ""))) in hops]
        n, path = 0, os.path.join(vault, w)
        if os.path.exists(path):
            with open(path, "rb") as f:
                data = f.read()
            for h in hops:
                if base(h) != lb:
                    data, k = _rewrite_bytes(data, base(h), lb)
                    n += k
            if n:
                files.append((path, data))
        if not cited and not n:
            continue
        changed = any(c.get("hash") and le.get("hash") and c.get("hash") != le.get("hash") for c in cited)
        cf, seen = [], set()
        for c in cur.get("compiled_from") or []:
            if isinstance(c, dict) and nfc(str(c.get("source", ""))) in hops:
                c = dict(c, source=live, **({"hash": le["hash"]} if le.get("hash") else {}))
            key = c.get("source") if isinstance(c, dict) else c
            if key in seen:
                continue
            seen.add(key)
            cf.append(c)
        keep = [k for k in cur.get("keep_citation") or [] if nfc(k) not in hops]
        over = {"compiled_from": cf, "keep_citation": keep or None,
                "rewrote": {"from": base(old), "to": lb, "count": n}}
        if changed:
            over.update(status="#stale", stale_reason=f"citation repointed {old} => {live} {d}, hash "
                                                      "differs from the one compiled from. Rebuild queued.")
        note = f"citation repointed: {old} => {live}" + (f"; {n} citation occurrence(s) rewritten" if n else "")
        entries.append(ledger.wiki_entry(vault, w, note, auto, run, **over))
        if changed:
            stage_status(vault, files, w, "#stale")
        out.append(f"  repointed {w} (text: {n})" + ("  marked #stale" if changed else ""))
    if not entries:
        return [f"nothing to repoint: no note still cites {old}"]
    _write(vault, entries, files)
    return [f"RECORDED  REPOINT  {old} => {live}"] + out


def record_restore(vault, path, auto=False, run=None):
    """Re-activate a deleted path that is back on disk; returns the lines to print."""
    path = clean(path)
    state = current_state(vault)
    o = _source(state, path)
    if o.get("status") == "processed":
        return [f"already recorded: {path} is a live source"]
    if o.get("status") == "renamed":
        raise Refused(f"{path} is recorded as renamed to {o.get('renamed_to')}; record a move back "
                      f"with record_rename.py <vault> 'NEW' '=>' '{path}'")
    if o.get("status") != "deleted":
        raise Refused(f"{path} has status {o.get('status')!r}; only a deleted source is restored")
    fp = resolve(vault, path)
    if not fp:
        raise Refused(f"{path} is not on disk; restore the file first (see the deletion signal)")
    d = today()
    was_excluded = "declared" in o and "processed" not in o
    e = _carry(o, path, "excluded" if was_excluded else "processed",
               f"restored ({d}): the deleted path is back on disk")
    entries = [_mark(e, auto, run)]
    out = [f"RECORDED  RESTORED  {path}"]
    if o.get("hash") and content_hash(fp) != o.get("hash"):
        out.append("  its content differs from the recorded hash; the next detect reports it as drift")
    for w in find_citing(state, path):
        cur = ledger.current_entry(vault, w)
        keep = [k for k in (cur or {}).get("keep_citation") or [] if nfc(k) != path]
        if cur and len(keep) != len(cur.get("keep_citation") or []):
            entries.append(ledger.wiki_entry(vault, w, f"source {path} restored; keep mark dropped",
                                             auto, run, keep_citation=keep or None))
            out.append(f"  keep mark dropped from {w}")
    _write(vault, entries, [])
    return out


# ---- exceptional deletions ----

def exceptional(deleted_ids, index, config):
    """Why a run's deletions are exceptional, as sentences; [] when they are not.

    A declared folder or subfolder left with no source (one that held two or more, or a
    declared rule path), 5 or more deletions, or a deleted source that wiki notes cite.
    `index` is the state before the deletions are recorded, or after: the deleted ids
    count as gone either way."""
    dels = sorted({nfc(i) for i in deleted_ids})
    if not dels:
        return []
    reasons = []
    if len(dels) >= BULK:
        reasons.append(f"{len(dels)} sources deleted in one run ({BULK} or more)")
    sources = {nfc(k): e for k, e in index.items() if not nfc(k).startswith("augment_wiki/")
               and isinstance(e, dict) and e.get("hash")}
    live = [k for k, e in sources.items() if e.get("status") not in RETIRED and k not in dels]
    held = live + dels
    rules = {nfc(str(r.get("path", ""))) for r in ((config or {}).get("scope") or {}).get("rules", [])}
    folders = set()
    for d in dels:
        top, parts = dc.scope_root(d, config), d.split("/")[:-1]
        for k in range(len(parts), 0, -1):
            f = "/".join(parts[:k])
            if not (f == top or f.startswith(top + "/")):
                break
            folders.add(f)
    emptied = [f for f in sorted(folders) if not any(x.startswith(f + "/") for x in live)
               and (f in rules or sum(1 for x in held if x.startswith(f + "/")) >= 2)]
    for f in emptied:
        if not any(f.startswith(g + "/") for g in emptied):
            n = sum(1 for x in dels if x.startswith(f + "/"))
            reasons.append(f"folder {f} has no remaining source ({n} deleted)")
    for d in dels:
        c = find_citing(index, d)
        if c:
            reasons.append(f"{d} is cited by {len(c)} wiki note(s): {', '.join(c)}")
    return reasons


def restore_command(commit, paths):
    """The line that brings deleted files back into the working tree only, never the index:
    from the deleting commit's parent, or from HEAD while the deletion is uncommitted. Nothing is
    staged, so the sweep's close (which refuses a pre-staged index) commits the restored files."""
    qp = " ".join(shlex.quote(p) for p in paths)
    return f"git restore --source={commit + '^' if commit else 'HEAD'} --worktree -- {qp}"


def signal_lines(reasons, commit, paths):
    """The exceptional-deletion signal: each reason, the deleting commit, the restore line.

    `commit` None means the deletion is not committed yet, so HEAD still holds the files.
    With no reasons, only the commit and restore lines (a second commit's group)."""
    lines = [f"EXCEPTIONAL DELETION  {r}" for r in reasons]
    lines += [f"  deleted in commit {commit}" if commit else "  deletion not committed yet",
              f"  restore: {restore_command(commit, paths)}"]
    return lines + ["  then record_rename.py <vault> --restore PATH for each restored path"]


def deleting_commit(vault, path):
    """The short hash of the commit that deleted `path`, or None."""
    code, out = dc._git(vault, "log", "--diff-filter=D", "-1", "--format=%h", "--", path)
    return out.strip() or None if code == 0 else None


# ---- the nightly path ----

def from_detect(vault, auto=False, run=None):
    """(lines, failures): record (with `auto`) or list what detect_changes found."""
    findings, _ = dc.scan(vault)
    state0 = current_state(vault)
    out, failures, deletions = [], 0, []
    verb = "RECORDED" if auto else "WOULD RECORD"

    def attempt(fn, *args):
        nonlocal failures
        try:
            return fn(vault, *args, auto=auto, run=run)
        except (Refused, ledger.LedgerError) as err:
            failures += 1
            return [f"REFUSED  {args[0]}: {err}"]

    rr = f"record_rename.py {shlex.quote(os.path.abspath(vault))}"

    def by_hand(old, new):
        return f"if it is the same file: {rr} {shlex.quote(old)} '=>' {shlex.quote(new)}"

    for f in findings:
        t = f["type"]
        if t == "rename" and f.get("cross") and not (f["git"] and f["in_scope"]):
            why = "moved out of scope" if f["git"] else "moved outside its scope path, no git evidence"
            out.append(f"NOT RECORDED  {why}  {f['old']} => {f['new']}  ({by_hand(f['old'], f['new'])})")
        elif t == "rename" and (not f["edited"] or f["git"]):
            label = "RENAME (edited)" if f["edited"] else "RENAME"
            out += (attempt(record_pair, f["old"], f["new"], f["edited"]) if auto
                    else [f"{verb}  {label}  {f['old']} => {f['new']}"])
        elif t == "rename":
            out.append(f"NOT RECORDED  edited, no git evidence  {f['old']} => {f['new']}  "
                       f"({by_hand(f['old'], f['new'])} --edited)")
        elif t == "missing" and f["candidates"]:
            out.append(f"NOT RECORDED  ambiguous{', outside its scope path' if f.get('cross') else ''}  "
                       f"{f['old']}  candidates: {'; '.join(f['candidates'])}")
        elif t == "missing" and not f["checked"]:
            out.append(f"NOT RECORDED  unchecked  {f['old']}  (the edited-rename check was unavailable)")
        elif t == "missing":
            deletions.append(f["old"])
            out += (attempt(record_deletion, f["old"], "keep") if auto
                    else [f"{verb}  DELETED  {f['old']}  (keep)"])
        elif t == "reappeared":
            out.append(f"NOT RECORDED  reappeared  {f['old']}  (was {f['status']}; "
                       "record_rename.py <vault> --restore PATH re-activates it)")
        elif t == "notice":
            out.append(f"NOTICE  {f['text']}")
    reasons = exceptional(deletions, state0, load_config(vault))
    if reasons:
        groups = {}
        for p in deletions:
            groups.setdefault(deleting_commit(vault, p), []).append(p)
        for n, (c, paths) in enumerate(groups.items()):
            out += signal_lines(reasons if n == 0 else [], c, paths)
        if auto:
            out += queue_signal(vault, reasons, groups, run)
    return out, failures


def queue_signal(vault, reasons, groups, run=None):
    """Queue the exceptional-deletion signal as one `Q` item (`verify_queue.py add`); the lines to print.

    The text names the reasons and the run, the ask gives the restore line of each deleting
    commit. A queue that cannot be written is reported, never fatal: the signal has
    already been printed."""
    from _gen_util import load_queue
    restore = "; ".join(restore_command(c, paths) for c, paths in groups.items())
    text = "Exceptional deletion recorded" + (f" by {run}" if run else "") + ": " + "; ".join(reasons)
    ask = (f"Keep the deletion, or restore the files ({restore}) and run record_rename.py <vault> "
           "--restore PATH for each restored path.")
    q = load_queue()
    try:
        return [f"  queued as {q.add_item(vault, 'Q', text, ask)}"]
    except (OSError, ValueError, q.QueueError) as err:
        return [f"  not queued: {err}"]


def post(vault):
    """Compaction, source state and conformance after a write; the lines to print."""
    import sync_source_state
    out = []
    r = subprocess.run([sys.executable, os.path.join(HERE, "compact_index.py"), vault],
                       capture_output=True, text=True)
    out += [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]
    if r.returncode != 0:
        return out + ["compaction failed: source state and conformance not run"]
    w, u = sync_source_state.sync(vault)
    out.append(f"state: {w} written, {u} unchanged")
    out += [f"  REFUSED, write would move the content hash: {i}" for i in sync_source_state.sync.refused]
    r = subprocess.run([sys.executable, os.path.join(HERE, "conformance.py"), vault],
                       capture_output=True, text=True)
    lines = r.stdout.splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith("CONFORMANCE")), len(lines))
    return out + (lines[start:] or [f"conformance exited {r.returncode}: {r.stderr.strip()[-300:]}"])


def usage(msg):
    print(f"record_rename.py: {msg}. Try --help.", file=sys.stderr)
    sys.exit(2)


def main():
    args = sys.argv[1:]
    if not args or args[0].startswith("-"):
        usage("the first argument is the vault path")
    vault, rest = args[0], args[1:]
    opts = {"edited": False, "auto": False, "from-detect": False, "no-post": False}
    choice, run, deleted, restore, repoint, pos = None, None, None, None, None, []
    i = 0
    while i < len(rest):
        a = rest[i]
        if a.startswith("--") and a[2:] in opts:
            opts[a[2:]] = True
        elif a in ("--keep", "--rebuild", "--supersede"):
            if choice and choice != a[2:]:
                usage("give one of --keep, --rebuild, --supersede")
            choice = a[2:]
        elif a in ("--run", "--deleted", "--restore", "--repoint"):
            if i + 1 >= len(rest):
                usage(f"{a} needs a value")
            i += 1
            if a == "--run":
                run = rest[i]
            elif a == "--deleted":
                deleted = rest[i]
            elif a == "--restore":
                restore = rest[i]
            else:
                repoint = rest[i]
        elif a.startswith("--"):
            usage(f"unknown option {a!r}")
        else:
            pos.append(a)
        i += 1
    if "=" in pos or (pos and pos[-1].endswith(" =")):
        usage("the arrow reached the script as '=': the shell read an unquoted '=>' as '=' and a "
              "redirection, which has emptied the NEW file. Restore it (git checkout -- NEW) and quote "
              "the arrow: 'OLD' '=>' 'NEW'")
    if opts["auto"] and not run:
        usage("--auto needs --run ID, the run its lines are grouped under")
    if len(pos) == 1 and " => " in pos[0]:
        pos = [pos[0].split(" => ", 1)[0], "=>", pos[0].split(" => ", 1)[1]]
    modes = [bool(pos), deleted is not None, restore is not None, repoint is not None, opts["from-detect"]]
    if sum(modes) != 1:
        usage("give exactly one of: OLD => NEW, --deleted OLD, --restore PATH, --repoint OLD, --from-detect")
    if pos and (len(pos) != 3 or pos[1] != "=>"):
        usage("a rename is given as 'OLD' '=>' 'NEW'")
    if choice and deleted is None:
        usage("--keep, --rebuild and --supersede go with --deleted")
    auto = opts["auto"]
    failures, wrote = 0, False
    try:
        if opts["from-detect"]:
            lines, failures = from_detect(vault, auto, run)
            wrote = auto and any(l.startswith("RECORDED") for l in lines)
        elif pos:
            lines = record_pair(vault, pos[0], pos[2], opts["edited"], auto, run)
        elif deleted is not None:
            lines = record_deletion(vault, deleted, choice or "keep", auto, run)
        elif repoint is not None:
            lines = record_repoint(vault, repoint, auto, run)
        else:
            lines = record_restore(vault, restore, auto, run)
        if not opts["from-detect"]:
            wrote = lines[0].startswith("RECORDED")
    except (Refused, ledger.LedgerError) as err:
        print(f"REFUSED  {err}")
        sys.exit(1)
    for line in lines:
        print(line)
    if wrote and not opts["no-post"]:
        for line in post(vault):
            print(line)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
