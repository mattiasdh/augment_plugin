#!/usr/bin/env python3
"""Own the curated tail of augment_wiki/verify-queue.md: add, prepare, answer, hold, resolve, list, archive.

The queue's generated header is rewritten by `gen_verify_queue.py` every run; everything
from `## Queued for confirmation` down is curated, and this is the one command that edits
it, so no session patches the file by hand (a hand edit by span replacement once dropped
four unresolved items). Resolved items leave the live tail for
`augment_wiki/verify-queue.archive.md`, append-only, newest last; the live tail keeps open,
held and pending-rebuild items, the System observations that are not struck, and the latest run log.

    python3 sweep_queue.py <vault> add --type Q|CV|MB|RM|SL|PR --text TEXT --ask ACTION [--date YYYY-MM-DD]
            [--recommendation approve|hold|reject --reason WHY] [--on-approve CMD]... [--on-reject CMD|none]...
            [--signals "age=<days> blocks=<yes|no> settles=<n>"]
    python3 sweep_queue.py <vault> update ID [--text] [--ask] [--recommendation] [--reason] [--on-approve]... [--on-reject]... [--signals] [--date]
    python3 sweep_queue.py <vault> reopen ID --note NOTE
    python3 sweep_queue.py <vault> answer ID approve|reject|hold --channel tick|sweep [--rev N] [--date YYYY-MM-DD] [--note NOTE]
    python3 sweep_queue.py <vault> resolve-rebuild ID --note NOTE
    python3 sweep_queue.py <vault> hold ID --note NOTE
    python3 sweep_queue.py <vault> resolve ID --note NOTE
    python3 sweep_queue.py <vault> resolve --observation TEXT --note NOTE
    python3 sweep_queue.py <vault> log --text TEXT [--date YYYY-MM-DD]
    python3 sweep_queue.py <vault> list [--open|--held|--pending] [--json]
    python3 sweep_queue.py <vault> ranked [--json] [--pool]
    python3 sweep_queue.py <vault> archive [--all-resolved]

Item format, as written and read back (`ledger.py` holds the id grammar and the state
tests, `_queue_items.py` the prepared lines):

    - <ID> | <text> | <ask> **YYYY-MM-DD (VERIFY, person): held** <note>

`<ID>` is `<TYPE>-YYMMDD-n` (`ledger.queue_id`); the legacy `Q-MMDD-n` and
`<TYPE>-YYYY-MM-DD-n` stay valid as written. `add` prints the new id. `hold` appends the
hold marker `**YYYY-MM-DD (VERIFY, person): held** <note>` (hold is an answer: a held
relation proposal no longer holds the outstanding-batch gate open, and a legacy item whose
latest stamped note opens with `hold` or `held` counts the same). `resolve` removes the
item from the live tail and appends it, with `**Resolved YYYY-MM-DD:** <note>`, to the
archive. `list` prints the live items, one first line per item, struck items excluded.

Prepared decisions. `add` with any of `--recommendation`, `--on-approve`, `--on-reject`,
`--signals` writes the item prepared: indented sub-lines `rev: 1`, `state: open`, the
recommendation, one `on-approve:` line per command (or the one line `queue for rebuild:
<note path> -- <instruction>`), `on-reject:` (a command, or `none`), `signals:`, then the
history of answers (`_queue_items.py` gives the syntax). A command has the one form
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<name>.py" <args...>`, `<name>` one of
apply_keywords, apply_aliases, dismiss_pairs, record_rename, note_record, source_write,
memory_write, promote_record (never sweep_queue itself: a nested queue command would wait on its parent's lock); anything else (a shell operator, `$`, a backtick, another
script) is refused with exit 2. `rev:` carries `actions=<digest>` of the on-approve and
on-reject lines as written, so a hand edit is caught. `update` changes what answering does
only while the item is open and unanswered since its latest reopening, and bumps `rev`;
`--signals` alone also moves on a held item and leaves `rev`, and reopens a held item
when `blocks` or `settles` changes (not `age`). `reopen` returns a held item to open (a
sweep asking again). A legacy item `update` touches becomes prepared.

`answer` is the one path a tick (`--channel tick`, with the `--rev` the briefing showed and
the briefing's `--date`) and a sweep (`--channel sweep`) take, so both do exactly the same:

    state            answer      result
    open, held       approve     on-approve commands run from the vault root without a shell, each
                                 must exit 0 (300 s each): answer recorded, resolved, archived
    open, held       approve     a rebuild action: answer recorded, pending-rebuild (stays)
    open, held       reject      on-reject commands run (none: nothing): resolved, archived
    open             hold        answer recorded, held (stays; gates nothing)
    held             hold        refused, exit 3 "already settled: <answer>"
    pending-rebuild  any         refused, exit 3 "already settled: <answer> (pending rebuild)"
    resolved         any         refused, exit 3 "already settled: <answer>" (archive included)
    any              --rev != N  refused, exit 3 "changed since you ticked: now rN"
    any              hand edit   refused, exit 3 "changed since you ticked: ... edited by hand"

`answer`, `update`, `reopen` and `resolve-rebuild` hold `augment_wiki/.queue.lock` (created
exclusively, refreshed while commands run, broken when older than 60 s, removed after) from
reading the item to writing it, so a second answer waits and then finds the item settled.
An item that leaves the live queue while its commands run is reported with exit 3 as
possibly answered twice.

A failed command (non-zero exit or timeout) leaves the state as it was, records
`**YYYY-MM-DD (sweep_queue): <verdict> failed** ...` on the item (not an answer) and exits 1
with the command, its exit and its last lines. Commands are read only from the item as the
queue holds it, never from a tick or a briefing. A legacy item with no `on-approve` refuses
approve (answer it in a sweep, do the work, then `resolve`); reject resolves it with the
answer stamp. `resolve-rebuild` takes a pending-rebuild item to the archive (the rebuild
phase, when the work is done). `ranked` prints the ranking pool: every open item with its
revision, recommendation, signals and what approving does, in one stable order: the items of
the newest `ranking-YYYYMMDD.json` first, in its order (one whose revision changed since is
not led by it), then the rest by a fixed key: those with signals first, `blocks=yes` first,
most `settles`, longest `age`, then queue order. `--json` lists them in the same order. `--pool` leaves the ranking file out, so
the order is the fixed key alone: what the night's ranking reads, so yesterday's three do not lead it.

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

Importable: `Queue` (parse and render the tail), `add_item`, `update_item`, `answer_item`,
`reopen_item`, `resolve_rebuild`, `QueueLock`, `hold_item`, `resolve_item`, `live_items`, `live_entries`,
`ranked_items`, `pending_rebuilds`, `run_commands`, `archive_resolved`,
`merge_observations`, `drop_archived`, `archived_ids`. It is named `sweep_queue.py`, not
`queue.py`, so that a script run from `scripts/` never shadows the standard library's
`queue` module.

Exit 0 on success; 1 when an id is not in the live tail, a field does not parse, the
queue is locked by a live answer, or a command failed; 2 on a usage error or a command
outside the allowed form; 3 when the item is already settled or changed since.
"""
import _cli
import argparse, datetime, glob, json, os, re, signal, subprocess, sys, time
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
import _queue_items as qi
from _queue_items import Item

