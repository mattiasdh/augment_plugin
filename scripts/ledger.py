"""The one writer of the vault's ledger: build, validate and append entries.

A module, not a command. Every script that writes `augment_wiki/history.jsonl`
imports it, and so does the Tier 2 runner, which is why it is stdlib-only (no
PyYAML, no `_gen_util`) and runs on Python 3.9.

Validation is **strict on write, lenient on read**. A new line must meet the shape
its kind has in `schema/write-profile.json`, the one definition the connector reads
too, so a phone write and a Code session refuse the same things. The ledger is
never rewritten, so lines already in it are read against the legacy schemas
(`schema/history-entry.json`, `schema/index-entry.json`), never against this one.

    validate(entry)          every problem, [] when valid
    append(vault, entries)   all or nothing: one write, flushed and fsynced, under a lock
    source_entry(...), wiki_entry(...), run_marker(...)   builders
    promotion_state(vault)   the last promotion line per id
    queue_id(...), QUEUE_ID_RE, GATE_ID_RE                the queue-id grammar
    item_is_struck(...), item_is_held(...), item_state(...) a queue item's state, as `sweep_queue.py` writes it
"""
import json
import os
import re
import time

PROFILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "schema", "write-profile.json")
with open(PROFILE_PATH, encoding="utf-8") as _f:
    PROFILE = json.load(_f)
PROFILE_VERSION = PROFILE["version"]

HISTORY = os.path.join("augment_wiki", "history.jsonl")
INDEX = os.path.join("augment_wiki", "index.jsonl")
PENDING = os.path.join("augment_wiki", "history.pending")
LOCK = os.path.join("augment_wiki", ".ledger.lock")
LOCK_STALE = 60.0      # seconds after which a lock left by a dead writer is broken
LOCK_WAIT = 10.0       # seconds to wait for a live writer before refusing

# The weekly sweep's run marker: `verify_run` is the kind written before the rename and stays
# readable; new closes write `sweep_run`. Every reader of "the last sweep" tests membership here.
SWEEP_KINDS = ("verify_run", "sweep_run")
TOOLING_KINDS = set(PROFILE["kinds"]["tooling"]["enums"]["kind"])
_FORMATS = {name: re.compile(p) for name, p in PROFILE["formats"].items()}


