#!/usr/bin/env python3
"""Own the curated tail of augment_wiki/verify-queue.md: add, hold, resolve, list, archive.

The queue's generated header is rewritten by `gen_verify_queue.py` every run; everything
from `## Queued for confirmation` down is curated, and this is the one command that edits
it, so no session patches the file by hand (a hand edit by span replacement once dropped
four unresolved items). Resolved items leave the live tail for
`augment_wiki/verify-queue.archive.md`, append-only, newest last; the live tail keeps open
and held items, the System observations that are not struck, and the latest run log.

    python3 verify_queue.py <vault> add --type Q|CV|MB|RM|SL --text TEXT --ask ACTION [--date YYYY-MM-DD]
    python3 verify_queue.py <vault> hold ID --note NOTE
    python3 verify_queue.py <vault> resolve ID --note NOTE
    python3 verify_queue.py <vault> resolve --observation TEXT --note NOTE
    python3 verify_queue.py <vault> log --text TEXT [--date YYYY-MM-DD]
    python3 verify_queue.py <vault> list
    python3 verify_queue.py <vault> archive [--all-resolved]

Item format, as written and read back (`ledger.py` holds the grammar and the state tests):

    - <ID> | <text> | <ask> **YYYY-MM-DD (VERIFY, person): held** <note>

`<ID>` is `<TYPE>-YYMMDD-n` (`ledger.queue_id`); the legacy `Q-MMDD-n` and
`<TYPE>-YYYY-MM-DD-n` stay valid as written. `add` prints the new id. `hold` appends the
hold marker `**YYYY-MM-DD (VERIFY, person): held** <note>` (hold is an answer: a held
relation proposal no longer holds the outstanding-batch gate open, and a legacy item whose
latest stamped note opens with `hold` or `held` counts the same). `resolve` removes the
item from the live tail and appends it, with `**Resolved YYYY-MM-DD:** <note>`, to the
archive. `list` prints the live items, one first line per item, struck items excluded.

A System observation carries no id, so `resolve --observation TEXT` names it by a substring
of its text: exactly one open observation must contain it (none, or two or more, is refused
and nothing moves), and it goes to the archive with its `**Resolved YYYY-MM-DD:** <note>`
line like any item. `log --text TEXT` writes this run's entry under `## Previous run (log)`
(created when absent): TEXT as given when it opens with `**YYYY-MM-DD`, otherwise after a
`**YYYY-MM-DD.**` stamp; every older entry moves to the archive, as the generator does.

`archive` moves out of the live tail every struck item that carries an id (`- ~~Q-...~~
**Resolved ...**`) and every run-log entry but the latest. `archive --all-resolved` also
moves every other struck entry, including the struck System observations and struck
bullets without an id, legacy included; it never moves an open or held item. Both are safe
to repeat.

Importable: `Queue` (parse and render the tail), `add_item`, `hold_item`, `resolve_item`,
`live_items`, `archive_resolved`, `merge_observations`, `drop_archived`,
`archived_ids`. It is named `verify_queue.py`, not `queue.py`, so that a script run from
`scripts/` never shadows the standard library's `queue` module.

Exit 0 on success, 1 when an id is not in the live tail, 2 on a usage error.
"""
import _cli
import argparse, datetime, glob, os, re, sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger

QUEUE_REL = "augment_wiki/verify-queue.md"
ARCHIVE_REL = "augment_wiki/verify-queue.archive.md"
PENDING_OBS = "augment_wiki/observations.pending"
MARK = "## Queued for confirmation"
OBS = "## System observations"
RUNLOG = "## Previous run (log)"
OBS_INTRO = ("Self-improvement items the cycle noticed that are not critical findings (DREAM). "
             "A standing list; a decided item moves to the archive (`verify_queue.py resolve --observation`), so it is not re-proposed.")
ARCHIVE_HEAD = ("# Verify queue archive\n\n"
                "Resolved items moved out of `verify-queue.md` by `verify_queue.py`, append-only, newest last. "
                "Nothing here is outstanding.\n\n")

_ENTRY_START = re.compile(r"(?:\d+\.|[-*+])\s|~~(?!~)")
_RUN_START = re.compile(r"\*\*(\d{4}-\d{2}-\d{2})\b")
_FENCE = re.compile(r"\s*(```|~~~)")


class QueueError(Exception):
    """A request the queue cannot honour (unknown id, empty field); nothing was written."""


# ---- parsing ----

