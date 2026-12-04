#!/usr/bin/env python3
"""Apply the ticks the owner made in the morning briefings' "Your three", through the one queue answer path.

    apply_ticks.py <vault> [--days 14] [--today YYYY-MM-DD] [--dry-run] [--json]

The nightly cycle runs this before it ranks the day's three. It scans the dated briefings
(`augment_wiki/view/briefings/briefing-YYYYMMDD.md`) of the last `--days` days (default 14,
counted back from `--today`, default today) for tick lines in the `## Your three` section
(`_ticks.py` holds the shape: `- [x] CV-261204-1 r2 · ...`; `[x]` approve, `[-]` reject,
`[>]` hold, `[ ]` nothing) and applies each one with

    sweep_queue.py <vault> answer ID approve|reject|hold --channel tick --rev N --date <briefing date>

so a tick does exactly what the same answer given in a sweep does (the item's own prepared
commands, nothing from the briefing). The owner's other words in a briefing are ignored.

A tick is identified by (briefing date, item, revision) and applied at most once. One line is
printed per tick that needed a decision, `<STATUS> <id> r<rev> (briefing <date>) ...`:

    APPLIED         answered through the queue (the answer's own line follows)
    SETTLED         the item was already answered or resolved (in a sweep, or by another tick): nothing applied
    CHANGED         the item changed since the briefing showed it (a newer revision, or its commands
                    were edited by hand): nothing applied; the item is re-presented by the ranking
    SUPERSEDED      an older briefing's tick on an item a more recent briefing ticks differently:
                    the most recent briefing's tick wins; printed while the winner is not yet applied
    SKIPPED         not applied, with the reason (an unknown mark, an item no longer in the queue,
                    two different marks on one item in one briefing, a mark on an item that is
                    answered in a sweep only (a line with the `· answer in a sweep` segment, or one the ranking
                    file marks `tickable: false`); and an older briefing's tick on an item whose newest briefing
                    marks it with an unknown mark or two different ones: the newest word is not
                    readable, so no older one is applied in its place)
    FAILED          the answer's commands failed (the item stays as it was; the failure is recorded on it)
    FAILED-EARLIER  a failure for this (date, revision) is already recorded on the item: not re-run,
                    so a broken command is not retried every night; answer it in a sweep
    RETRY           another process held the queue lock (a sweep is open): try again tomorrow
    WOULD-APPLY     `--dry-run` only: the tick would be applied

A tick already reflected in the item's recorded answers (same date, revision, channel tick) is
skipped without a line; one whose mark the owner has since changed reports
`IGNORED ... already applied as <verdict>` (nothing runs twice). `--json` prints the same decisions as a JSON list of
`{status, id, rev, date, verdict, message}` instead. Exit 0 whatever the decisions; 1 when
`<vault>` is not a vault.

**This script does not run git.** It must run on a freshly pulled clone (the conductor pulls
first, so a tick made in Obsidian an hour ago is in the briefing it reads and the queue it
answers is current), and the files it wrote (`verify-queue.md`, `verify-queue.archive.md`, and whatever
the approved commands changed) must be committed and pushed right after, so
the vault never holds an applied tick that the remote does not know.
"""
import _cli
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
_cli.help_guard()

import _memory as M
import _queue_items as qi
import _ticks
import sweep_queue as SQ
from gen_briefing import DATED, dated, newest_ranking_path

BRIEFINGS = DATED

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sweep_queue.py")
LOCK_BUSY = "being answered by another process"
_FAILED = r"\*\*{date} \(sweep_queue\): \w+ failed\*\* tick r{rev}\."


def briefing_day(path):
    """The date in `briefings/briefing-YYYYMMDD.md`."""
    return datetime.datetime.strptime(re.search(r"briefing-(\d{8})\.md$", path).group(1), "%Y%m%d").date()


def not_tickable(root, day):
    """The ids the newest ranking file on or before the briefing's day marks `tickable: false` (a quiet night writes
    none of its own); empty when there is none or it is unreadable."""
    rel = newest_ranking_path(root, day)
    if rel is None:
        return set()
    path = os.path.join(root, rel)
    try:
        with open(path, encoding="utf-8") as f:
            top = json.load(f).get("top")
    except (OSError, ValueError, AttributeError):
        return set()
    return {t.get("id") for t in top if isinstance(t, dict) and t.get("tickable") is False} if isinstance(top, list) else set()