class LedgerError(Exception):
    """Refused: nothing was written. `.problems` lists every reason."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


# ---- validation ----

def infer_kind(entry):
    """Which profile kind an entry is checked against: source, wiki, run, event, tooling or promotion."""
    if not isinstance(entry, dict):
        return "source"
    if "event" in entry:
        return "event"
    kind = entry.get("kind")
    if isinstance(kind, str) and kind.endswith("_run"):
        return "run"
    if isinstance(kind, str) and kind in TOOLING_KINDS:
        return "tooling"
    if kind == "promotion":
        return "promotion"
    if str(entry.get("id", "")).startswith("augment_wiki/"):
        return "wiki"
    return "source"


def _type_problem(key, value, typ):
    if typ == "any":
        return None
    if typ == "string":
        ok = isinstance(value, str)
    elif typ == "text":
        if isinstance(value, str) and value.strip():
            return None
        return f"{key} must be a non-empty string, got {value!r}"
    elif typ in _FORMATS:
        ok = isinstance(value, str) and bool(_FORMATS[typ].fullmatch(value))
    elif typ == "count":            # 1.0 counts, as Number.isInteger says after JSON.parse
        ok = (not isinstance(value, bool) and isinstance(value, (int, float))
              and float(value).is_integer() and value >= 0)
    elif typ == "true":
        ok = value is True
    elif typ == "string[]":
        ok = isinstance(value, list) and all(isinstance(v, str) for v in value)
    elif typ == "object":
        ok = isinstance(value, dict)
    elif typ == "object[]":
        ok = isinstance(value, list) and all(isinstance(v, dict) for v in value)
    else:
        return f"{key}: the profile names an unknown type {typ!r}"
    return None if ok else f"{key} must be {typ}, got {value!r}"


def _check(entry, spec, kind, prefix=""):
    """Every problem with `entry` against one table of the profile."""
    problems = []
    required = dict(spec.get("required", {}))
    optional = dict(spec.get("optional", {}))
    rules = [r for r in spec.get("when", [])
             if all(entry.get(k) in vs for k, vs in r["if"].items())]
    forbidden = dict(spec.get("forbidden", {}))
    patterns = dict(spec.get("patterns", {}))
    for rule in rules:
        patterns.update(rule.get("patterns", {}))
        cond = " and ".join(f"{k} is {' or '.join(vs)}" for k, vs in rule["if"].items())
        for key in rule.get("optional", []):
            if key in required:
                optional[key] = required.pop(key)
        for key in rule.get("forbidden", []):
            required.pop(key, None)
            forbidden[key] = f"{key} is not written when {cond}"
        for key in rule.get("required", []):
            if key not in entry:
                problems.append(f"{prefix}missing required key {key!r} (required when {cond})")
    for key, typ in required.items():
        if key not in entry:
            problems.append(f"{prefix}missing required key {key!r}")
        else:
            p = _type_problem(prefix + key, entry[key], typ)
            if p:
                problems.append(p)
    for key, typ in optional.items():
        if key in entry:
            p = _type_problem(prefix + key, entry[key], typ)
            if p:
                problems.append(p)
    for key, reason in forbidden.items():
        if key in entry:
            problems.append(prefix + reason)
    if not spec.get("open", False):
        allowed = set(spec.get("required", {})) | set(spec.get("optional", {}))
        for key in entry:
            if key not in allowed and key not in forbidden:
                problems.append(f"{prefix}unexpected key {key!r} for a {kind} entry")
    for key, values in spec.get("enums", {}).items():
        if key in entry and entry[key] not in values:
            problems.append(f"{prefix}{key}: {entry[key]!r} is not one of {values}")
    for key, pattern in patterns.items():
        value = entry.get(key)
        for v in (value if isinstance(value, list) else [value]):
            if isinstance(v, str) and not re.fullmatch(pattern, v):
                problems.append(f"{prefix}{key}: {v!r} does not match {pattern}")
    if spec.get("from_id"):
        m = re.fullmatch(spec["patterns"]["id"], entry["id"]) if isinstance(entry.get("id"), str) else None
        if m:
            for key, template in spec["from_id"].items():
                want = template.format(**m.groupdict())
                if key in entry and entry[key] != want:
                    problems.append(f"{prefix}{key}: {entry[key]!r} does not match the id, expected {want!r}")
    for key, item_spec in spec.get("items", {}).items():
        value = entry.get(key)
        if isinstance(value, dict):
            problems += _check(value, item_spec, kind, f"{prefix}{key}: ")
        elif isinstance(value, list):
            for n, item in enumerate(value):
                if isinstance(item, dict):
                    problems += _check(item, item_spec, kind, f"{prefix}{key}[{n}]: ")
    return problems


def validate(entry, kind=None):
    """Every problem with a new ledger line, as strings; [] when it may be written."""
    if not isinstance(entry, dict):
        return ["entry is not a JSON object"]
    kind = kind or infer_kind(entry)
    spec = PROFILE["kinds"].get(kind)
    if spec is None:
        return [f"unknown entry kind {kind!r}; the profile knows {sorted(PROFILE['kinds'])}"]
    return _check(entry, spec, kind)


# ---- reading ----

def _jsonl(path):
    """(line number, entry) for each parseable line; a torn line is skipped here."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                try:
                    yield n, json.loads(line)
                except ValueError:
                    continue