class Block:
    """A run of lines in a section: an `entry` (a bullet, or a struck paragraph, with its
    indented continuation) or `text` (blank lines and prose, kept as they are)."""

    def __init__(self, kind, lines):
        self.kind, self.lines = kind, lines

    @property
    def first(self):
        """The first line of the block."""
        return self.lines[0] if self.lines else ""

    @property
    def text(self):
        """The whole block as one string."""
        return "\n".join(self.lines)

    @property
    def struck(self):
        """True for an entry whose first line is struck through."""
        return self.kind == "entry" and ledger.item_is_struck(self.first)

    @property
    def id(self):
        """The queue id the entry opens with, or None."""
        if self.kind != "entry":
            return None
        rest = re.sub(r"^(?:\d+\.|[-*+])\s+", "", self.first)
        rest = rest[2:] if rest.startswith("~~") else rest
        m = ledger.QUEUE_ID_RE.match(rest.lstrip())
        return m.group(0) if m else None


def parse_blocks(lines):
    """Split section lines into `Block`s. An entry runs from a col-0 bullet (or `~~`) through
    the indented lines, fenced code and blank-then-indented lines that follow it."""
    blocks, i, n = [], 0, len(lines)
    text = []

    def flush():
        if text:
            blocks.append(Block("text", list(text)))
            del text[:]

    while i < n:
        line = lines[i]
        if _ENTRY_START.match(line):
            flush()
            j, fenced = i + 1, bool(_FENCE.match(line))
            while j < n:
                nxt = lines[j]
                if fenced:
                    fenced = not _FENCE.match(nxt)
                elif _FENCE.match(nxt) and nxt[:1] in " \t":
                    fenced = True
                elif nxt.strip() and nxt[:1] in " \t":
                    pass
                elif not nxt.strip() and _indented_after(lines, j):
                    pass
                else:
                    break
                j += 1
            blocks.append(Block("entry", lines[i:j]))
            i = j
        else:
            text.append(line)
            i += 1
    flush()
    return blocks


def _indented_after(lines, j):
    """True when the next non-blank line after `j` is indented (the entry carries on)."""
    for k in range(j + 1, len(lines)):
        if lines[k].strip():
            return lines[k][:1] in " \t"
    return False


def without(blocks, drop):
    """`blocks` minus those for which `drop(block)` is true, keeping the blank-line separation.

    The blank line after an entry belongs to the text that follows it, so removing the
    entry leaves that text's blank line beside the one before the entry; the doubled
    blank is dropped, so a neighbouring paragraph or heading never ends up directly
    under a list item (a lazy continuation in CommonMark)."""
    kept, gap = [], False
    for b in blocks:
        if drop(b):
            gap = True
            continue
        if gap and b.kind == "text" and kept and kept[-1].kind == "text" \
                and kept[-1].lines and not kept[-1].lines[-1].strip():
            lines = list(b.lines)
            while lines and not lines[0].strip():
                lines.pop(0)
            b = Block("text", lines) if lines else None
        gap = False
        if b is not None:
            kept.append(b)
    return kept


class Section:
    """One `## ` section of the tail: its heading line and the lines below it."""

    def __init__(self, heading, lines):
        self.heading, self.lines = heading, lines

    @property
    def name(self):
        """The heading line, stripped."""
        return self.heading.strip()

    def blocks(self):
        """The section's `Block`s."""
        return parse_blocks(self.lines)

    def set_blocks(self, blocks):
        """Replace the section's lines with the lines of `blocks`."""
        self.lines = [l for b in blocks for l in b.lines]

    def trim_end(self):
        """Drop trailing blank lines (an insertion point and a tidy end)."""
        while self.lines and not self.lines[-1].strip():
            self.lines.pop()


def split_run_log(lines):
    """(preamble lines, [entry line lists]) of the run-log section. An entry opens with
    a col-0 `**YYYY-MM-DD` and runs to the next one; trailing blanks are trimmed."""
    pre, entries = [], []
    for line in lines:
        if _RUN_START.match(line):
            entries.append([line])
        elif entries:
            entries[-1].append(line)
        else:
            pre.append(line)
    for e in entries:
        while e and not e[-1].strip():
            e.pop()
    return pre, entries


def _log_lines(pre, entry):
    """Section lines for a run log reduced to `entry`: the preamble, a blank, the entry, a blank."""
    pre = list(pre)
    while pre and not pre[-1].strip():
        pre.pop()
    return pre + [""] + entry + [""]


def latest_run(entries):
    """Index of the newest run-log entry: the greatest date, the last in the file on a tie."""
    best, at = None, -1
    for i, e in enumerate(entries):
        d = _RUN_START.match(e[0]).group(1)
        if best is None or d >= best:
            best, at = d, i
    return at