def collect(root, today, days):
    """The ticks of the briefings in the window: (ticks, unknown marks).

    A tick is {date, id, rev, verdict}; each (date, id, rev) once. Two different marks on one
    item in one briefing cancel into `unclear`. An unknown mark (`[?]`) is reported, not applied,
    and so is a mark on an item that is only answered in a sweep (`sweep_only`): a line holding the
    `· answer in a sweep` segment, whatever follows it, or an item the briefing's own ranking file marks
    `tickable: false`, whatever the line says."""
    ticks, unknown, unclear, sweep_only = {}, [], set(), []
    lo = today - datetime.timedelta(days=days)
    for rel in dated(root):
        day = briefing_day(rel)
        if day < lo:
            continue
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            found = _ticks.parse(f.read())
        refused = not_tickable(root, day)
        for t in found:
            if t["boxed"] and t["mark"] not in _ticks.MARKS:
                unknown.append({"date": day, "id": t["id"], "rev": t["rev"], "mark": t["mark"]})
                continue
            if t["verdict"] is None:
                continue
            if _ticks.is_sweep_only(t["rest"]) or t["id"] in refused:
                sweep_only.append({"date": day, "id": t["id"], "rev": t["rev"], "mark": t["mark"],
                                   "why": "ends" if _ticks.is_sweep_only(t["rest"]) else "ranking"})
                continue
            key = (day, t["id"], t["rev"])
            if key in ticks and ticks[key]["verdict"] != t["verdict"]:
                unclear.add(key)
            ticks[key] = {"date": day, "id": t["id"], "rev": t["rev"], "verdict": t["verdict"]}
    return [t for k, t in ticks.items() if k not in unclear], unknown, sorted(unclear), sweep_only


def find_item(vault, item_id):
    """The item as an `Item`, live or archived; None when the queue has no such id."""
    hit = SQ.Queue.read(vault).find(item_id)
    if hit:
        return qi.Item(hit[1].lines)
    for b in SQ.parse_blocks(SQ.archive_text(vault).split("\n")):
        if b.id == item_id:
            return qi.Item(b.lines)
    return None


def reflected(item, tick):
    """True when the item already records this tick as an answer (same date, revision, channel tick)."""
    day = tick["date"].isoformat()
    return any(a["date"] == day and a["rev"] == tick["rev"] and a["channel"] == "tick" for a in item.answers())


def applied_as(item, tick):
    """The verdict the item recorded for this tick's (date, revision, channel tick); None when it recorded none."""
    day = tick["date"].isoformat()
    for a in item.answers():
        if a["date"] == day and a["rev"] == tick["rev"] and a["channel"] == "tick":
            return a["verdict"]
    return None


def failed_earlier(item, tick):
    """True when a failure of this (date, revision) is recorded on the item."""
    rx = re.compile(_FAILED.format(date=tick["date"].isoformat(), rev=tick["rev"]))
    return bool(rx.search(item.text))


def precheck(item, tick):
    """What `answer` would refuse, for a dry run: (status, message) or None."""
    state = item.state
    if state in ("resolved", "pending-rebuild") or (tick["verdict"] == "hold" and state == "held"):
        return "SETTLED", f"already settled: {item.summary()}"
    if tick["rev"] != item.current_rev:
        return "CHANGED", f"changed since you ticked: now r{item.current_rev}"
    return None


def call_answer(vault, tick):
    """Run `sweep_queue.py answer` for the tick; (exit code, message)."""
    r = subprocess.run([sys.executable, SCRIPT, vault, "answer", tick["id"], tick["verdict"], "--channel", "tick",
                        "--rev", str(tick["rev"]), "--date", tick["date"].isoformat()],
                       capture_output=True, text=True, env=dict(os.environ))
    err = re.sub(r"^sweep_queue\.py: ", "", r.stderr.strip())
    out = r.stdout.strip().splitlines()
    return r.returncode, (err or (out[-1] if out else "")), r.stdout