QUEUE_REL = "augment_wiki/verify-queue.md"
ARCHIVE_REL = "augment_wiki/verify-queue.archive.md"
PENDING_OBS = "augment_wiki/observations.pending"
MARK = "## Queued for confirmation"
OBS = "## System observations"
RUNLOG = "## Previous run (log)"
OBS_INTRO = ("Self-improvement items the cycle noticed that are not critical findings (DREAM). "
             "A standing list; a decided item moves to the archive (`sweep_queue.py resolve --observation`), so it is not re-proposed.")
ARCHIVE_HEAD = ("# Verify queue archive\n\n"
                "Resolved items moved out of `verify-queue.md` by `sweep_queue.py`, append-only, newest last. "
                "Nothing here is outstanding.\n\n")

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMAND_TIMEOUT = 300   # seconds per on-approve / on-reject command
LOCK_REL = os.path.join("augment_wiki", ".queue.lock")
LOCK_STALE = 60.0       # seconds after which a lock left by a dead answer is broken
LOCK_WAIT = 10.0        # seconds to wait for a live answer before refusing
LOCK_BEAT = 15.0        # seconds between refreshes of a held lock while commands run

_ENTRY_START = re.compile(r"(?:\d+\.|[-*+])\s|~~(?!~)")
_RUN_START = re.compile(r"\*\*(\d{4}-\d{2}-\d{2})\b")
_FENCE = re.compile(r"\s*(```|~~~)")


