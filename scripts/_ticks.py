"""The tick lines of "Your three": written by `gen_briefing.py`, read by `apply_ticks.py` and `render_briefing.py`. Imported, never run.

The briefing note ends with a section the owner ticks in Obsidian:

    ## Your three
    - [ ] CV-261204-1 r2 · a-note gets Keyword another-note · recommend approve: both rest on the same mechanism
    - [ ] Q-261204-2 r1 · 3 files deleted under notes/40_LIBRARY/Fire · recommend approve: keep citations
    - MB-261203-4 r1 · a split of one note · recommend hold: needs the target notes · answer in a sweep

    Tick: [x] approve, [-] reject, [>] hold. Unticked lines stay open.

A line is `- [<mark>] <ID> r<rev> · <line> · recommend <approve|hold|reject>: <reason>`. The
mark is the owner's: `[x]` approve, `[-]` reject, `[>]` hold, `[ ]` nothing. An item whose
approval needs a conversation has no box and ends `· answer in a sweep`; it can only be
answered in a sweep. `<rev>` is the revision of the item the line showed: a tick applies
only if the item is still at that revision. Only lines of this shape inside this section
read as ticks, and only at the left margin; the owner's other words (a note after a line,
an indented sub-bullet, prose, a checkbox in another section) are ignored. A box holding anything but those marks
(`[ -]`, `[xx]`, `[✔️]`, `[]`) is an unknown mark, never a tick, so it cannot be read past.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger

HEADING = "## Your three"
LEGEND = "Tick: [x] approve, [-] reject, [>] hold. Unticked lines stay open."
SWEEP = "answer in a sweep"
SEP = " · "
MARKS = {"x": "approve", "X": "approve", "-": "reject", ">": "hold", " ": None}

_ID = "(" + ledger.QUEUE_ID_RE.pattern + ")"
_BULLET = re.compile(r"^[-*+][ \t]+(.*?)[ \t]*$")          # column 0 only: an indented sub-bullet is the owner's own note
_TICK = re.compile(r"^\[([^\]]*)\][ \t]+" + _ID + r"[ \t]+r(\d+)\b[ \t]*(.*)$")
_PLAIN = re.compile(r"^" + _ID + r"[ \t]+r(\d+)\b[ \t]*(.*)$")


def one_line(text):
    """`text` on one line, whitespace collapsed."""
    return " ".join(str(text or "").split())


def format_line(item_id, rev, line, recommendation=None, reason=None, tickable=True):
    """The tick line for one item: boxed when it can be ticked, else ending `· answer in a sweep`."""
    parts = [f"{item_id} r{rev}", one_line(line)]
    if recommendation:
        parts.append(f"recommend {recommendation}: {one_line(reason)}" if reason else f"recommend {recommendation}")
    if not tickable:
        parts.append(SWEEP)
    return ("- [ ] " if tickable else "- ") + SEP.join(parts)


def is_sweep_only(rest):
    """True when a line's text (what `parse_item` calls `rest`) holds the generator's own segment
    `· answer in a sweep`, however much the owner wrote after it. Words in a note of the owner's that
    merely say it ("... I will answer in a sweep") are not that segment."""
    return re.search(re.escape(SEP + SWEEP) + r"(?!\w)", SEP + rest) is not None


def parse_item(text):
    """One list item's text (after its bullet) read as a tick line, or None.

    A dict of `id`, `rev`, `mark` (what is in the box, however long; None for a line without one),
    `verdict` (approve, reject, hold; None when blank or not a mark we know), `boxed`,
    `rest` (what follows the revision, the leading separator dropped)."""
    text = text.strip()
    m = _TICK.match(text)
    boxed = bool(m)
    if m:
        mark, item_id, rev, rest = m.group(1), m.group(2), m.group(3), m.group(4)
    else:
        m = _PLAIN.match(text)
        if not m:
            return None
        mark, (item_id, rev, rest) = None, m.groups()
    rest = rest.strip()
    if rest.startswith("·"):
        rest = rest[1:].strip()
    return {"id": item_id, "rev": int(rev), "mark": mark, "verdict": MARKS.get(mark) if boxed else None,
            "boxed": boxed, "rest": rest}


def section_lines(text):
    """The lines of the `## Your three` section: after its heading, up to the next `## `
    heading or the closing `---` rule. Empty when the note has none."""
    out, inside = [], False
    for ln in text.split("\n"):
        if inside:
            if ln.startswith("## ") or ln.strip() == "---":
                break
            out.append(ln)
        elif ln.strip() == HEADING:
            inside = True
    return out


def parse(text):
    """The tick lines of a briefing note (`parse_item` dicts, in order), from its Your three section only."""
    out = []
    for ln in section_lines(text):
        m = _BULLET.match(ln)
        item = parse_item(m.group(1)) if m else None
        if item:
            out.append(item)
    return out


def for_typography(text):
    """`text` with the `## Your three` section reduced to what the model wrote there, for the typography checks.

    A tick line keeps everything but its ` · ` separators (the format joins its parts by a middle dot, so the dot
    is not a slip, but the words between are the model's and are still judged). The legend stays as it is. Every
    other line in the section is the owner's own (a note under a tick, a sub-bullet, free prose) and is blanked.
    Lines outside the section are untouched."""
    out, inside = [], False
    for ln in text.split("\n"):
        if inside and (ln.startswith("## ") or ln.strip() == "---"):
            inside = False
        elif inside:
            m = _BULLET.match(ln)
            if m and parse_item(m.group(1)):
                ln = ln.replace(SEP, " ")
            elif ln.strip() != LEGEND:
                ln = ""
        elif ln.strip() == HEADING:
            inside = True
        out.append(ln)
    return "\n".join(out)