class Queue:
    """The queue file as a head (above the marker) and the sections of the curated tail."""

    def __init__(self, text):
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        start = next((i for i, l in enumerate(lines) if l.rstrip() == MARK), None)
        self.head = lines[:start] if start is not None else lines
        self.sections = []
        if start is not None:
            for l in lines[start:]:
                if l.startswith("## "):
                    self.sections.append(Section(l, []))
                else:
                    self.sections[-1].lines.append(l)

    @classmethod
    def read(cls, vault):
        """The queue of `vault`; an empty queue when the file is missing."""
        p = os.path.join(vault, QUEUE_REL)
        if not os.path.exists(p):
            return cls("# VERIFY / DREAM queue\n\n")
        with open(p, encoding="utf-8", newline="") as f:
            return cls(f.read().replace("\r\n", "\n"))

    def section(self, name, create_before=None):
        """The section headed `name`; created (before the section `create_before`, else
        last) when absent. The queued section is always created in the first place."""
        for s in self.sections:
            if s.name == name:
                return s
        s = Section(name, [""])
        at = len(self.sections)
        if create_before:
            at = next((i for i, x in enumerate(self.sections) if x.name == create_before), at)
        self.sections.insert(at, s)
        return s

    def render(self):
        """The file text."""
        out = list(self.head)
        for s in self.sections:
            while out and not out[-1].strip():
                out.pop()
            if out:
                out.append("")
            out.append(s.heading)
            out += s.lines
        return "\n".join(out).rstrip("\n") + "\n"

    def write(self, vault):
        """Write the queue back to `vault`."""
        p = os.path.join(vault, QUEUE_REL)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(self.render())

    def queued(self):
        """The `## Queued for confirmation` section (created when the file has none)."""
        if not any(s.name == MARK for s in self.sections):
            if self.head and self.head[-1].strip():
                self.head.append("")
            self.sections.insert(0, Section(MARK, [""]))
        return self.section(MARK)

    def find(self, item_id):
        """(section, block) of the live item `item_id`, or None."""
        for s in self.sections:
            if s.name in (OBS, RUNLOG):
                continue
            for b in s.blocks():
                if b.kind == "entry" and b.id == item_id:
                    return s, b
        return None


# ---- the archive ----

def archive_path(vault):
    """Path of the archive file."""
    return os.path.join(vault, ARCHIVE_REL)


def archive_text(vault):
    """The archive's text, or '' when none exists."""
    p = archive_path(vault)
    if not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8") as f:
        return f.read()


def archived_ids(vault):
    """The queue ids of every item in the archive."""
    out = set()
    for b in parse_blocks(archive_text(vault).split("\n")):
        if b.id:
            out.add(b.id)
    return out


def append_archive(vault, chunks):
    """Append `chunks` (lists of lines) to the archive, newest last, creating it first.

    A chunk already present word for word is skipped, so a crash between the archive
    write and the queue write cannot archive a run-log entry twice."""
    have = archive_text(vault)
    new = [c for c in chunks if "\n".join(c) not in have]
    if not new:
        return 0
    p = archive_path(vault)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        if not have:
            f.write(ARCHIVE_HEAD)
        elif not have.endswith("\n"):
            f.write("\n")
        for c in new:
            body = "\n".join(c).rstrip("\n")
            f.write(body + "\n" + ("\n" if not _ENTRY_START.match(c[0]) else ""))
    return len(new)


# ---- operations ----

def _today(day):
    return day or datetime.date.today()


def _clean(value, what):
    """A one-line field: newlines and the `|` separator folded, empty refused."""
    v = re.sub(r"\s*\n\s*", " ", str(value)).replace("|", "/").strip()
    if not v:
        raise QueueError(f"{what} is empty")
    return v


def used_ids(q, vault):
    """Every queue id in the live queue (any section) and in the archive."""
    text = q.render() + "\n" + archive_text(vault)
    return {m.group(0) for m in ledger.QUEUE_ID_RE.finditer(text)}


def add_item(vault, type_, text, ask, day=None):
    """Append a new open item to the live tail; return its id (`<TYPE>-YYMMDD-n`)."""
    if type_ not in ledger.QUEUE_TYPES:
        raise QueueError(f"--type must be one of {', '.join(ledger.QUEUE_TYPES)}")
    text, ask = _clean(text, "--text"), _clean(ask, "--ask")
    day = _today(day)
    q = Queue.read(vault)
    new_id = ledger.queue_id(type_, day, used_ids(q, vault))
    sec = q.queued()
    sec.lines = [l for l in sec.lines if l.strip() != "(none)"]
    sec.trim_end()
    sec.lines += [f"- {new_id} | {text} | {ask}", ""]
    q.write(vault)
    return new_id


