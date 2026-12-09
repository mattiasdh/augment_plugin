#!/usr/bin/env python3
"""The facts behind the morning briefing (skills/brief), as JSON. Reads, never writes.

What happened in the vault over a window, read from git and the vault's own files, so
the model writing the briefing judges and phrases but never has to dig:

- every commit by kind (the person's own edits in Obsidian or on mobile, and the system's
  CAPTURE, WRITE, COMMENT, MEMORY, DREAM, SWEEP, PROCESS, MINT, RECORD commits);
- the notes the person changed, grouped by project or context as the sources view groups
  them, each with the lines they added (frontmatter left out), the checkboxes added or
  ticked, and the added lines that read like an action (an owner alias from config, or an
  action word in NL, FR or EN) flagged as candidates;
- captures, comments and corrections written into the source layer by Claude;
- memory cards added, updated or superseded, and skill memories rewritten;
- the nightly runs in the window, and the items in the review queue awaiting the person;
- session records created or updated in the window.

The window runs from yesterday 00:00 to now, so a briefing always covers the whole of
the day before even when one was already written during it; when the previous briefing
(`window_until:` in augment_wiki/view/briefing.md) ended earlier than that, within seven
days, the window reaches back to it so missed days are not lost. Times are read in `briefing.timezone` (UTC unless config.yaml names one). `--date D` reads one calendar day.

Midnight edge: item-id dates (`CV-261204-1`) come from the machine clock (UTC in the nightly routine), ranking and briefing dates use `briefing.timezone`, so an item minted
just after local midnight can carry the previous UTC date.

    gen_briefing.py <vault> [--date YYYY-MM-DD | --since ISO --until ISO]

The review queue's items awaiting the person (`queue_awaiting_person`) are the open ones:
held items (an answer already given) and items approved and pending a rebuild are answered
and left out (`ledger.item_state`).

**Your three.** The note ends with the three most important open queue items as tick lines
(`_ticks.py` holds their shape) that the owner ticks in Obsidian and `apply_ticks.py`
applies the next night. The ranking phase of the nightly cycle chooses the three and writes
`augment_wiki/view/briefings/ranking-YYYYMMDD.json` (the briefing morning's date), exactly:

    {"top": [{"id": "CV-261204-1", "rev": 2, "line": "a-note gets Keyword another-note", "tickable": true}],
     "reasons": {"CV-261204-1": "settles two pairs and blocks the relation batch"}}

`top` lists at most three items, most important first (extra entries are ignored). `id` is
an open item's id as `sweep_queue.py ranked` prints it; `rev` is the revision it ranked (an entry
whose item has moved to another revision since is dropped, "changed since ranked", never shown
with a line written for the old one);
`line` is one plain English line naming the proposal (no newline; wikilinks allowed), the
part of the tick line after the id; `tickable` is false when approving needs a conversation
(a split's target notes, a supersession's wording), and is true otherwise. `reasons` maps an
id to one line saying why it is in the three; it is carried to the facts as `why` and is
not written into the tick line. The generator takes the tick line's revision, recommendation
and reason from the queue itself (never from the ranking file), and drops an entry whose item is no longer
open or has changed revision. The `your_three` fact holds `items` (each with its ready-made `tick_line`), `dropped`,
`source` (the newest ranking file dated on or before the morning, since a quiet night skips the ranking phase and
writes none of its own, or null when there is none, with a `note`) and `markdown`: the whole
section, to be written into the note as it stands. It is empty when there are no items,
and then the section is left out.

**The generator never overwrites a briefing.** When the dated file for the morning it would
write already exists, it prints `already written: <path>`, generates nothing and exits 0:
the owner's ticks live in that file, and the tick lines are the only part of a generated
note the owner edits.
Notes declared `#excluded` never appear, and folders listed in `briefing.skip` are left
out (`notes/_assets` and `notes/_pdf` by default). Everything else under the source root
counts, out-of-scope folders included: the briefing is the person's own view of their
day, not a compilation, so the to-do folders scope rules ignore are exactly what it needs.
"""
import _cli
import argparse, datetime, json, os, re, subprocess, sys, urllib.parse
from collections import defaultdict
_cli.help_guard()