class QueueError(Exception):
    """A request the queue cannot honour (unknown id, empty field); nothing was written. Exit 1."""


class Settled(QueueError):
    """The item is already settled, or changed since the answer was given; nothing applied. Exit 3."""


class Refused(QueueError):
    """A prepared command outside the allowed form; nothing was written. Exit 2."""


class CommandFailed(QueueError):
    """An on-approve or on-reject command failed; the item stays as it was, the failure recorded. Exit 1."""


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


def _prepare(item, recommendation=None, reason=None, on_approve=None, on_reject=None, signals=None):
    """Set the prepared fields given (None leaves a field as it is); every value checked first."""
    try:
        if recommendation is not None or reason is not None:
            old = item.recommendation or (None, None)
            item.recommendation = qi.parse_recommendation(
                recommendation if recommendation is not None else old[0],
                reason if reason is not None else old[1])
        if on_approve is not None:
            item.on_approve, item.rebuild = qi.parse_on_approve(on_approve)
        if on_reject is not None:
            item.on_reject = qi.parse_on_reject(on_reject)
        if signals is not None:
            item.signals = qi.parse_signals(signals)
    except qi.CommandRefused as err:
        raise Refused(str(err))
    except qi.ItemError as err:
        raise QueueError(str(err))


class QueueLock:
    """`augment_wiki/.queue.lock`, created exclusively, held from reading an item through
    writing its answer, so two answers to one item cannot both apply. A lock older than
    `LOCK_STALE` seconds is a dead holder's and is broken; a live holder refreshes it
    (`beat`) while its commands run. Removed on exit whatever happens; never committed
    (`sweep_close.py` refuses to stage a `*.lock`)."""

    def __init__(self, vault):
        self.path = os.path.join(vault, LOCK_REL)

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        deadline = time.time() + LOCK_WAIT
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > LOCK_STALE:
                        os.unlink(self.path)
                        continue
                except FileNotFoundError:
                    continue
                if time.time() >= deadline:
                    raise QueueError(f"the queue is being answered by another process ({LOCK_REL}); "
                                     "retry, or remove it if no answer is running")
                time.sleep(0.05)
                continue
            os.write(fd, f"{os.getpid()} {time.strftime('%Y-%m-%d %H:%M:%S')}\n".encode())
            os.close(fd)
            return self

    def beat(self):
        """Refresh the lock's time, so a long command does not make it look stale."""
        try:
            os.utime(self.path, None)
        except OSError:
            pass

    def __exit__(self, *exc):
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
        return False


def add_item(vault, type_, text, ask, day=None, recommendation=None, reason=None,
             on_approve=None, on_reject=None, signals=None):
    """Append a new open item to the live tail; return its id (`<TYPE>-YYMMDD-n`).

    With any prepared field the item is written prepared (`rev: 1`, `state: open` and the
    fields); without, as the plain one-line item."""
    if type_ not in ledger.QUEUE_TYPES:
        raise QueueError(f"--type must be one of {', '.join(ledger.QUEUE_TYPES)}")
    text, ask = _clean(text, "--text"), _clean(ask, "--ask")
    day = _today(day)
    q = Queue.read(vault)
    new_id = ledger.queue_id(type_, day, used_ids(q, vault))
    item = Item([f"- {new_id} | {text} | {ask}"])
    fields = (recommendation, reason, on_approve or None, on_reject or None, signals)
    if any(f is not None for f in fields):
        _prepare(item, *fields)
        item.rev, item.state_line = 1, "open"
        item.seal()
    sec = q.queued()
    sec.lines = [l for l in sec.lines if l.strip() != "(none)"]
    sec.trim_end()
    sec.lines += item.render() + [""]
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
    if Item(block.lines).prepared:
        return answer_item(vault, item_id, "hold", "sweep", day=day, note=note)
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
    item = Item(block.lines)
    if item.prepared:
        item.record(f"**Resolved {_today(day).isoformat()}:** {note}", state="resolved")
        _archive_block(q, vault, sec, block, item.render())
        return item.first
    nb = Block("entry", list(block.lines))
    _append_to_entry(nb, f"**Resolved {_today(day).isoformat()}:** {note}")
    _archive_block(q, vault, sec, block, nb.lines)
    return nb.first