def read_index(vault):
    """The compacted index as {id: last entry}. A missing index is empty."""
    out = {}
    for _, e in _jsonl(os.path.join(vault, INDEX)):
        if isinstance(e, dict) and "id" in e:
            out[e["id"]] = e
    return out


def _ledger_ids(vault):
    return {e.get("id") for _, e in _jsonl(os.path.join(vault, HISTORY)) if isinstance(e, dict)}


def current_entry(vault, id):
    """The last entry for an id, compacted or not: index, then history, then history.pending/.

    The index lags the ledger until the next compaction, so building a new line from
    the index alone would quietly revert a newer state (a note marked #stale since,
    or minted and not yet compacted). Later files win, in compaction's own order.
    """
    paths = [os.path.join(vault, INDEX), os.path.join(vault, HISTORY)]
    pending = os.path.join(vault, PENDING)
    if os.path.isdir(pending):
        paths += [os.path.join(pending, f) for f in sorted(os.listdir(pending)) if f.endswith(".jsonl")]
    last = None
    for p in paths:
        for _, e in _jsonl(p):
            if isinstance(e, dict) and e.get("id") == id:
                last = e
    return last


def promotion_state(vault):
    """Where each promotion pair stands: {id: last promotion line}, replayed from history.jsonl.

    Promotion lines are never projected into the index, so the ledger is the only place to read
    them. Later lines win; other kinds are ignored."""
    out = {}
    for _, e in _jsonl(os.path.join(vault, HISTORY)):
        if isinstance(e, dict) and e.get("kind") == "promotion" and isinstance(e.get("id"), str):
            out[e["id"]] = e
    return out


# ---- appending ----

def _acquire(path):
    deadline = time.time() + LOCK_WAIT
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(path) > LOCK_STALE:
                    os.unlink(path)
                    continue
            except FileNotFoundError:
                continue
            if time.time() >= deadline:
                raise LedgerError([f"ledger is locked by another writer ({path}); "
                                   f"retry, or remove it if no writer is running"])
            time.sleep(0.05)
            continue
        os.write(fd, f"{os.getpid()} {time.strftime('%Y-%m-%d %H:%M:%S')}\n".encode())
        os.close(fd)
        return


def append(vault, entries):
    """Append entries to the ledger, all or none.

    Every entry is validated first and any problem refuses the whole call, naming
    each one, with nothing written. Otherwise the lines go out in one write, flushed
    and fsynced, under `augment_wiki/.ledger.lock`, which is removed afterwards
    whatever happens. A tail left torn by an earlier crash gets a newline first, so
    the torn line stays on its own and compaction can name it.
    """
    entries = list(entries)
    problems = []
    for n, e in enumerate(entries, 1):
        label = e.get("id", "no id") if isinstance(e, dict) else "not an object"
        problems += [f"entry {n} ({label}): {p}" for p in validate(e)]
    if problems:
        raise LedgerError(problems)
    if not entries:
        return
    data = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries).encode("utf-8")
    path = os.path.join(vault, HISTORY)
    lock = os.path.join(vault, LOCK)
    _acquire(lock)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            size = os.fstat(fd).st_size
            if size:
                with open(path, "rb") as f:
                    f.seek(size - 1)
                    if f.read(1) != b"\n":
                        data = b"\n" + data
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        try:
            os.unlink(lock)
        except FileNotFoundError:
            pass


# ---- builders ----

def source_entry(id, kind, hash, status, processed, produced, note=None, renamed_to=None):
    """A source line: its path, kind, content hash, status, processed date and the notes it produced."""
    e = {"id": id, "kind": kind, "hash": hash, "status": status, "processed": processed,
         "produced": list(produced)}
    if note is not None:
        e["note"] = note
    if renamed_to is not None:
        e["renamed_to"] = renamed_to
    return e


_FM_KEY = re.compile(r"^(type|kind|status):\s*(.*)$")
_FM_AT = re.compile(r"^\s+at:\s*(\d{4}-\d{2}-\d{2})")