import _memory as M
import _queue_items as qi
import _ticks
import ledger
from _gen_util import context_of, load_config, skills_root, split_note
import record_write as R

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbe4904"
VIEW = "augment_wiki/view/briefing.md"          # the index: today's briefing, then every earlier one
DATED = "augment_wiki/view/briefings"           # one file per morning, briefing-YYYYMMDD.md
QUEUE = "augment_wiki/verify-queue.md"
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def dated(root):
    """Every dated briefing, newest first, as vault-relative paths."""
    d = os.path.join(root, DATED)
    if not os.path.isdir(d):
        return []
    names = [f for f in os.listdir(d) if re.fullmatch(r"briefing-\d{8}\.md", f)]
    return [f"{DATED}/{f}" for f in sorted(names, reverse=True)]


def easter(y):
    """Easter Sunday, by the anonymous Gregorian computus."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return datetime.date(y, month, (h + l - 7 * m + 33 * month + 19) % 32)


def holidays(b, year):
    """The days off in a year: `briefing.holidays: BE` gives the Belgian public holidays,
    `briefing.closed` adds the office's own closures (YYYY-MM-DD)."""
    out = set()
    if str(b.get("holidays") or "").upper() == "BE":
        e = easter(year)
        D = datetime.date
        out |= {D(year, 1, 1), e + datetime.timedelta(days=1), D(year, 5, 1), e + datetime.timedelta(days=39),
                e + datetime.timedelta(days=50), D(year, 7, 21), D(year, 8, 15), D(year, 11, 1), D(year, 11, 11),
                D(year, 12, 25)}
    for x in b.get("closed") or []:
        try:
            d = x if isinstance(x, datetime.date) else datetime.date.fromisoformat(str(x))
            if d.year == year:
                out.add(d)
        except ValueError:
            pass
    return out


def _days(b):
    return [str(d).strip().lower()[:3] for d in (b.get("days") or DAYS[:5])]


def briefing_day(day, b):
    """(is a briefing day, why not): a day `briefing.days` lists (mon to fri by default). Holidays and closures
    do not matter here: a briefing is still written on one."""
    days = _days(b)
    if DAYS[day.weekday()] not in days:
        return False, f"{DAYS[day.weekday()]} is not a briefing day (briefing.days: {', '.join(days)})"
    return True, ""


def working(day, b):
    """(is a working day, why not): a day `briefing.days` lists that is no holiday or closure. This is what the
    look-ahead (and so the conductor's calendar window) lands on; the briefing itself ignores holidays."""
    ok, why = briefing_day(day, b)
    if ok and day in holidays(b, day.year):
        return False, f"{day.isoformat()} is a holiday or closure (briefing.holidays, briefing.closed)"
    return ok, why


def look_ahead(morning, b):
    """The briefing morning and the next working day after it (the next day `briefing.days` lists that is no holiday
    or closure), with the heading each gets."""
    nxt = morning + datetime.timedelta(days=1)
    for _ in range(21):
        if working(nxt, b)[0]:
            break
        nxt += datetime.timedelta(days=1)
    head = "Tomorrow" if nxt == morning + datetime.timedelta(days=1) else f"{nxt:%A} {nxt.day} {nxt:%B}"
    return [{"date": morning.isoformat(), "heading": "Today"}, {"date": nxt.isoformat(), "heading": head}]


CALENDAR_STATES = ("ok", "not-attached", "expired", "error")
CLASS = re.compile(r"[a-z0-9_-]{1,40}")
CALENDAR_LINES = {
    "not-attached": "Agenda: the calendar connector is not attached to the nightly routine; "
                    "attach Microsoft 365 in the routine's settings.",
    "expired": "Agenda: the Microsoft 365 sign-in has expired; reconnect it in claude.ai Settings, Connectors.",
    "error": "Agenda: the calendar lookup failed ({cls}); the briefing is complete without it.",
}


def calendar_status(value):
    """`ok | not-attached | expired | error[:<class>]` as (state, class), or None when it is anything else.
    The class is short and plain, so connector error text can never reach the note."""
    state, colon, cls = str(value or "").strip().partition(":")
    if state not in CALENDAR_STATES or (colon and (state != "error" or not CLASS.fullmatch(cls))):
        return None
    return state, cls