def decide(vault, tick, dry_run=False):
    """(status, message) for the winning tick of one item, applying it unless `dry_run`; None for silence."""
    item = find_item(vault, tick["id"])
    if item is None:
        return "SKIPPED", "the item is not in the queue (live or archive)"
    if reflected(item, tick):
        was = applied_as(item, tick)
        if was != tick["verdict"]:                  # the owner changed the mark after it was applied
            return "IGNORED", f"already applied as {was}; the mark now reads {tick['verdict']}, answer it in a sweep to change it"
        return None
    if failed_earlier(item, tick):
        return "FAILED-EARLIER", "a failure for this tick is recorded on the item; answer it in a sweep"
    if dry_run:
        return precheck(item, tick) or ("WOULD-APPLY", f"{tick['verdict']}")
    code, msg, _ = call_answer(vault, tick)
    first = msg.splitlines()[0] if msg else f"exit {code}"
    if code == 0:
        return "APPLIED", first
    if code == 3:
        return ("CHANGED" if first.startswith("changed since") else "SETTLED"), first
    if LOCK_BUSY in msg:
        return "RETRY", first
    return "FAILED", first


def apply_all(vault, today, days, dry_run=False):
    """Every decision, as dicts of status, id, rev, date, verdict, message, in the order they were made."""
    ticks, unknown, unclear, sweep_only = collect(vault, today, days)
    out = []

    def say(status, t, message):
        out.append({"status": status, "id": t["id"], "rev": t["rev"], "date": t["date"].isoformat(),
                    "verdict": t.get("verdict"), "message": message})

    for u in unknown:
        say("SKIPPED", u, f"unrecognised mark [{u['mark']}]; use [x], [-] or [>]")
    for d, item_id, rev in unclear:
        say("SKIPPED", {"id": item_id, "rev": rev, "date": d}, "two different marks on this item in one briefing")
    for u in sweep_only:
        say("SKIPPED", u, f"[{u['mark']}] on a line marked \"{_ticks.SWEEP}\": this item is answered in a sweep" if u["why"] == "ends"
            else f"[{u['mark']}] on an item the ranking marks not tickable: answer it in a sweep")
    unreadable = {}                                  # item -> its newest briefing with a mark nobody can read
    for u in unknown:
        unreadable[u["id"]] = max(u["date"], unreadable.get(u["id"], u["date"]))
    for d, item_id, _ in unclear:
        unreadable[item_id] = max(d, unreadable.get(item_id, d))
    by_item = {}
    for t in ticks:
        by_item.setdefault(t["id"], []).append(t)
    for item_id in sorted(by_item):
        group = sorted(by_item[item_id], key=lambda t: t["date"], reverse=True)
        if item_id in unreadable and unreadable[item_id] >= group[0]["date"]:
            # The newest briefing's word on this item cannot be read: an older tick is not applied in its place.
            item = find_item(vault, item_id)
            for t in group:
                if item is None or not reflected(item, t):
                    say("SKIPPED", t, f"{t['verdict']} here, but the newer briefing {unreadable[item_id].isoformat()} "
                                      f"marks this item unreadably; answer it in a sweep or tick it again")
            continue
        win, older = group[0], group[1:]
        before = find_item(vault, item_id)
        winner_open = before is None or not reflected(before, win)       # not applied before this run
        result = decide(vault, win, dry_run)
        if result:
            say(result[0], win, result[1])
        item = find_item(vault, item_id)
        for t in older:
            if item is not None and reflected(item, t):
                continue
            if t["verdict"] != win["verdict"] and winner_open:      # the same verdict again is a harmless duplicate
                say("SUPERSEDED", t, f"{t['verdict']} here; the more recent briefing {win['date'].isoformat()} "
                                     f"ticks {win['verdict']}, which wins")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vault")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--today", help="count the window back from this date (YYYY-MM-DD; default today)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    root = os.path.abspath(a.vault)
    if not os.path.isfile(os.path.join(root, M.MARKER)):
        print(f"REFUSED: {root} is not a vault (no {M.MARKER})")
        sys.exit(1)
    try:
        today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    except ValueError:
        ap.error("--today must be YYYY-MM-DD")
    results = apply_all(root, today, a.days, a.dry_run)
    if a.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
        return
    for r in results:
        verdict = f" {r['verdict']}" if r["verdict"] else ""
        print(f"{r['status']} {r['id']} r{r['rev']} (briefing {r['date']}){verdict}: {r['message']}")


if __name__ == "__main__":
    main()
