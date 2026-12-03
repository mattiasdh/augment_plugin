"""The prepared-decision item of the vault queue, parsed and rendered. Imported by `sweep_queue.py`, never run.

A queue item is the bullet `- <ID> | <text> | <ask>` in the curated tail of
`augment_wiki/verify-queue.md`. A prepared item carries indented sub-lines under that
bullet: its fields in this order, then its history, oldest first:

    - CV-261204-1 | `a-note` with `b-note` | Tag or dismiss.
      - rev: 2
      - state: open
      - recommendation: approve: both rest on the same mechanism
      - on-approve: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/apply_keywords.py" . ...`
      - on-reject: none
      - signals: age=3 blocks=yes settles=1
      - **2026-12-04 (VERIFY, person): held** tick r2. after the meeting
      - **2026-12-05 (sweep_queue): approve failed** sweep r2. `cmd` exited 1: last lines
      - **2026-12-06 (VERIFY, person):** approve, sweep r2. a note

- `rev`: the revision, from 1; every change to what answering does bumps it.
- `state`: `open`, `held`, `pending-rebuild` or `resolved` (`ledger.item_state` reads it).
- `recommendation`: `approve|hold|reject: <one sentence why>`.
- `on-approve`: one line per shell command, each a code span, run in order from the vault
  root; or the one line `queue for rebuild: <note path> -- <instruction>`.
- `on-reject`: one line per command, or `none`.
- `signals`: `age=<days> blocks=<yes|no> settles=<n>`, inputs to ranking, not the ranking.

History lines are answers (the `(VERIFY, person)` stamp `ledger.py` parses, then the
verdict, the channel and the revision answered), failures (`(sweep_queue): <verdict>
failed`, never an answer) and `**Resolved YYYY-MM-DD:** <note>`. A legacy item has no
sub-lines; its stamps sit on its first line, and it is read as revision 1.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger

VERDICTS = ("approve", "hold", "reject")
CHANNELS = ("tick", "sweep")
REBUILD = "queue for rebuild:"
SUB = "  - "

_FIELD = re.compile(r"^[ \t]+[-*+][ \t]+(rev|state|recommendation|on-approve|on-reject|signals):[ \t]*(.*?)[ \t]*$")
_ANSWER = re.compile(r"\*\*(\d{4}-\d{2}-\d{2}) \(VERIFY, person\)(?:: held\*\* |:\*\* (approve|reject), )"
                     r"(tick|sweep) r(\d+)\.")
_RESOLVED = re.compile(r"\*\*Resolved (\d{4}-\d{2}-\d{2})")
_SIGNALS = re.compile(r"age=(\d+) blocks=(yes|no) settles=(\d+)")
_TAIL_STAMP = re.compile(r"\s\*\*(?:\d{4}-\d{2}-\d{2}|Resolved)\b.*$")


class ItemError(ValueError):
    """A prepared field that does not parse; nothing was written."""


# ---- field values ----

def code_span(cmd):
    """`cmd` as a Markdown code span, its fence longer than any backtick run inside it."""
    runs = [len(r) for r in re.findall(r"`+", cmd)]
    if not runs:
        return f"`{cmd}`"
    fence = "`" * (max(runs) + 1)
    return f"{fence} {cmd} {fence}"


def uncode(value):
    """The command inside a code span written by `code_span` (a bare value as it is)."""
    m = re.fullmatch(r"(`+)(.*?)\1", value)
    if not m:
        return value
    inner = m.group(2)
    if len(inner) >= 2 and inner[0] == " " and inner[-1] == " " and inner.strip():
        inner = inner[1:-1]
    return inner


def check_command(cmd, what):
    """A one-line shell command, stripped; empty or multi-line refused."""
    c = str(cmd).strip()
    if not c or "\n" in c or "\r" in c:
        raise ItemError(f"{what} must be one non-empty line: {cmd!r}")
    return c


def parse_rebuild(value):
    """(note path, instruction) of `queue for rebuild: <note path> -- <instruction>`."""
    rest = value[len(REBUILD):].strip()
    path, sep, instruction = rest.partition(" -- ")
    if not sep or not path.strip() or not instruction.strip():
        raise ItemError(f"on-approve rebuild must read `{REBUILD} <note path> -- <instruction>`: {value!r}")
    return path.strip(), instruction.strip()


def parse_on_approve(values):
    """(commands, rebuild) from `--on-approve` values: commands, or exactly one rebuild line."""
    values = [check_command(v, "--on-approve") for v in values]
    rebuilds = [v for v in values if v.startswith(REBUILD)]
    if rebuilds:
        if len(values) != 1:
            raise ItemError(f"`{REBUILD}` is the whole on-approve: no commands beside it")
        return [], parse_rebuild(rebuilds[0])
    if any(v == "none" for v in values):
        raise ItemError("on-approve cannot be `none`: leave it out instead")
    return values, None


def parse_on_reject(values):
    """The `--on-reject` commands; `none` (alone) means no command: []."""
    values = [check_command(v, "--on-reject") for v in values]
    if "none" in values:
        if len(values) != 1:
            raise ItemError("on-reject `none` stands alone")
        return []
    return values


def parse_recommendation(verdict, reason):
    """(verdict, reason) checked: the verdict one of approve, hold, reject; the reason one line."""
    if verdict not in VERDICTS:
        raise ItemError(f"--recommendation must be one of {', '.join(VERDICTS)}")
    reason = re.sub(r"\s*\n\s*", " ", str(reason or "")).strip()
    if not reason:
        raise ItemError("a recommendation needs its --reason, one sentence why")
    return verdict, reason


def parse_signals(value):
    """`age=<days> blocks=<yes|no> settles=<n>`, whitespace normalised; anything else refused."""
    v = " ".join(str(value).split())
    if not _SIGNALS.fullmatch(v):
        raise ItemError(f"--signals must read `age=<days> blocks=<yes|no> settles=<n>`: {value!r}")
    return v


def signals_dict(value):
    """The signals line as {"age": int, "blocks": "yes"|"no", "settles": int}, or None."""
    m = _SIGNALS.fullmatch(value or "")
    return {"age": int(m.group(1)), "blocks": m.group(2), "settles": int(m.group(3))} if m else None


def answer_stamp(day, verdict, channel, rev, note=""):
    """The history text of an answer: the `(VERIFY, person)` stamp, verdict, channel and revision."""
    if verdict == "hold":
        head = f"{ledger.hold_stamp(day)} {channel} r{rev}."
    else:
        head = f"{ledger.note_stamp(day)} {verdict}, {channel} r{rev}."
    return f"{head} {note}" if note else head


def failure_stamp(day, verdict, channel, rev, cmd, how, tail):
    """The history text of a failed command: never an answer, so never a `(VERIFY, person)` stamp."""
    out = f"**{day.isoformat()} (sweep_queue): {verdict} failed** {channel} r{rev}. {code_span(cmd)} {how}"
    return f"{out}: {tail}" if tail else out


# ---- the item ----

class Item:
    """One queue entry's lines, read as a prepared decision (a legacy entry reads as rev 1, unprepared)."""

    def __init__(self, lines):
        self.first = lines[0]
        self.rev = None
        self.state_line = None
        self.recommendation = None
        self.on_approve, self.rebuild = [], None
        self.on_reject = None
        self.signals = None
        self.history = []
        for line in lines[1:]:
            m = _FIELD.match(line)
            if not m:
                self.history.append(line)
                continue
            key, value = m.group(1), m.group(2)
            if key == "rev" and value.isdigit():
                self.rev = int(value)
            elif key == "state":
                self.state_line = value
            elif key == "recommendation":
                verdict, _, reason = value.partition(":")
                self.recommendation = (verdict.strip(), reason.strip())
            elif key == "on-approve":
                if value.startswith(REBUILD):
                    try:
                        self.rebuild = parse_rebuild(value)
                    except ItemError:              # a hand-broken line: kept, never run
                        self.history.append(line)
                else:
                    self.on_approve.append(uncode(value))
            elif key == "on-reject":
                self.on_reject = (self.on_reject or []) + ([] if value == "none" else [uncode(value)])
            elif key == "signals":
                self.signals = value
            else:
                self.history.append(line)

    # ---- reading ----

    @property
    def prepared(self):
        """True when the item carries prepared lines (a `rev:` line)."""
        return self.rev is not None

    @property
    def current_rev(self):
        """The revision a tick must match: the `rev:` line, 1 for a legacy item."""
        return self.rev if self.rev is not None else 1

    @property
    def text(self):
        """The whole entry as one string."""
        return "\n".join(self.render())

    @property
    def state(self):
        """open, held, pending-rebuild or resolved (`ledger.item_state`)."""
        return ledger.item_state(self.text)

    def parts(self):
        """(id, text, ask, trailing stamps) of the first line."""
        body = re.sub(r"^\s*(?:\d+\.|[-*+])\s+", "", self.first)
        if body.startswith("~~"):
            body = body[2:]
        m = _TAIL_STAMP.search(body)
        tail = m.group(0).strip() if m else ""
        body = body[:m.start()] if m else body
        bits = [b.strip() for b in body.split("|", 2)]
        bits += [""] * (3 - len(bits))
        return bits[0], bits[1], bits[2].rstrip("~").strip(), tail

    def answers(self):
        """Every answer recorded on the item, oldest first: dicts of date, verdict, channel, rev."""
        return [{"date": m.group(1), "verdict": m.group(2) or "hold", "channel": m.group(3), "rev": int(m.group(4))}
                for m in _ANSWER.finditer(self.text)]

    def summary(self):
        """How the item was settled, for "already settled: ...": the deciding answer, else the
        resolution date, else the latest hold."""
        answers = self.answers()
        decisive = [a for a in answers if a["verdict"] != "hold"]
        if decisive:
            a = decisive[-1]
        else:
            resolved = _RESOLVED.findall(self.text)
            if resolved:
                return f"resolved {resolved[-1]}"
            if not answers:
                return "resolved" if self.state == "resolved" else self.state
            a = answers[-1]
        out = f"{a['verdict']}, {a['channel']} r{a['rev']} on {a['date']}"
        return out + " (pending rebuild)" if self.state == "pending-rebuild" else out

    def approve_kind(self):
        """What approving does: `commands`, `rebuild` or `none` (approve only in a sweep)."""
        return "rebuild" if self.rebuild else ("commands" if self.on_approve else "none")

    def as_dict(self):
        """The item for `list --json` and `ranked --json`."""
        id_, text, ask, _ = self.parts()
        rec = self.recommendation or (None, None)
        return {"id": id_, "rev": self.current_rev, "state": self.state, "text": text, "ask": ask,
                "recommendation": rec[0], "reason": rec[1], "approve": self.approve_kind(),
                "on_approve": list(self.on_approve),
                "rebuild": {"note": self.rebuild[0], "instruction": self.rebuild[1]} if self.rebuild else None,
                "on_reject": None if self.on_reject is None else list(self.on_reject),
                "signals": signals_dict(self.signals), "tickable": self.approve_kind() != "none",
                "answers": self.answers(), "line": self.first}

    # ---- writing ----

    def render(self):
        """The entry's lines: the first line, the fields in order, then the history."""
        out = [self.first]
        if self.rev is not None:
            out.append(f"{SUB}rev: {self.rev}")
        if self.state_line is not None:
            out.append(f"{SUB}state: {self.state_line}")
        if self.recommendation:
            out.append(f"{SUB}recommendation: {self.recommendation[0]}: {self.recommendation[1]}")
        if self.rebuild:
            out.append(f"{SUB}on-approve: {REBUILD} {self.rebuild[0]} -- {self.rebuild[1]}")
        out += [f"{SUB}on-approve: {code_span(c)}" for c in self.on_approve]
        if self.on_reject is not None:
            out += [f"{SUB}on-reject: {code_span(c)}" for c in self.on_reject] or [f"{SUB}on-reject: none"]
        if self.signals:
            out.append(f"{SUB}signals: {self.signals}")
        return out + self.history

    def record(self, text, state=None):
        """Append a history line and, when given, set the state."""
        self.history.append(SUB + text)
        if state is not None:
            self.state_line = state

    def set_first(self, text=None, ask=None):
        """Rewrite the first line's text or ask, keeping its id and any trailing stamps."""
        id_, old_text, old_ask, tail = self.parts()
        line = f"- {id_} | {text if text is not None else old_text} | {ask if ask is not None else old_ask}"
        self.first = f"{line} {tail}" if tail else line