def calendar_line(value):
    """The one-line status the page shows for a recorded calendar state; "" for ok or absent (nothing recorded).
    A value that is present but not a state of ours reads as a failure whose class is unknown."""
    st = calendar_status(value)
    if st is None:
        return CALENDAR_LINES["error"].format(cls="unknown") if str(value or "").strip() else ""
    if st[0] == "ok":
        return ""
    return CALENDAR_LINES[st[0]].format(cls=st[1] or "unknown")


def dated_path(day):
    return f"{DATED}/briefing-{day:%Y%m%d}.md"
SYSTEM = re.compile(r"^(CAPTURE|WRITE|COMMENT|CORRECTION|MEMORY|DREAM|SWEEP|VERIFY|PROCESS|MINT|RECORD|USAGE|BRIEF|"
                    r"SWEEP\+PROCESS|VERIFY\+PROCESS|[A-Z][A-Z+]{2,})\b[: ]")
ACTION_WORDS = [
    # EN
    "todo", "to do", "action", "follow up", "check", "send", "ask", "deadline", "asap", "confirm",
    # NL
    "te doen", "actie", "opvolgen", "navragen", "nakijken", "bezorgen", "doorsturen", "sturen", "bellen",
    "nagaan", "bevestigen", "tegen ", "voor vrijdag", "deadline",
    # FR
    "à faire", "a faire", "à prévoir", "a prevoir", "à confirmer", "a confirmer", "à vérifier", "a verifier",
    "vérifier", "envoyer", "rappeler", "relancer", "demander", "transmettre", "pour le ",
]
TASK = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\[( |x|X|/|-)\]\s+(.*)$")
DONE = re.compile(r"(\b(done|ok|fait|gedaan|klaar|réglé|afgehandeld)\b|✓|✔)\W*$", re.I)
BULK = 300            # added lines past which a note is an import, not writing
PER_NOTE = 40          # added lines shown per note; candidates are always kept
TOTAL = 400            # added lines shown across the briefing


def git(root, *args):
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def tzinfo(cfg):
    name = str((cfg.get("briefing") or {}).get("timezone") or "UTC")
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name), name
    except Exception:
        return datetime.timezone.utc, "UTC"


def window(root, cfg, a):
    tz, tzname = tzinfo(cfg)
    now = datetime.datetime.now(tz).replace(second=0, microsecond=0)
    if a.date:
        d = datetime.datetime.strptime(a.date, "%Y-%m-%d").replace(tzinfo=tz)
        return d, d + datetime.timedelta(days=1), tzname, "date"
    if a.since:
        s = datetime.datetime.fromisoformat(a.since)
        u = datetime.datetime.fromisoformat(a.until) if a.until else now
        return (s if s.tzinfo else s.replace(tzinfo=tz)), (u if u.tzinfo else u.replace(tzinfo=tz)), tzname, "given"
    y = (now - datetime.timedelta(days=1)).replace(hour=0, minute=0)
    last = (dated(root) or [VIEW])[0]
    fm, _ = split_note(open(os.path.join(root, last), encoding="utf-8").read()) if os.path.exists(os.path.join(root, last)) else ({}, "")
    prev = fm.get("window_until")
    if prev:
        try:
            p = datetime.datetime.fromisoformat(str(prev))
            p = p if p.tzinfo else p.replace(tzinfo=tz)
            if now - datetime.timedelta(days=7) <= p < y:
                return p, now, tzname, "since the previous briefing, more than a day ago"
        except ValueError:
            pass
    return y, now, tzname, "since yesterday 00:00"


def commits(root, since, until):
    out, cur = [], None
    raw = git(root, "log", f"--since={since.isoformat()}", f"--until={until.isoformat()}", "--no-renames",
              "--name-status", "--pretty=@@%H\t%aI\t%s")
    for ln in raw.splitlines():
        if ln.startswith("@@"):
            sha, at, subj = ln[2:].split("\t", 2)
            m = SYSTEM.match(subj)
            kind = "merge" if subj.startswith("Merge ") else (m.group(1) if m else "person")
            cur = {"sha": sha[:7], "at": at, "kind": kind, "subject": subj, "files": []}
            out.append(cur)
        elif ln.strip() and cur is not None and "\t" in ln:
            st, path = ln.split("\t", 1)
            cur["files"].append((st[0], path))
    return list(reversed(out))      # oldest first