def _archive_block(q, vault, sec, block, lines):
    """Append `lines` (the settled entry) to the archive, drop `block` from the tail, write the queue."""
    append_archive(vault, [lines])
    _replace_block(sec, block, [])
    q.write(vault)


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


def live_entries(vault, state=None):
    """The live items as `Item`s (struck excluded), in queue order; only `state` when given."""
    q = Queue.read(vault)
    out = []
    for s in q.sections:
        if s.name in (OBS, RUNLOG):
            continue
        out += [Item(b.lines) for b in s.blocks() if b.id and not b.struck]
    return [i for i in out if state is None or i.state == state]


RANKING = re.compile(r"ranking-(\d{8})\.json$")
BRIEFINGS_REL = "augment_wiki/view/briefings"


def newest_ranking(vault):
    """The `top` entries (dicts with an id and a rev) of the newest `ranking-YYYYMMDD.json`; [] when there is none or it is unreadable."""
    d = os.path.join(vault, BRIEFINGS_REL)
    names = sorted(n for n in (os.listdir(d) if os.path.isdir(d) else []) if RANKING.fullmatch(n))
    if not names:
        return []
    try:
        with open(os.path.join(d, names[-1]), encoding="utf-8") as f:
            top = json.load(f).get("top")
    except (OSError, ValueError, AttributeError):
        return []
    return [t for t in top if isinstance(t, dict)] if isinstance(top, list) else []


def _rest_key(pos_item):
    """The fixed order of the items the newest ranking does not lead: signals first, what blocks other work,
    what settles most, what has waited longest, then the queue's own order."""
    pos, item = pos_item
    sig = qi.signals_dict(item.signals)
    if sig is None:
        return (1, 0, 0, 0, pos)
    return (0, sig["blocks"] != "yes", -sig["settles"], -sig["age"], pos)


def ranked_items(vault, lead=True):
    """The ranking pool: every open item (unanswered; held and pending-rebuild excluded), as dicts, in one
    stable order. The newest `ranking-YYYYMMDD.json`'s items come first, in its order, skipping any whose
    revision changed since (it no longer describes them); the rest follow by a fixed key: those with signals
    first, `blocks=yes` first, most `settles`, longest `age`, then queue order. With `lead=False` (the
    night's own input, `ranked --pool`) the ranking file leads nothing and every item is in the fixed order."""
    items = live_entries(vault, "open")
    by_id = {i.parts()[0]: i for i in items}
    led, seen = [], set()
    for t in (newest_ranking(vault) if lead else []):
        i = by_id.get(t.get("id"))
        if i is not None and i.current_rev == t.get("rev") and t["id"] not in seen:
            led.append(i)
            seen.add(t["id"])
    rest = sorted(((n, i) for n, i in enumerate(items) if i.parts()[0] not in seen), key=_rest_key)
    return [i.as_dict() for i in led + [i for _, i in rest]]


def pending_rebuilds(vault):
    """The approved items waiting for the rebuild phase: [{"id", "note", "instruction"}]."""
    return [{"id": i.parts()[0], "note": i.rebuild[0], "instruction": i.rebuild[1]}
            for i in live_entries(vault, "pending-rebuild") if i.rebuild]


# ---- prepared decisions: update, answer, resolve-rebuild ----

def _locate(q, vault, item_id):
    """(section, block) of the live item; Settled when it is in the archive, QueueError when nowhere."""
    hit = q.find(item_id)
    if hit:
        return hit
    archived = [b for b in parse_blocks(archive_text(vault).split("\n")) if b.id == item_id]
    if archived:
        raise Settled(f"already settled: {Item(archived[-1].lines).summary()}")
    raise QueueError(f"{item_id} is not in the live queue")