def _append_to_entry(block, suffix):
    """Add `suffix` to the end of the entry's last non-blank line."""
    k = len(block.lines) - 1
    while k > 0 and not block.lines[k].strip():
        k -= 1
    block.lines[k] = block.lines[k].rstrip() + " " + suffix


def _replace_block(section, old, new_lines):
    """Swap `old` (a Block of the section) for `new_lines`, or remove it when empty."""
    blocks = section.blocks()
    for i, b in enumerate(blocks):
        if b.lines == old.lines and b.kind == old.kind:
            if new_lines:
                blocks[i] = Block(b.kind, new_lines)
            else:
                blocks = without(blocks, lambda x, target=b: x is target)
            section.set_blocks(blocks)
            return
    raise QueueError("internal: block not found")


def hold_item(vault, item_id, note, day=None):
    """Answer an open item with hold: append the hold marker and the note. Returns the line."""
    note = _clean(note, "--note")
    q = Queue.read(vault)
    hit = q.find(item_id)
    if not hit:
        raise QueueError(f"{item_id} is not in the live queue")
    sec, block = hit
    if block.struck:
        raise QueueError(f"{item_id} is already resolved")
    lines = list(block.lines)
    nb = Block("entry", lines)
    _append_to_entry(nb, f"{ledger.hold_stamp(_today(day))} {note}")
    _replace_block(sec, block, nb.lines)
    q.write(vault)
    return nb.first


def resolve_item(vault, item_id, note, day=None):
    """Move an item to the archive with `**Resolved YYYY-MM-DD:** <note>`. Returns the line."""
    note = _clean(note, "--note")
    q = Queue.read(vault)
    hit = q.find(item_id)
    if not hit:
        raise QueueError(f"{item_id} is not in the live queue")
    sec, block = hit
    nb = Block("entry", list(block.lines))
    _append_to_entry(nb, f"**Resolved {_today(day).isoformat()}:** {note}")
    append_archive(vault, [nb.lines])
    _replace_block(sec, block, [])
    q.write(vault)
    return nb.first


def resolve_observation(vault, needle, note, day=None):
    """Move the one open System observation containing `needle` to the archive. Returns its first line."""
    note = _clean(note, "--note")
    needle = _clean(needle, "--observation")
    q = Queue.read(vault)
    sec = next((s for s in q.sections if s.name == OBS), None)
    hits = [b for b in (sec.blocks() if sec else []) if b.kind == "entry" and not b.struck
            and needle in "\n".join(b.lines)]
    if len(hits) != 1:
        raise QueueError(f"{len(hits)} open System observations contain {needle!r}; name exactly one")
    block = hits[0]
    nb = Block("entry", list(block.lines))
    _append_to_entry(nb, f"**Resolved {_today(day).isoformat()}:** {note}")
    append_archive(vault, [nb.lines])
    _replace_block(sec, block, [])
    q.write(vault)
    return nb.first


def write_log(vault, text, day=None):
    """Write this run's entry under `## Previous run (log)`; older entries move to the archive."""
    text = _clean(text, "--text")
    entry = text if _RUN_START.match(text) else f"**{_today(day).isoformat()}.** {text}"
    q = Queue.read(vault)
    q.queued()
    sec = q.section(RUNLOG)
    pre, entries = split_run_log(sec.lines)
    if entries:
        append_archive(vault, entries)
    sec.lines = _log_lines(pre, [entry])
    q.write(vault)
    return entry


def live_items(vault):
    """The first lines of the live items (open and held; struck and archived excluded)."""
    q = Queue.read(vault)
    out = []
    for s in q.sections:
        if s.name in (OBS, RUNLOG):
            continue
        out += [b.first for b in s.blocks() if b.id and not b.struck]
    return out


def archive_resolved(vault, all_resolved=False):
    """Move resolved entries and old run logs to the archive; return (items, observations, logs).

    Always: struck entries with a queue id, and every run-log entry but the latest.
    With `all_resolved`: every other struck entry of the queued section (a bullet without
    an id) and every struck System observation. Open and held entries stay."""
    q = Queue.read(vault)
    moved = {"items": [], "obs": [], "logs": []}
    for s in q.sections:
        if s.name == RUNLOG:
            pre, entries = split_run_log(s.lines)
            if len(entries) > 1:
                keep = latest_run(entries)
                moved["logs"] = [e for i, e in enumerate(entries) if i != keep]
                s.lines = _log_lines(pre, entries[keep])
            continue
        is_obs = s.name == OBS
        blocks = s.blocks()

        def take(b, is_obs=is_obs):
            if b.struck and (all_resolved or (b.id and not is_obs)):
                moved["obs" if is_obs else "items"].append(b.lines)
                return True
            return False
        kept = without(blocks, take)
        if len(kept) != len(blocks):
            s.set_blocks(kept)
    chunks = moved["items"] + moved["obs"] + moved["logs"]
    append_archive(vault, [[l for l in c] for c in chunks])
    if chunks:
        q.write(vault)
    return len(moved["items"]), len(moved["obs"]), len(moved["logs"])