def frontmatter_end(text):
    """The number of leading lines that are frontmatter (0 when none)."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return 0
    for i, l in enumerate(lines[1:], 2):
        if l.strip() == "---":
            return i
    return 0


def diff_lines(root, base, tip, path):
    """(added [(line_no, text)], removed [text]) of one file between two commits, -U0."""
    added, removed, n = [], [], 0
    for ln in git(root, "diff", "-U0", "--no-color", "--no-renames", base, tip, "--", path).splitlines():
        if ln.startswith("@@"):
            m = re.search(r"\+(\d+)", ln)
            n = int(m.group(1)) if m else 0
        elif ln.startswith("+++") or ln.startswith("---"):
            continue
        elif ln.startswith("+"):
            added.append((n, ln[1:]))
            n += 1
        elif ln.startswith("-"):
            removed.append(ln[1:])
    return added, removed


_DONE_DATE = re.compile(r"[ \t]+✅[ \t]*\d{4}-\d{2}-\d{2}[ \t]*$")
_BOX_DONE = re.compile(r"^([ \t]*(?:[-*+]|\d+\.)[ \t]+\[)[xX](\])")


def line_ref(path, line):
    """`<path>#<hash>`: the done reference of one source line, as the connector's briefing_done
    reads it (connector/src/briefing.ts lineHash). The hash is of the line as it reads undone,
    so ticking it keeps the reference."""
    import hashlib
    s = _BOX_DONE.sub(r"\1 \2", _DONE_DATE.sub("", line.rstrip("\r"))).strip()
    return f"{path}#{hashlib.sha256(s.encode('utf-8')).hexdigest()[:12]}"


def norm_task(t):
    return re.sub(r"\s+", " ", re.sub(r"[⏫🔼🔽📅⏳🛫✅➕🔁].*$", "", t)).strip().lower()


def marker_rx(cfg):
    b = cfg.get("briefing") or {}
    aliases = [str(x) for x in (b.get("owner_aliases") or [cfg.get("author") or ""]) if str(x).strip()]
    words = [str(x) for x in (b.get("action_words") or ACTION_WORDS)]
    alias = r"(?<![\w])(" + "|".join(re.escape(x) for x in aliases) + r")(?![\w])" if aliases else r"(?!x)x"
    word = r"(?<![\w])(" + "|".join(re.escape(w.strip()) for w in words if w.strip()) + r")"
    return re.compile(alias, re.I), re.compile(word, re.I), re.compile(r"(→|->|=>|\?\s*$)")


def _new(root, base, p):
    return subprocess.run(["git", "cat-file", "-e", f"{base}:{p}"], cwd=root, capture_output=True).returncode != 0


def note_changes(root, cfg, base, tip, paths, rx):
    alias_rx, word_rx, arrow_rx = rx
    out = []
    for p in sorted(paths):
        try:
            text = subprocess.run(["git", "show", f"{tip}:{p}"], cwd=root, capture_output=True).stdout.decode("utf-8", "replace")
        except Exception:
            text = ""
        if not text:
            continue                                       # deleted in the window
        fm, _ = split_note(text)
        if "#excluded" in str(fm.get("augment", "")):
            continue
        fe = frontmatter_end(text)
        added, removed = diff_lines(root, base, tip, p)
        added = [(n, t) for n, t in added if n > fe and t.strip() and t.strip() != "---"]
        if not added:
            continue
        if len(added) > BULK:
            # An import (a converted PDF, a pasted table), not a day's writing: listed, never mined.
            out.append({"path": p, "status": "added" if _new(root, base, p) else "changed", "added_lines": len(added),
                        "bulk": True, "tasks_new": [], "tasks_done": [], "action_candidates": [], "lines": []})
            continue
        gone = {norm_task(m.group(2)) for t in removed for m in [TASK.match(t)] if m and m.group(1) == " "}
        tasks_new, tasks_done, cands, lines = [], [], [], []
        for n, t in added:
            m = TASK.match(t)
            if m:
                if m.group(1) == " ":
                    tasks_new.append({"line": n, "text": m.group(2).strip(), "ref": line_ref(p, t)})
                elif m.group(1) in "xX":
                    tasks_done.append({"line": n, "text": m.group(2).strip(), "was_open": norm_task(m.group(2)) in gone})
                continue
            why = [k for k, r in (("owner", alias_rx), ("action", word_rx), ("arrow", arrow_rx), ("done", DONE)) if r.search(t)]
            row = {"line": n, "text": t.strip()[:300], "ref": line_ref(p, t)}
            if why:
                cands.append(dict(row, marker=why))
            lines.append(row)
        new = _new(root, base, p)
        out.append({"path": p, "status": "added" if new else "changed", "added_lines": len(added), "tasks_new": tasks_new,
                    "tasks_done": tasks_done, "action_candidates": cands, "lines": lines})
    return out


def memory_changes(root, cs):
    cards = {slug: fm for slug, fm, _ in M.load_cards(root)}
    paths = M.card_files(root)
    out, seen = [], 0
    for c in cs:
        if c["kind"] != "MEMORY":
            continue
        m = re.match(r"MEMORY:\s+(\w+)\s+(?:skill\s+)?(\S+)", c["subject"])
        if not m:
            continue
        act, slug = m.groups()
        if act == "seen":
            seen += 1
            continue
        fm = cards.get(slug, {})
        path = paths.get(slug)
        out.append({"action": act, "slug": slug, "title": fm.get("title", ""), "summary": fm.get("summary", ""),
                    "skill": "skill " in c["subject"], "at": c["at"], "link": M.card_rel(path, root) if path else None})
    return out, seen


def dream_runs(root, since, until):
    out = []
    p = os.path.join(root, "augment_wiki/history.jsonl")
    if not os.path.exists(p):
        return out
    lo, hi = since.date().isoformat(), until.date().isoformat()
    for ln in open(p, encoding="utf-8"):
        if '_run"' not in ln:
            continue
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if str(e.get("kind", "")).endswith("_run") and lo <= str(e.get("ran", ""))[:10] <= hi:
            out.append({"id": e.get("id"), "kind": e.get("kind"), "ran": e.get("ran"), "phases": e.get("phases", {})})
    return out


def queue_entries(root):
    """Every live item of the queue's `## Queued for confirmation` section as an `_queue_items.Item`, in order."""
    p = os.path.join(root, "augment_wiki/verify-queue.md")
    if not os.path.exists(p):
        return []
    text = open(p, encoding="utf-8").read().replace("\r\n", "\n")
    sec = re.split(r"^## Queued for confirmation[ \t]*$", text, maxsplit=1, flags=re.M)
    if len(sec) < 2:
        return []
    body = re.split(r"\n## ", sec[1], maxsplit=1)[0]
    groups, cur = [], None
    for ln in body.splitlines():
        m = re.match(r"^- (\S+)\s*\|", ln)
        if m:
            cur = [ln] if ledger.QUEUE_ID_RE.fullmatch(m.group(1)) else None
            if cur:
                groups.append(cur)
        elif cur is not None and ln[:1] in (" ", "\t") and ln.strip():
            cur.append(ln)                              # a prepared line or a history line of the item
        else:
            cur = None
    return [qi.Item(g) for g in groups]