def update_item(vault, item_id, text=None, ask=None, recommendation=None, reason=None,
                on_approve=None, on_reject=None, signals=None, day=None):
    """Change an item's prepared lines, under the queue lock; return its revision afterwards.

    What answering does (text, ask, recommendation, on-approve, on-reject) changes only while
    the item is open with no answer recorded since its latest reopening, and bumps `rev`;
    when its action lines were edited by hand, only an update giving both `on_approve` and
    `on_reject` is taken (it re-seals them). Signals are ranking inputs, not the decision:
    they change on an open or held item and leave `rev` as it is, and a held item whose
    `blocks` or `settles` changes is reopened (age alone does not). A legacy item becomes
    prepared."""
    decision = (text, ask, recommendation, reason, on_approve, on_reject)
    if all(v is None for v in decision + (signals,)):
        raise QueueError("update names no field to change")
    with QueueLock(vault):
        q = Queue.read(vault)
        sec, block = _locate(q, vault, item_id)
        item = Item(block.lines)
        state = item.state
        changes_decision = any(v is not None for v in decision)
        if state not in ("open", "held") or (changes_decision and (state != "open" or item.answers(since_reopen=True))):
            raise Settled(f"already answered: {item.summary()}")
        was_sealed = item.sealed()
        if changes_decision and not was_sealed and (on_approve is None or on_reject is None):
            raise Settled(f"changed by hand since r{item.current_rev}: its on-approve or on-reject lines no "
                          "longer match what was prepared; give both --on-approve and --on-reject, or resolve it in a sweep")
        old_signals = qi.signals_dict(item.signals)
        _prepare(item, recommendation, reason, on_approve, on_reject, signals)
        if text is not None or ask is not None:
            item.set_first(_clean(text, "--text") if text is not None else None,
                           _clean(ask, "--ask") if ask is not None else None)
        item.rev = item.current_rev + (1 if changes_decision else 0)
        item.state_line = state
        new_signals = qi.signals_dict(item.signals)
        if state == "held" and old_signals and new_signals and any(
                old_signals[k] != new_signals[k] for k in ("blocks", "settles")):
            change = " ".join(f"{k}={old_signals[k]}->{new_signals[k]}" for k in ("blocks", "settles")
                              if old_signals[k] != new_signals[k])
            item.record(f"**{_today(day).isoformat()} (sweep_queue): reopened** signals changed: {change}", state="open")
        if was_sealed or (on_approve is not None and on_reject is not None):
            item.seal()
        _replace_block(sec, block, item.render())
        q.write(vault)
        return item.rev


def reopen_item(vault, item_id, note, day=None):
    """Return a held item to open (a sweep's decision to ask again), under the queue lock.

    Records `**YYYY-MM-DD (VERIFY, person):** reopened. <note>`; answers before it no longer
    count, so the item can be prepared again and re-enters the ranking. Refused for any
    other state."""
    note = _clean(note, "--note")
    with QueueLock(vault):
        q = Queue.read(vault)
        sec, block = _locate(q, vault, item_id)
        item = Item(block.lines)
        state = item.state
        if state in ("resolved", "pending-rebuild"):
            raise Settled(f"already settled: {item.summary()}")
        if state != "held":
            raise QueueError(f"{item_id} is {state}, not held: only a held item reopens")
        stamp = f"{ledger.note_stamp(_today(day))} reopened. {note}"
        if item.prepared:
            item.record(stamp, state="open")
            _replace_block(sec, block, item.render())
        else:
            nb = Block("entry", list(block.lines))
            _append_to_entry(nb, stamp)
            _replace_block(sec, block, nb.lines)
        q.write(vault)
        return f"{item_id} reopened"


def _tail(output, lines=5, width=300):
    """The last non-empty lines of a command's output, folded to one line."""
    if isinstance(output, bytes):
        output = output.decode("utf-8", "replace")
    kept = [l.strip() for l in (output or "").splitlines() if l.strip()][-lines:]
    out = " / ".join(kept)
    return out if len(out) <= width else "..." + out[-(width - 3):]


def _plugin_root():
    """The plugin a prepared command names: `CLAUDE_PLUGIN_ROOT` when set, else this one."""
    return os.environ.get("CLAUDE_PLUGIN_ROOT") or PLUGIN_ROOT