def drop_archived(text, vault):
    """`text` (a queue tail) without any entry whose id is already in the archive, so a
    stale copy of a resolved item is never resurrected by a regeneration."""
    gone = archived_ids(vault)
    if not gone:
        return text
    q = Queue(text)
    changed = False
    for s in q.sections:
        if s.name in (OBS, RUNLOG):
            continue
        blocks = s.blocks()
        kept = without(blocks, lambda b: bool(b.id and b.id in gone))
        if len(kept) != len(blocks):
            s.set_blocks(kept)
            changed = True
    return q.render() if changed else text


def trim_run_log(text, vault):
    """`text` (a queue tail) with only the latest run-log entry; the older ones go to the archive."""
    q = Queue(text)
    for s in q.sections:
        if s.name == RUNLOG:
            pre, entries = split_run_log(s.lines)
            if len(entries) > 1:
                keep = latest_run(entries)
                append_archive(vault, [e for i, e in enumerate(entries) if i != keep])
                s.lines = _log_lines(pre, entries[keep])
                return q.render()
    return text


def merge_observations(text, vault):
    """(tail, merged files): `text` with every pending observation added to System observations.

    Each `augment_wiki/observations.pending/*.md` holds one bullet (`observe.py` wrote it);
    they are added oldest first at the end of the section. The caller deletes the files
    once the tail is written, so an interrupted run loses nothing; an entry already in the
    section word for word is not added twice."""
    files = sorted(glob.glob(os.path.join(vault, PENDING_OBS, "*.md")))
    if not files:
        return text, []
    q = Queue(text)
    sec = q.section(OBS, create_before=RUNLOG)
    if not any(l.strip() for l in sec.lines):
        sec.lines = ["", OBS_INTRO]
    sec.trim_end()
    have = "\n".join(sec.lines)
    for f in files:
        with open(f, encoding="utf-8") as fh:
            body = fh.read().strip("\n")
        if body and body not in have:
            sec.lines.append(body)
            have += "\n" + body
    sec.lines.append("")
    return q.render(), files


# ---- command line ----

def main(argv=None):
    ap = argparse.ArgumentParser(prog="verify_queue.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("vault")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--type", required=True, dest="type_")
    a.add_argument("--text", required=True)
    a.add_argument("--ask", required=True)
    a.add_argument("--date")
    for name in ("hold", "resolve"):
        h = sub.add_parser(name)
        h.add_argument("id", nargs="?" if name == "resolve" else None)
        h.add_argument("--note", required=True)
        h.add_argument("--date")
        if name == "resolve":
            h.add_argument("--observation")
    lg = sub.add_parser("log")
    lg.add_argument("--text", required=True)
    lg.add_argument("--date")
    sub.add_parser("list")
    r = sub.add_parser("archive")
    r.add_argument("--all-resolved", action="store_true")
    args = ap.parse_args(argv)
    try:
        day = datetime.date.fromisoformat(args.date) if getattr(args, "date", None) else None
    except ValueError:
        ap.error("--date must be YYYY-MM-DD")
    if args.cmd == "resolve" and (args.id is None) == (args.observation is None):
        ap.error("resolve takes an ID or --observation TEXT, one of them")
    try:
        if args.cmd == "add":
            print(add_item(args.vault, args.type_, args.text, args.ask, day))
        elif args.cmd == "hold":
            print(hold_item(args.vault, args.id, args.note, day))
        elif args.cmd == "resolve" and args.observation is not None:
            first = resolve_observation(args.vault, args.observation, args.note, day)
            print(f"observation resolved, moved to {ARCHIVE_REL}: {first}")
        elif args.cmd == "resolve":
            resolve_item(args.vault, args.id, args.note, day)
            print(f"{args.id} resolved, moved to {ARCHIVE_REL}")
        elif args.cmd == "log":
            print(write_log(args.vault, args.text, day))
        elif args.cmd == "list":
            for line in live_items(args.vault):
                print(line)
        else:
            i, o, l = archive_resolved(args.vault, args.all_resolved)
            print(f"archived {i} item(s), {o} observation(s), {l} run log(s) to {ARCHIVE_REL}")
    except QueueError as err:
        print(f"verify_queue.py: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