def queue_items(root):
    """The items awaiting the person: open ones. Held and pending-rebuild items are answered."""
    out = []
    for it in queue_entries(root):
        if it.state != "open":
            continue
        id_, text, ask, _ = it.parts()
        out.append({"id": id_, "item": text[:400], "ask": ask[:300], "link": f"{QUEUE}#Queued for confirmation"})
    return out


_RANKING = re.compile(r"ranking-(\d{8})\.json$")


def ranking_path(now):
    """The ranking file the nightly rank phase writes: the morning the briefing phase runs on, which is `now`'s own day
    in `briefing.timezone` (a run at 03:00 writes today's, never tomorrow's), vault-relative."""
    return f"{DATED}/ranking-{now:%Y%m%d}.json"


def newest_ranking_path(root, morning):
    """The newest `ranking-YYYYMMDD.json` dated on or before the morning, vault-relative; None when there is none.
    A quiet night skips the ranking phase and writes no file of its own, so the briefing reads the last one;
    `your_three` still drops any entry whose item is no longer open or has changed revision."""
    d = os.path.join(root, DATED)
    best = None
    for name in os.listdir(d) if os.path.isdir(d) else []:
        m = _RANKING.fullmatch(name)
        if m and m.group(1) <= f"{morning:%Y%m%d}" and (best is None or m.group(1) > best):
            best = m.group(1)
    return f"{DATED}/ranking-{best}.json" if best else None