def run_commands(vault, commands, timeout=COMMAND_TIMEOUT, log=None, lock=None, plugin_root=None):
    """Run prepared `commands` in order from the vault root, without a shell; stop at the first failure.

    Each is checked and split by `_queue_items.command_argv` (the allowed form only),
    `${CLAUDE_PLUGIN_ROOT}` replaced by `plugin_root` (default: the environment's, else this
    plugin) and `python3` by the running interpreter. Returns None when every command exited
    0, else (command, how, last lines), `how` being `exited N`, `timed out after T s` or
    `refused: ...`. `log(text)` receives each command and its output; `lock.beat()` is
    called while a command runs."""
    root = plugin_root or _plugin_root()
    env = dict(os.environ)
    env.setdefault("CLAUDE_PLUGIN_ROOT", root)
    posix = os.name == "posix"
    for cmd in commands:
        try:
            argv = qi.command_argv(cmd, root, sys.executable)
        except qi.CommandRefused as err:
            return cmd, f"refused: {err}", ""
        if log:
            log(f"$ {cmd}")
        p = subprocess.Popen(argv, cwd=vault, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, errors="replace", start_new_session=posix)
        deadline, out = time.time() + timeout, None
        while out is None:
            if lock:
                lock.beat()
            try:
                out, _ = p.communicate(timeout=max(0.01, min(LOCK_BEAT, deadline - time.time())))
            except subprocess.TimeoutExpired:
                if time.time() < deadline:
                    continue
                if posix:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except OSError:
                        pass
                else:
                    p.kill()
                out, _ = p.communicate()
                return cmd, f"timed out after {timeout} s", _tail(out)
        if log and out and out.strip():
            log(out.rstrip("\n"))
        if p.returncode != 0:
            return cmd, f"exited {p.returncode}", _tail(out)
    return None


def answer_item(vault, item_id, verdict, channel, rev=None, day=None, note=None,
                timeout=COMMAND_TIMEOUT, log=None):
    """Answer an item approve, reject or hold: the one path ticks and sweeps share. Returns a line.

    The whole answer, from reading the item to writing it, runs under the queue lock, so a
    second answer to the same item waits and then finds it settled. Refused with `Settled`
    when the item is resolved or pending-rebuild, when a hold meets a held item, when `rev`
    is given and is not the item's revision, or when its action lines were edited by hand
    (the digest beside `rev` no longer matches). Hold records the answer and leaves the item
    held. Approve runs `on-approve` (or, for a rebuild action, leaves the item
    pending-rebuild); reject runs `on-reject` (none: nothing to run). When every command
    exits 0 the answer is recorded and the item moves to the archive; when one fails, the
    failure is recorded on the item, its state is unchanged and `CommandFailed` is raised.
    Commands come only from the item as the queue holds it."""
    if verdict not in qi.VERDICTS:
        raise QueueError(f"the answer must be one of {', '.join(qi.VERDICTS)}")
    if channel not in qi.CHANNELS:
        raise QueueError(f"--channel must be one of {', '.join(qi.CHANNELS)}")
    note = _clean(note, "--note") if note and str(note).strip() else ""
    day = _today(day)
    with QueueLock(vault) as lock:
        q = Queue.read(vault)
        sec, block = _locate(q, vault, item_id)
        item = Item(block.lines)
        state = item.state
        if state in ("resolved", "pending-rebuild") or (verdict == "hold" and state == "held"):
            raise Settled(f"already settled: {item.summary()}")
        if rev is not None and rev != item.current_rev:
            raise Settled(f"changed since you ticked: now r{item.current_rev}")
        if not item.sealed():
            raise Settled(f"changed since you ticked: r{item.current_rev}'s on-approve or on-reject lines were "
                          "edited by hand; nothing ran (re-prepare them with update, or resolve it in a sweep)")
        r = item.current_rev
        stamp = qi.answer_stamp(day, verdict, channel, r, note)
        if verdict == "hold" or (verdict == "approve" and item.rebuild):
            new_state = "held" if verdict == "hold" else "pending-rebuild"
            if item.prepared:
                item.record(stamp, state=new_state)
                _replace_block(sec, block, item.render())
            else:
                nb = Block("entry", list(block.lines))
                _append_to_entry(nb, stamp)
                _replace_block(sec, block, nb.lines)
            q.write(vault)
            if new_state == "held":
                return f"{item_id} held ({channel} r{r})"
            return f"{item_id} approved ({channel} r{r}): pending rebuild of {item.rebuild[0]}"
        if verdict == "approve":
            if not item.on_approve:
                raise QueueError(f"{item_id} has no prepared on-approve, so it cannot be approved here: "
                                 f"answer it in a sweep, do the work, then `resolve {item_id} --note`")
            commands = item.on_approve
        else:
            commands = item.on_reject or []
        for cmd in commands:
            try:
                qi.check_command(cmd, "command")
            except qi.CommandRefused as err:
                # recorded like a failed command, so a tick that meets it is reported once (FAILED-EARLIER after)
                item.record(qi.failure_stamp(day, verdict, channel, r, cmd, "was refused", _tail(str(err))))
                _replace_block(sec, block, item.render())
                q.write(vault)
                raise CommandFailed(f"{item_id}: {err}; nothing ran, the refusal is recorded on the item "
                                    "(re-prepare it with update)")
        failure = run_commands(vault, commands, timeout, log, lock) if commands else None
        if commands:                               # a command may have written the queue: read it again
            q = Queue.read(vault)
            hit = q.find(item_id)
            if not hit:
                raise Settled(f"{item_id} left the live queue while its commands ran: it may have been answered "
                              f"twice (its commands ran); no answer recorded, check {ARCHIVE_REL}")
            sec, block = hit
            item = Item(block.lines)
        if failure:
            cmd, how, tail = failure
            item.record(qi.failure_stamp(day, verdict, channel, r, cmd, how, tail))
            _replace_block(sec, block, item.render())
            q.write(vault)
            msg = f"{item_id} {verdict} failed: `{cmd}` {how}; the item stays {state}"
            raise CommandFailed(msg + (f"\n{tail}" if tail else ""))
        if item.prepared:
            item.record(stamp, state="resolved")
            lines = item.render()
        else:
            nb = Block("entry", list(block.lines))
            done = {"approve": "approved", "reject": "rejected"}[verdict]
            _append_to_entry(nb, f"{stamp} **Resolved {day.isoformat()}:** {done}")
            lines = nb.lines
        _archive_block(q, vault, sec, block, lines)
        return f"{item_id} {verdict} applied ({channel} r{r}): resolved, moved to {ARCHIVE_REL}"