def _note_facts(path):
    """type, kind, status, compiled date and H1 title read from a wiki note without PyYAML."""
    facts = {}
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return facts
    body = 0
    if lines and lines[0].strip() == "---":
        for i, line in enumerate(lines[1:], 1):
            if line.strip() == "---":
                body = i + 1
                break
            m = _FM_KEY.match(line)
            if m:
                facts[m.group(1)] = re.sub(r'[\[\]"\']', "", m.group(2)).strip()
            m = _FM_AT.match(line)
            if m:
                facts["compiled"] = m.group(1)
    for line in lines[body:]:
        if line.startswith("# "):
            facts["title"] = line[2:].strip()
            break
    return facts


# Keys a write states for itself, never carried from the note's previous line.
_PER_WRITE = ("note", "auto", "run", "prev", "aliases", "rewrote")


def wiki_entry(vault, rel, note, auto=False, run=None, **overrides):
    """A wiki-note line built from the note's current entry (see `current_entry`).

    Carries the note's state (every key the profile knows for a wiki entry) and
    drops what belonged to the previous write (`note`, `auto`, `run`, `prev`, `aliases`, `rewrote`) and
    what the index only projects (`used`). A note with no entry anywhere in the
    ledger is read from its own frontmatter. The title falls back to the note's
    H1, never to "". `overrides` are applied last; an override of None removes the key.
    """
    rel = rel.replace(os.sep, "/")
    base = current_entry(vault, rel)
    path = os.path.join(vault, rel)
    if base is None:                       # no ledger line for it yet
        facts = _note_facts(path)
        base = {"id": rel, "type": facts.get("type"), "kind": facts.get("kind"),
                "status": facts.get("status") or "#current", "compiled": facts.get("compiled"),
                "compiled_from": [], "flags": 0}
    spec = PROFILE["kinds"]["wiki"]
    known = list(spec["required"]) + list(spec["optional"])
    entry = {k: base[k] for k in known if k not in _PER_WRITE and base.get(k) not in (None, "")}
    entry["id"] = rel
    if not entry.get("title"):
        title = _note_facts(path).get("title")
        if title:
            entry["title"] = title
    if note:
        entry["note"] = note
    if auto:
        entry["auto"] = True
    if run:
        entry["run"] = run
    for k, v in overrides.items():
        if v is None:
            entry.pop(k, None)
        else:
            entry[k] = v
    return entry


def run_marker(vault, op, ran, **fields):
    """A run marker `<op>-run-<date>`, lettered b, c, ... when the ledger already holds that id."""
    base = f"{op}-run-{ran[:10]}"
    taken = _ledger_ids(vault)
    for suffix in [""] + [chr(c) for c in range(ord("b"), ord("z") + 1)]:
        if base + suffix not in taken:
            break
    else:
        raise LedgerError([f"no free run-marker id left for {base}"])
    entry = {"id": base + suffix, "kind": f"{op}_run", "ran": ran}
    for k in fields:
        if k in entry:
            raise ValueError(f"run_marker sets {k!r} itself")
    entry.update(fields)
    return entry


# ---- queue ids ----

QUEUE_TYPES = ("Q", "CV", "MB", "RM", "SL", "PR")   # PR: a promotion to aa; not a gate
GATE_TYPES = ("CV", "MB", "RM", "SL")
# New ids are <TYPE>-YYMMDD-n; the legacy forms Q-MMDD-n and <TYPE>-YYYY-MM-DD-n stay valid.
_DAY = r"(?:\d{4}-\d{2}-\d{2}|\d{6}|\d{4})"
QUEUE_ID_RE = re.compile(r"\b(?:%s)-%s-\d+(?![\w-])" % ("|".join(QUEUE_TYPES), _DAY))
GATE_ID_RE = re.compile(r"\b(?:%s)-%s-\d+(?![\w-])" % ("|".join(GATE_TYPES), _DAY))