def your_three(root, morning):
    """The `your_three` fact: the ranking phase's three, checked against the queue as it is now."""
    rel = newest_ranking_path(root, morning)
    out = {"source": None, "note": None, "items": [], "dropped": [], "markdown": ""}
    if rel is None:
        out["note"] = f"no ranking file on or before {morning:%Y%m%d}: the ranking phase has not run; the section is left out"
        return out
    p = os.path.join(root, rel)
    try:
        data = json.load(open(p, encoding="utf-8"))
        top = [t for t in data["top"] if isinstance(t, dict)][:3]
        reasons = data.get("reasons") or {}
        if not isinstance(reasons, dict):
            reasons = {}
    except (ValueError, KeyError, TypeError) as err:
        out["note"] = f"{rel} does not read as the ranking format ({err.__class__.__name__}); the section is left out"
        return out
    out["source"] = rel
    open_items = {it.parts()[0]: it for it in queue_entries(root) if it.state == "open"}
    for t in top:
        item_id = str(t.get("id", ""))
        it = open_items.get(item_id)
        if it is None:
            out["dropped"].append({"id": item_id, "why": "not an open item in the queue now"})
            continue
        if t.get("rev") != it.current_rev:         # the line describes another revision: never paired with this one
            out["dropped"].append({"id": item_id, "why": "changed since ranked"})
            continue
        rec, reason = it.recommendation or (None, None)
        tickable = it.approve_kind() != "none" and t.get("tickable") is not False
        line = _ticks.one_line(t.get("line")) or _ticks.one_line(it.parts()[1])
        out["items"].append({
            "id": item_id, "rev": it.current_rev, "line": line, "tickable": tickable,
            "recommendation": rec, "reason": reason, "why": _ticks.one_line(reasons.get(item_id)),
            "tick_line": _ticks.format_line(item_id, it.current_rev, line, rec, reason, tickable)})
    if out["items"]:
        lines = [_ticks.HEADING] + [i["tick_line"] for i in out["items"]]
        if any(i["tickable"] for i in out["items"]):
            lines += ["", _ticks.LEGEND]
        out["markdown"] = "\n".join(lines)
    return out


def sessions(root, cfg, since, tz):
    stale_days = int((cfg.get("sessions") or {}).get("stale_days", 14))
    recs = R.load(root)
    lo = since.strftime("%Y-%m-%d %H:%M")
    today = datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M")
    cutoff = (datetime.datetime.now(tz) - datetime.timedelta(days=stale_days)).strftime("%Y-%m-%d %H:%M")

    def row(rid, fm, body):
        nxt = body.split("## Next steps", 1)[-1].split("\n## ", 1)[0].strip() if "## Next steps" in body else ""
        seed = (f"Restore session record {rid} ({fm.get('title', '')}) from the augment vault "
                "and continue from its Resume section.")
        return {"id": rid, "link": R.rel_of(root, rid), "title": fm.get("title"),
                "session_url": fm.get("session_url") or R.url_of(fm.get("session_id")),
                "resume_url": "https://claude.ai/new?q=" + urllib.parse.quote(seed), "status": fm.get("status"), "project": fm.get("project"),
                "updated": str(fm.get("updated", "")), "records": fm.get("records"), "surface": fm.get("surface"),
                "next_steps": nxt[:800], "stale": str(fm.get("updated", "")) < cutoff}
    return {
        "written_in_window": [row(*r) for r in recs if lo <= str(r[1].get("updated", "")) <= today],
        "stale_days": stale_days,
    }