def resolve_rebuild(vault, item_id, note, day=None):
    """Resolve an item the rebuild phase has done, under the queue lock: from pending-rebuild to the archive."""
    note = _clean(note, "--note")
    with QueueLock(vault):
        q = Queue.read(vault)
        sec, block = _locate(q, vault, item_id)
        item = Item(block.lines)
        state = item.state
        if state == "resolved":
            raise Settled(f"already settled: {item.summary()}")
        if state != "pending-rebuild":
            raise QueueError(f"{item_id} is {state}, not pending-rebuild")
        item.record(f"**Resolved {_today(day).isoformat()}:** {note}", state="resolved")
        _archive_block(q, vault, sec, block, item.render())
        return f"{item_id} rebuilt: resolved, moved to {ARCHIVE_REL}"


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

def _prepared_args(p, required_text):
    """The add/update flags: text and ask, then the prepared fields."""
    p.add_argument("--text", required=required_text)
    p.add_argument("--ask", required=required_text)
    p.add_argument("--recommendation")
    p.add_argument("--reason")
    p.add_argument("--on-approve", action="append", dest="on_approve", metavar="CMD")
    p.add_argument("--on-reject", action="append", dest="on_reject", metavar="CMD")
    p.add_argument("--signals")


def _fields(args):
    return dict(recommendation=args.recommendation, reason=args.reason, on_approve=args.on_approve,
                on_reject=args.on_reject, signals=args.signals)