def queue_id(type_, day, existing):
    """The next new-form queue id for this type and day: one past the highest already used."""
    if type_ not in QUEUE_TYPES:
        raise ValueError(f"queue type {type_!r} is not one of {QUEUE_TYPES}")
    prefix = f"{type_}-{day.strftime('%y%m%d')}-"
    used = [int(i[len(prefix):]) for i in existing if i.startswith(prefix) and i[len(prefix):].isdigit()]
    return f"{prefix}{max(used, default=0) + 1}"


# ---- queue item state ----
#
# A queue item is one bullet in the curated tail of augment_wiki/verify-queue.md:
# `- <ID> | <text> | <ask>` followed by stamped notes. `sweep_queue.py` writes the notes below;
# the legacy items the person and the sweeps wrote by hand carry the same stamp.

_BULLET = r"(?:\d+\.|[-*+])\s+"
_STAMP = re.compile(r"\*\*(\d{4}-\d{2}-\d{2}) \(VERIFY, person\)(:\*\*|: held\*\*)")
_HOLD_WORD = re.compile(r"\W*(?:held|hold)\b", re.I)


ITEM_STATES = ("open", "held", "pending-rebuild", "resolved")
_STATE_LINE = re.compile(r"(?m)^[ \t]+(?:[-*+])[ \t]+state:[ \t]*(%s)[ \t]*$" % "|".join(ITEM_STATES))


def hold_stamp(day):
    """The machine-readable hold marker for `day` (a date): `**YYYY-MM-DD (VERIFY, person): held**`."""
    return f"**{day.isoformat()} (VERIFY, person): held**"


def note_stamp(day):
    """The stamp of a plain answer, `**YYYY-MM-DD (VERIFY, person):**`."""
    return f"**{day.isoformat()} (VERIFY, person):**"


def item_is_struck(line):
    """True when a queue item's first line is struck through: `- ~~...~~ **Resolved ...**`.

    The item text opens with `~~` (after the bullet) and a closing `~~` follows. A struck
    item is resolved history, never outstanding."""
    m = re.match(r"\s*(?:%s)?(.*)" % _BULLET, line)
    rest = m.group(1).lstrip() if m else line
    return rest.startswith("~~") and "~~" in rest[2:]


def item_is_held(text):
    """True when the person's latest stamped note on this item answered hold.

    `text` is the item's whole entry (its first line and any continuation). A prepared
    item carries a `state:` line, and that line decides (`item_state`). Otherwise the newest
    stamp decides, so an item held weeks ago and asked again is open again. A stamp is
    the marker `sweep_queue.py hold` writes (`**YYYY-MM-DD (VERIFY, person): held** <note>`), or,
    for the legacy items, `**YYYY-MM-DD (VERIFY, person):** <note>` whose note opens with
    `hold` or `held`. A struck item is not held; it is resolved."""
    if item_is_struck(text.lstrip().splitlines()[0] if text.strip() else ""):
        return False
    states = _STATE_LINE.findall(text)
    if states:
        return states[-1] == "held"
    stamps = list(_STAMP.finditer(text))
    if not stamps:
        return False
    last = stamps[-1]
    if last.group(2) == ": held**":
        return True
    return bool(_HOLD_WORD.match(text[last.end():]))


def item_state(text):
    """The state of a queue item: `open`, `held`, `pending-rebuild` or `resolved`.

    A struck item is resolved. A prepared item (one `sweep_queue.py add` or `update` gave
    prepared lines) carries an indented `- state: <state>` line, which decides. A legacy
    item is held when `item_is_held` says so, else open. Only `open` awaits the person:
    held and pending-rebuild are answered."""
    first = text.lstrip().splitlines()[0] if text.strip() else ""
    if item_is_struck(first):
        return "resolved"
    states = _STATE_LINE.findall(text)
    if states:
        return states[-1]
    return "held" if item_is_held(text) else "open"