def project_entities(root, cfg):
    """{folder prefix: wiki entity path} for project folders, read from the index: the
    project entity most of the folder's indexed sources produced."""
    idx = os.path.join(root, "augment_wiki/index.jsonl")
    if not os.path.exists(idx):
        return {}
    entries = [json.loads(l) for l in open(idx, encoding="utf-8") if l.strip()]
    projects = {e["id"] for e in entries if e.get("type") == "entity" and e.get("kind") == "project"}
    rules = [r for r in (cfg.get("source_contexts") or []) if r.get("group_by") == "child"]
    votes = defaultdict(lambda: defaultdict(int))
    for e in entries:
        sid = str(e.get("id", ""))
        for r in rules:
            base = str(r.get("path", "")).rstrip("/") + "/"
            rest = sid[len(base):].split("/") if sid.startswith(base) else []
            if len(rest) > 1:
                for w in e.get("produced") or []:
                    if w in projects:
                        votes[base + rest[0] + "/"][w] += 1
    return {k: max(v, key=v.get) for k, v in votes.items()}


def project_names(root, ents, cfg=None):
    """Each numbered project folder (`NNN name`) under a child-grouped context, with its wiki
    note, title and aliases where one exists, for matching calendar events to projects."""
    idx = os.path.join(root, "augment_wiki/index.jsonl")
    meta = {}
    if os.path.exists(idx):
        for l in open(idx, encoding="utf-8"):
            if l.strip():
                e = json.loads(l)
                meta[e.get("id")] = e
    prefixes = set(ents)
    for r in ((cfg or {}).get("source_contexts") or []):
        base = str(r.get("path", "")).rstrip("/")
        if r.get("group_by") == "child" and os.path.isdir(os.path.join(root, base)):
            for d in os.listdir(os.path.join(root, base)):
                if re.match(r"\d{3}\b", d) and os.path.isdir(os.path.join(root, base, d)):
                    prefixes.add(f"{base}/{d}/")
    out = []
    for pre in sorted(prefixes):
        ent = ents.get(pre)
        e = meta.get(ent, {})
        out.append({"folder": pre.rstrip("/").split("/")[-1], "prefix": pre.rstrip("/"), "entity": ent,
                    "title": e.get("title"), "aliases": e.get("aliases") or []})
    return out