def _item_line(d):
    rec = f"recommend {d['recommendation']}: {d['reason']}" if d["recommendation"] else "no recommendation"
    sig = " ".join(f"{k}={v}" for k, v in (d["signals"] or {}).items()) or "no signals"
    return f"{d['id']} r{d['rev']} | {d['text']} | {d['ask']} | {rec} | {sig} | approve: {d['approve']}"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sweep_queue.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("vault")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--type", required=True, dest="type_")
    _prepared_args(a, True)
    a.add_argument("--date")
    u = sub.add_parser("update")
    u.add_argument("id")
    _prepared_args(u, False)
    u.add_argument("--date")
    an = sub.add_parser("answer")
    an.add_argument("id")
    an.add_argument("verdict", choices=qi.VERDICTS)
    an.add_argument("--channel", required=True, choices=qi.CHANNELS)
    an.add_argument("--rev", type=int)
    an.add_argument("--note")
    an.add_argument("--date")
    for name in ("hold", "reopen", "resolve", "resolve-rebuild"):
        h = sub.add_parser(name)
        h.add_argument("id", nargs="?" if name == "resolve" else None)
        h.add_argument("--note", required=True)
        h.add_argument("--date")
        if name == "resolve":
            h.add_argument("--observation")
    lg = sub.add_parser("log")
    lg.add_argument("--text", required=True)
    lg.add_argument("--date")
    ls = sub.add_parser("list")
    only = ls.add_mutually_exclusive_group()
    for flag in ("open", "held", "pending"):
        only.add_argument(f"--{flag}", action="store_true")
    ls.add_argument("--json", action="store_true")
    rk = sub.add_parser("ranked")
    rk.add_argument("--json", action="store_true")
    rk.add_argument("--pool", action="store_true")
    r = sub.add_parser("archive")
    r.add_argument("--all-resolved", action="store_true")
    args = ap.parse_args(argv)
    try:
        day = datetime.date.fromisoformat(args.date) if getattr(args, "date", None) else None
    except ValueError:
        ap.error("--date must be YYYY-MM-DD")
    if args.cmd == "resolve" and (args.id is None) == (args.observation is None):
        ap.error("resolve takes an ID or --observation TEXT, one of them")
    if args.cmd == "update" and all(v is None for v in [args.text, args.ask, *_fields(args).values()]):
        ap.error("update names no field to change")
    try:
        if args.cmd == "add":
            print(add_item(args.vault, args.type_, args.text, args.ask, day, **_fields(args)))
        elif args.cmd == "update":
            rev = update_item(args.vault, args.id, args.text, args.ask, day=day, **_fields(args))
            print(f"{args.id} now r{rev}")
        elif args.cmd == "answer":
            print(answer_item(args.vault, args.id, args.verdict, args.channel, args.rev, day, args.note, log=print))
        elif args.cmd == "hold":
            print(hold_item(args.vault, args.id, args.note, day))
        elif args.cmd == "reopen":
            print(reopen_item(args.vault, args.id, args.note, day))
        elif args.cmd == "resolve-rebuild":
            print(resolve_rebuild(args.vault, args.id, args.note, day))
        elif args.cmd == "resolve" and args.observation is not None:
            first = resolve_observation(args.vault, args.observation, args.note, day)
            print(f"observation resolved, moved to {ARCHIVE_REL}: {first}")
        elif args.cmd == "resolve":
            resolve_item(args.vault, args.id, args.note, day)
            print(f"{args.id} resolved, moved to {ARCHIVE_REL}")
        elif args.cmd == "log":
            print(write_log(args.vault, args.text, day))
        elif args.cmd == "list":
            state = ("open" if args.open else "held" if args.held else "pending-rebuild" if args.pending else None)
            items = live_entries(args.vault, state)
            if args.json:
                print(json.dumps([i.as_dict() for i in items], ensure_ascii=False, indent=1))
            else:
                for i in items:
                    print(i.first)
        elif args.cmd == "ranked":
            items = ranked_items(args.vault, lead=not args.pool)
            if args.json:
                print(json.dumps(items, ensure_ascii=False, indent=1))
            else:
                for d in items:
                    print(_item_line(d))
        else:
            i, o, l = archive_resolved(args.vault, args.all_resolved)
            print(f"archived {i} item(s), {o} observation(s), {l} run log(s) to {ARCHIVE_REL}")
    except Settled as err:
        print(f"sweep_queue.py: {err}", file=sys.stderr)
        sys.exit(3)
    except Refused as err:
        print(f"sweep_queue.py: {err}", file=sys.stderr)
        sys.exit(2)
    except QueueError as err:
        print(f"sweep_queue.py: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