def entity_for(path, ents):
    for pre, ent in ents.items():
        if path.startswith(pre):
            return ent
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vault")
    ap.add_argument("--date")
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--scheduled", action="store_true",
                    help="the nightly run: print SKIP and stop on a day briefing.days does not list (mon to fri by default; holidays do not skip)")
    ap.add_argument("--calendar", help="how the calendar lookup went: ok, not-attached, expired or error[:<class>]; "
                    "recorded in the facts, absent = unknown")
    ap.add_argument("--ranking-path", action="store_true",
                    help="print the path the rank phase writes its ranking to (this morning in briefing.timezone) and stop")
    a = ap.parse_args()
    if a.calendar is not None and calendar_status(a.calendar) is None:
        ap.error("--calendar takes ok, not-attached, expired or error[:<class>] with a class of 1 to 40 characters "
                 f"from a-z, 0-9, _ and -; got {a.calendar[:60]!r}")
    root = os.path.abspath(a.vault)
    if not os.path.isfile(os.path.join(root, M.MARKER)):
        print(f"REFUSED: {root} is not a vault (no {M.MARKER})")
        sys.exit(1)
    cfg = load_config(root)
    b = cfg.get("briefing") or {}
    tz0, _ = tzinfo(cfg)
    now = datetime.datetime.now(tz0)
    if a.ranking_path:
        print(ranking_path(now))
        return
    if a.scheduled:
        if b.get("enabled") is False:
            print("SKIP: briefing.enabled is false in config.yaml")
            return
        ok, why = briefing_day(now.date(), b)
        if not ok:
            print(f"SKIP: {why}; a briefing asked for by hand still runs")
            return
    since, until, tzname, how = window(root, cfg, a)
    tz = since.tzinfo
    morning = (until - datetime.timedelta(minutes=1)).date() + datetime.timedelta(days=1) if (a.date or a.since) else now.date()
    target = dated_path(morning)
    if os.path.exists(os.path.join(root, target)):
        print(f"already written: {target}; a briefing is never overwritten (the owner's ticks live in it), so nothing was generated")
        return
    src = str(cfg.get("source_root") or "").strip("/")
    skip = [str(x).strip("/") for x in ((cfg.get("briefing") or {}).get("skip") or [f"{src}/_assets", f"{src}/_pdf"])]
    sr = skills_root(root, cfg) or ""

    cs = [c for c in commits(root, since, until) if c["kind"] != "merge"]
    base = git(root, "rev-list", "-1", f"--before={since.isoformat()}", "HEAD").strip() or EMPTY_TREE
    tip = git(root, "rev-list", "-1", f"--before={until.isoformat()}", "HEAD").strip() or "HEAD"

    def is_note(p):
        return p.endswith(".md") and (not src or p.startswith(src + "/")) and not any(p == s or p.startswith(s + "/") for s in skip) \
            and not (sr and p.startswith(sr + "/"))

    person = {p for c in cs if c["kind"] == "person" for st, p in c["files"] if st != "D" and is_note(p)}
    notes = note_changes(root, cfg, base, tip, person, marker_rx(cfg))

    # Trim the lines shown to the budget, keeping every candidate and task.
    budget = TOTAL
    for n in notes:
        keep = n["lines"][:PER_NOTE] if budget > 0 else []
        n["lines_shown"] = len(keep)
        n["lines"] = keep
        budget -= len(keep)

    ents = project_entities(root, cfg)
    groups = defaultdict(list)
    rules = cfg.get("source_contexts") or []
    for n in notes:
        groups[context_of(n["path"], rules, cfg)].append(n)

    system_writes = [{"kind": c["kind"], "subject": c["subject"], "at": c["at"],
                      "paths": [p for st, p in c["files"] if is_note(p) or p.startswith(f"{src}/_inbox/")]}
                     for c in cs if c["kind"] in ("CAPTURE", "WRITE", "COMMENT", "CORRECTION")]
    mem, seen = memory_changes(root, cs)
    usage = [0, 0]
    for c in cs:
        m = re.match(r"USAGE: (\d+) opens?, (\d+)", c["subject"])
        if m:
            usage[0] += int(m.group(1)); usage[1] += int(m.group(2))
    kinds = defaultdict(int)
    for c in cs:
        kinds[c["kind"]] += 1

    earlier = [p for p in dated(root) if p != target]
    out = {
        "write_to": target,
        "heading_date": f"{morning:%A} {morning.day} {morning:%B %Y}",
        "previous_briefing": earlier[0] if earlier else None,
        "look_ahead": look_ahead(morning, b) if b.get("calendar", True) is not False else [],
        "calendar": a.calendar,
        "calendar_owner": b.get("calendar_owner"),
        "calendar_account": b.get("calendar_account"),
        "project_names": project_names(root, ents, cfg),
        "index": VIEW,
        "queue_link": QUEUE,
        "window": {"since": since.isoformat(), "until": until.isoformat(), "timezone": tzname, "how": how,
                   "base": base[:7], "tip": tip[:7]},
        "commits_by_kind": dict(sorted(kinds.items())),
        "projects": [{"context": k, "entity": next((e for e in (entity_for(n["path"], ents) for n in v) if e), None), "notes": v} for k, v in sorted(groups.items(), key=lambda kv: -sum(n["added_lines"] for n in kv[1]))],
        "source_writes_by_claude": system_writes,
        "memory": {"changed": mem, "confirmed_seen": seen},
        "skill_memories": sorted({p for c in cs for st, p in c["files"] if sr and p.startswith(sr + "/") and p.endswith("/MEMORY.md")}),
        "nightly_runs": dream_runs(root, since, until),
        "queue_awaiting_person": queue_items(root),
        "your_three": your_three(root, morning),
        "sessions": sessions(root, cfg, since, tz),
        "usage": {"opens": usage[0], "citations_or_cards_applied": usage[1]},
        "commits": [{k: c[k] for k in ("sha", "at", "kind", "subject")} for c in cs if c["kind"] != "USAGE"],
    }
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
