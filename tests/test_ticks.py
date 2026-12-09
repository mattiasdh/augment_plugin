"""Your three: the tick lines in the briefing, their application the next night, the generator that never overwrites.

Synthetic vault and a fake plugin root (as in test_queue_decisions): a prepared item's command
is the allowlisted `note_record.py`, a stub that records its arguments to `calls.jsonl` in the vault.
"""
import datetime
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys

import pytest

from conftest import SCRIPTS

FAKE = r'''import json, sys
args = sys.argv[1:]
with open("calls.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")
if "--fail" in args:
    print("boom-line")
    sys.exit(1)
'''
ROOT = {}
TODAY = "2026-12-10"
MON, TUE, WED = "2026-12-07", "2026-12-08", "2026-12-09"
MARK = "## Queued for confirmation"


@pytest.fixture(autouse=True)
def fake_plugin(tmp_path_factory):
    root = tmp_path_factory.mktemp("fake plugin")
    (root / "scripts").mkdir()
    (root / "scripts" / "note_record.py").write_text(FAKE, encoding="utf-8")
    ROOT["path"] = str(root)
    yield root


def env():
    return dict(os.environ, CLAUDE_PLUGIN_ROOT=ROOT["path"])


def cmd(*args):
    return 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/note_record.py" ' + " ".join(shlex.quote(a) for a in args)


def run(script, vault, *args, check=True):
    r = subprocess.run([sys.executable, str(SCRIPTS / script), str(vault), *map(str, args)],
                       capture_output=True, text=True, env=env())
    if check:
        assert r.returncode == 0, r.stdout + r.stderr
    return r


def q(vault, *args, check=True):
    return run("sweep_queue.py", vault, *args, check=check)


def add(vault, type_="CV", on_approve=None, on_reject="none", text="a-note with b-note"):
    on_approve = (cmd("--approved"),) if on_approve is None else on_approve
    args = ["add", "--type", type_, "--text", text, "--ask", "Tag or dismiss.",
            "--recommendation", "approve", "--reason", "same mechanism", "--on-reject", on_reject,
            "--signals", "age=2 blocks=yes settles=1"]
    for c in on_approve:
        args += ["--on-approve", c]
    return q(vault, *args).stdout.strip()


def calls(vault):
    p = vault / "calls.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def briefing(vault, day, lines, extra_sections=""):
    """A dated briefing note whose Your three section holds `lines`."""
    d = vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True, exist_ok=True)
    stamp = day.replace("-", "")
    body = "\n".join(lines)
    (d / f"briefing-{stamp}.md").write_text(
        f"---\ntype: \"[[hub]]\"\n---\n# Briefing {day}\n\nA headline.\n\n{extra_sections}"
        f"## Your three\n{body}\n\nTick: [x] approve, [-] reject, [>] hold. Unticked lines stay open.\n\n"
        f"---\nPrevious briefing: none.\n", encoding="utf-8")


def tick(item_id, rev, mark=" ", note=""):
    return f"- [{mark}] {item_id} r{rev} · a-note gets Keyword b-note · recommend approve: same mechanism{note}"


def apply(vault, *args, today=TODAY):
    return run("apply_ticks.py", vault, "--today", today, *args)


def statuses(r):
    return [l.split()[0] for l in r.stdout.splitlines() if l.strip()]


def load(name):
    spec = importlib.util.spec_from_file_location("tk_" + name, SCRIPTS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def queue_text(vault):
    return (vault / "augment_wiki" / "verify-queue.md").read_text(encoding="utf-8")


# ---- the line ----

def test_tick_states_parse():
    ticks = load("_ticks")
    text = "\n".join([
        "# Briefing", "", "## Your three",
        tick("CV-261204-1", 2, "x"),
        tick("CV-261204-2", 1, "-"),
        tick("Q-261204-3", 1, ">"),
        tick("MB-261204-4", 1, " "),
        tick("RM-261204-5", 1, "?"),                       # stray mark
        "- [xx] SL-261204-6 r1 · stray text in the box",
        "- some words the owner added",
        "- MB-261203-7 r1 · needs a conversation · recommend hold: x · answer in a sweep",
        "", "Tick: [x] approve, [-] reject, [>] hold. Unticked lines stay open.", "",
        "## Later", tick("CV-261204-8", 1, "x"),
    ])
    got = [(t["id"], t["rev"], t["mark"], t["verdict"], t["boxed"]) for t in ticks.parse(text)]
    assert got == [("CV-261204-1", 2, "x", "approve", True), ("CV-261204-2", 1, "-", "reject", True),
                   ("Q-261204-3", 1, ">", "hold", True), ("MB-261204-4", 1, " ", None, True),
                   ("RM-261204-5", 1, "?", None, True), ("SL-261204-6", 1, "xx", None, True),
                   ("MB-261203-7", 1, None, None, False)]
    assert ticks.format_line("CV-261204-1", 2, "a  b\nc", "approve", "why", True) == \
        "- [ ] CV-261204-1 r2 · a b c · recommend approve: why"
    assert ticks.format_line("MB-261204-4", 1, "split", "hold", "why", False) == \
        "- MB-261204-4 r1 · split · recommend hold: why · answer in a sweep"
    assert ticks.parse("# x\n\n## Your three\n- [x] CV-261204-1 r1 · l\n---\n- [x] CV-261204-2 r1 · tail\n")[0]["id"] == "CV-261204-1"
    assert len(ticks.parse("# x\n\n## Your three\n- [x] CV-261204-1 r1 · l\n---\n- [x] CV-261204-2 r1 · tail\n")) == 1


# ---- application ----

def test_each_tick_applied_once_across_nights(tmp_vault):
    approve, hold = add(tmp_vault), add(tmp_vault, text="c with d")
    briefing(tmp_vault, MON, [tick(approve, 1, "x"), tick(hold, 1, ">")])
    r = apply(tmp_vault)
    assert statuses(r) == ["APPLIED", "APPLIED"]
    assert calls(tmp_vault) == [["--approved"]]
    assert re.search(r"tick r1\.", queue_text(tmp_vault)) and approve not in queue_text(tmp_vault)   # approved item archived
    held_before = queue_text(tmp_vault)
    briefing(tmp_vault, TUE, [tick(approve, 1, "x"), tick(hold, 1, ">")])                          # copied forward by the owner
    for _ in range(2):
        r = apply(tmp_vault)
        assert "APPLIED" not in r.stdout                                                           # nothing twice
    assert calls(tmp_vault) == [["--approved"]]
    assert queue_text(tmp_vault).count(f"{MON} (VERIFY, person): held") == 1
    assert queue_text(tmp_vault).count("tick r1.") == 1
    assert len(held_before.splitlines()) == len(queue_text(tmp_vault).splitlines())
    # the answer is recorded with the briefing's date, channel tick and revision
    assert re.search(rf"\*\*{MON} \(VERIFY, person\): held\*\* tick r1\.", queue_text(tmp_vault))
    assert f"{MON} (VERIFY, person):** approve, tick r1." in (tmp_vault / "augment_wiki" / "verify-queue.archive.md").read_text(encoding="utf-8")


def test_most_recent_briefing_wins(tmp_vault):
    item = add(tmp_vault, on_reject=cmd("--rejected"))
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    briefing(tmp_vault, TUE, [tick(item, 1, "-")])
    r = apply(tmp_vault)
    lines = r.stdout.splitlines()
    assert [l.split()[0] for l in lines] == ["APPLIED", "SUPERSEDED"]
    assert f"(briefing {TUE}) reject" in lines[0] and f"(briefing {MON}) approve" in lines[1]
    assert calls(tmp_vault) == [["--rejected"]]                                                    # the approve never ran
    assert "SUPERSEDED" not in apply(tmp_vault).stdout                                             # settled: silent


def test_older_tick_does_not_run_when_the_newer_is_blank(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    briefing(tmp_vault, TUE, [tick(item, 1, " ")])                                                 # a blank is no tick
    assert statuses(apply(tmp_vault)) == ["APPLIED"]
    assert calls(tmp_vault) == [["--approved"]]


def test_unknown_newest_mark_suppresses_older_ticks(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    briefing(tmp_vault, TUE, [tick(item, 1, "?")])                                                 # the latest word is unreadable
    r = apply(tmp_vault)
    assert statuses(r) == ["SKIPPED", "SKIPPED"] and calls(tmp_vault) == []
    assert f"(briefing {TUE})" in r.stdout and f"(briefing {MON})" in r.stdout and "newer briefing" in r.stdout
    assert item in queue_text(tmp_vault)                                                           # still open
    # once the newest briefing is readable again, it decides
    briefing(tmp_vault, WED, [tick(item, 1, "x")])
    assert "APPLIED" in apply(tmp_vault).stdout and calls(tmp_vault) == [["--approved"]]


@pytest.mark.parametrize("box", ["[ -]", "[xx]", "[\u2714\ufe0f]", "[]"])
def test_a_multi_character_box_in_the_newest_briefing_is_an_unknown_mark(tmp_vault, box):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    briefing(tmp_vault, TUE, [f"- {box} {item} r1 · a-note gets Keyword b-note · recommend approve: same mechanism"])
    r = apply(tmp_vault)
    assert statuses(r) == ["SKIPPED", "SKIPPED"] and calls(tmp_vault) == [], r.stdout
    assert "unrecognised mark" in r.stdout
    assert item in queue_text(tmp_vault)


def test_an_unknown_and_a_valid_mark_in_one_briefing_cancel_to_unreadable(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, TUE, [tick(item, 1, "?"), tick(item, 1, "x")])                             # the same day, two readings
    r = apply(tmp_vault)
    assert set(statuses(r)) == {"SKIPPED"} and calls(tmp_vault) == [] and item in queue_text(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    assert "APPLIED" not in apply(tmp_vault).stdout and calls(tmp_vault) == []


def test_unclear_newest_mark_suppresses_older_ticks(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    briefing(tmp_vault, TUE, [tick(item, 1, "x"), tick(item, 1, "-")])                             # two marks, one item
    r = apply(tmp_vault)
    assert statuses(r) == ["SKIPPED", "SKIPPED"] and calls(tmp_vault) == []
    assert "two different marks" in r.stdout and "newer briefing" in r.stdout


def test_unknown_mark_in_an_older_briefing_does_not_block_the_newer_tick(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "?")])
    briefing(tmp_vault, TUE, [tick(item, 1, "x")])
    r = apply(tmp_vault)
    assert sorted(statuses(r)) == ["APPLIED", "SKIPPED"] and calls(tmp_vault) == [["--approved"]]


def test_indented_sub_bullets_are_never_ticks(tmp_vault):
    ticks = load("_ticks")
    text = "## Your three\n- [ ] CV-261204-1 r1 · l\n  - [x] CV-261204-1 r1 · a sub-bullet\n\t- [x] CV-261204-2 r1 · tabbed\n"
    assert [(t["id"], t["mark"]) for t in ticks.parse(text)] == [("CV-261204-1", " ")]
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, " "), "  " + tick(item, 1, "x")])
    r = apply(tmp_vault)
    assert r.stdout == "" and calls(tmp_vault) == [] and item in queue_text(tmp_vault)


def test_a_boxed_sweep_only_line_is_skipped(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [f"- [x] {item} r1 · needs a conversation · recommend hold: x · answer in a sweep"])
    r = apply(tmp_vault)
    assert statuses(r) == ["SKIPPED"] and "answer in a sweep" in r.stdout and calls(tmp_vault) == []
    assert item in queue_text(tmp_vault)
    # a plain sweep line (no box) was never a tick
    briefing(tmp_vault, TUE, [f"- {item} r1 · needs a conversation · recommend hold: x · answer in a sweep"])
    assert statuses(apply(tmp_vault)) == ["SKIPPED"]


def ranking_for(vault, day, top):
    d = vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"ranking-{day.replace('-', '')}.json").write_text(json.dumps({"top": top, "reasons": {}}), encoding="utf-8")


@pytest.mark.parametrize("tail", [" · answer in a sweep — fine, go", " · answer in a sweep.", " · answer in a sweep (ticked by mistake)"])
def test_a_sweep_only_line_with_trailing_text_is_still_skipped(tmp_vault, tail):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [f"- [x] {item} r1 · needs a conversation · recommend hold: x{tail}"])
    r = apply(tmp_vault)
    assert statuses(r) == ["SKIPPED"] and "answer in a sweep" in r.stdout and calls(tmp_vault) == []


def test_a_note_that_mentions_a_sweep_is_not_a_sweep_only_line(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x", " - fine, I will answer in a sweep")])
    assert statuses(apply(tmp_vault)) == ["APPLIED"] and calls(tmp_vault) == [["--approved"]]


def test_an_item_the_ranking_marks_not_tickable_is_never_applied_from_a_tick(tmp_vault):
    item, other = add(tmp_vault), add(tmp_vault, text="c with d")
    briefing(tmp_vault, MON, [tick(item, 1, "x"), tick(other, 1, "x")])                           # the line lost its sweep marker
    ranking_for(tmp_vault, MON, [{"id": item, "rev": 1, "tickable": False}, {"id": other, "rev": 1, "tickable": True}])
    r = apply(tmp_vault)
    assert sorted(statuses(r)) == ["APPLIED", "SKIPPED"] and calls(tmp_vault) == [["--approved"]]
    assert f"SKIPPED {item}" in r.stdout and "not tickable" in r.stdout and item in queue_text(tmp_vault)
    # another day's ranking says nothing about this day's tick
    briefing(tmp_vault, TUE, [tick(item, 1, "x")])
    ranking_for(tmp_vault, TUE, [{"id": item, "rev": 1, "tickable": True}])
    assert "APPLIED" in apply(tmp_vault).stdout


def test_tick_on_item_settled_in_sweep_reports_settled(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    q(tmp_vault, "answer", item, "reject", "--channel", "sweep", "--rev", "1")                     # the owner got there first
    r = apply(tmp_vault)
    assert statuses(r) == ["SETTLED"] and "already settled: reject, sweep r1" in r.stdout
    assert calls(tmp_vault) == []                                                                  # nothing applied twice


def test_tick_with_stale_rev_reports_changed(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    q(tmp_vault, "update", item, "--reason", "a sharper reason")                                   # r2 now
    r = apply(tmp_vault)
    assert statuses(r) == ["CHANGED"] and "now r2" in r.stdout
    assert calls(tmp_vault) == [] and item in queue_text(tmp_vault)
    # a tick on the item's revision as the briefing re-presents it applies
    briefing(tmp_vault, TUE, [tick(item, 2, "x")])
    assert "APPLIED" in apply(tmp_vault).stdout and calls(tmp_vault) == [["--approved"]]


def test_hand_edited_commands_report_changed(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    (tmp_vault / "augment_wiki" / "verify-queue.md").write_text(queue_text(tmp_vault).replace("--approved", "--other"), encoding="utf-8")
    r = apply(tmp_vault)
    assert statuses(r) == ["CHANGED"] and "edited by hand" in r.stdout and calls(tmp_vault) == []


def test_person_notes_around_ticks_ignored(tmp_vault):
    item, other = add(tmp_vault), add(tmp_vault, text="c with d")
    d = tmp_vault / "augment_wiki" / "view" / "briefings"
    briefing(tmp_vault, MON, [
        tick(item, 1, "x", "  (yes, go ahead)"),                                 # a note on the line itself
        "  - I want to look at this one again on Friday",                          # a sub-bullet
        f"  - [x] remember to mention {other} to the team",                      # prose that names an id, no revision
        "Some free text with [x] and [>] in it.",
        tick(other, 1, " "),
    ], extra_sections=f"## For you\n- [x] {other} r1 · a task of mine, in another section\n\n")
    text = (d / f"briefing-{MON.replace('-', '')}.md").read_text(encoding="utf-8")
    text = text.replace("Previous briefing: none.", f"- [x] {other} r1 · after the rule\nPrevious briefing: none.")
    (d / f"briefing-{MON.replace('-', '')}.md").write_text(text, encoding="utf-8")
    r = apply(tmp_vault)
    assert statuses(r) == ["APPLIED"] and item in r.stdout and other not in r.stdout
    assert calls(tmp_vault) == [["--approved"]]
    assert other in queue_text(tmp_vault)                                                          # still open


def test_unrecognised_mark_is_reported_not_applied(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "?")])
    r = apply(tmp_vault)
    assert statuses(r) == ["SKIPPED"] and "unrecognised mark [?]" in r.stdout and calls(tmp_vault) == []


def test_window_and_missing_items(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, "2026-11-20", [tick(item, 1, "x")])                                        # older than 14 days
    assert apply(tmp_vault).stdout == "" and calls(tmp_vault) == []
    briefing(tmp_vault, MON, [tick("CV-261201-9", 1, "x")])
    r = apply(tmp_vault)
    assert statuses(r) == ["SKIPPED"] and "not in the queue" in r.stdout
    assert apply(tmp_vault, "--days", 30, "--dry-run").stdout.count("WOULD-APPLY") == 1
    assert calls(tmp_vault) == []                                                                  # a dry run runs nothing


def test_dry_run_reports_without_writing(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    before = queue_text(tmp_vault)
    r = apply(tmp_vault, "--dry-run")
    assert statuses(r) == ["WOULD-APPLY"] and queue_text(tmp_vault) == before and calls(tmp_vault) == []
    out = json.loads(apply(tmp_vault, "--dry-run", "--json").stdout)
    assert out == [{"status": "WOULD-APPLY", "id": item, "rev": 1, "date": MON, "verdict": "approve", "message": "approve"}]


def test_failed_command_is_not_retried_every_night(tmp_vault):
    item = add(tmp_vault, on_approve=(cmd("--fail"),))
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    r = apply(tmp_vault)
    assert statuses(r) == ["FAILED"] and "failed" in r.stdout
    assert re.search(rf"\(sweep_queue\): approve failed\*\* tick r1\.", queue_text(tmp_vault))
    r = apply(tmp_vault)
    assert statuses(r) == ["FAILED-EARLIER"]
    assert len(calls(tmp_vault)) == 1                                                              # not re-run
    # the item, changed to a new revision and ticked again from a later briefing, is tried afresh
    q(tmp_vault, "update", item, "--on-approve", cmd("--fixed"), "--on-reject", "none")
    briefing(tmp_vault, TUE, [tick(item, 2, "x")])
    assert statuses(apply(tmp_vault)) == ["APPLIED"] and calls(tmp_vault)[-1] == ["--fixed"]


def test_a_stored_command_the_allowlist_refuses_is_recorded_so_it_is_not_retried_every_night(tmp_vault, monkeypatch):
    import _queue_items as qi
    import sweep_queue as sq
    nested = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_queue.py" . log --text x'
    with monkeypatch.context() as m:                                      # an item stored under an older, wider allowlist
        m.setattr(qi, "ALLOWED_SCRIPTS", qi.ALLOWED_SCRIPTS + ("sweep_queue",))
        item = sq.add_item(str(tmp_vault), "CV", "a-note with b-note", "Tag or dismiss.", recommendation="approve",
                           reason="same mechanism", on_approve=[nested], on_reject=["none"], signals="age=2 blocks=yes settles=1")
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    r = apply(tmp_vault)
    assert statuses(r) == ["FAILED"] and "one of apply_keywords" in r.stdout, r.stdout
    assert re.search(r"\(sweep_queue\): approve failed\*\* tick r1\. .*refused", queue_text(tmp_vault))
    assert item in queue_text(tmp_vault)                                  # still open: nothing ran
    for _ in range(2):
        assert statuses(apply(tmp_vault)) == ["FAILED-EARLIER"]           # reported once, then not retried
    # answering it in a sweep names the refusal too,
    r = q(tmp_vault, "answer", item, "approve", "--channel", "sweep", check=False)
    assert r.returncode == 1 and "one of apply_keywords" in r.stderr


def test_busy_queue_is_retried_not_settled(tmp_vault, monkeypatch):
    mod = load("apply_ticks")
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    monkeypatch.setattr(mod, "call_answer", lambda vault, t: (
        1, "the queue is being answered by another process (augment_wiki/.queue.lock); retry", ""))
    [res] = mod.apply_all(str(tmp_vault), datetime.date.fromisoformat(TODAY), 14)
    assert res["status"] == "RETRY" and item in queue_text(tmp_vault)
    monkeypatch.undo()
    assert statuses(apply(tmp_vault)) == ["APPLIED"]                                               # next night it applies


# ---- the generator and the page ----

def run_gen(vault, *args):
    return run("gen_briefing.py", vault, *args)


def test_generator_refuses_to_overwrite_day_file(tmp_vault):
    d = tmp_vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True)
    path = d / "briefing-20261208.md"
    path.write_text("# Tuesday 8 December 2026\n\n## Your three\n- [x] CV-261204-1 r1 · ticked by the owner\n", encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    r = run_gen(tmp_vault, "--date", "2026-12-07")                                                  # the morning of the 8th
    assert r.stdout.startswith("already written: augment_wiki/view/briefings/briefing-20261208.md")
    assert not r.stdout.lstrip().startswith("{") and path.read_text(encoding="utf-8") == before
    facts = json.loads(run_gen(tmp_vault, "--date", "2026-12-08").stdout)                          # the 9th has no file yet
    assert facts["write_to"] == "augment_wiki/view/briefings/briefing-20261209.md"


def test_queue_facts_leave_out_held_and_pending(tmp_vault):
    a, b, c = add(tmp_vault), add(tmp_vault, text="c with d"), add(
        tmp_vault, text="e with f", on_approve=("queue for rebuild: augment_wiki/concept/sample-concept.md -- split it",))
    q(tmp_vault, "add", "--type", "Q", "--text", "plain legacy", "--ask", "Say.")
    q(tmp_vault, "answer", a, "hold", "--channel", "sweep")
    q(tmp_vault, "answer", c, "approve", "--channel", "sweep")                                      # pending-rebuild
    facts = json.loads(run_gen(tmp_vault, "--date", "2026-12-07").stdout)
    waiting = [i["id"] for i in facts["queue_awaiting_person"]]
    assert b in waiting and a not in waiting and c not in waiting and len(waiting) == 2


def test_your_three_fact_from_the_ranking_file(tmp_vault):
    a = add(tmp_vault)
    b = add(tmp_vault, text="e with f", on_approve=("queue for rebuild: augment_wiki/concept/sample-concept.md -- split it",))
    c = add(tmp_vault, text="g with h")
    gone = add(tmp_vault, text="i with j")
    q(tmp_vault, "answer", gone, "hold", "--channel", "sweep")
    d = tmp_vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True)
    ranking = {"top": [{"id": a, "rev": 1, "line": "a-note gets  Keyword b-note", "tickable": True},
                       {"id": b, "rev": 1, "line": "split the sample concept", "tickable": False},
                       {"id": gone, "rev": 1, "line": "answered meanwhile", "tickable": True},
                       {"id": c, "rev": 1, "line": "g gets Keyword h", "tickable": True},
                       {"id": "Q-261201-9", "rev": 1, "line": "fourth, never read", "tickable": True}],
               "reasons": {a: "blocks the batch", b: "needs a model"}}
    (d / "ranking-20261208.json").write_text(json.dumps(ranking), encoding="utf-8")
    y = json.loads(run_gen(tmp_vault, "--date", "2026-12-07").stdout)["your_three"]
    assert y["source"] == "augment_wiki/view/briefings/ranking-20261208.json"
    assert [i["id"] for i in y["items"]] == [a, b]                                                 # the third is dropped, three cap
    assert [x["id"] for x in y["dropped"]] == [gone]
    first, second = y["items"]
    assert first["rev"] == 1 and first["why"] == "blocks the batch"                                # the revision ranked still stands
    assert first["tick_line"] == f"- [ ] {a} r1 · a-note gets Keyword b-note · recommend approve: same mechanism"
    assert second["tickable"] is False and second["tick_line"].endswith(" · answer in a sweep") and second["tick_line"].startswith(f"- {b} r1")
    assert y["markdown"].splitlines() == ["## Your three", first["tick_line"], second["tick_line"], "", "Tick: [x] approve, [-] reject, [>] hold. Unticked lines stay open."]
    assert [x["id"] for x in y["items"]] == [a, b] and c not in y["markdown"]
    # an item with no prepared on-approve cannot be ticked, whatever the ranking says
    q(tmp_vault, "add", "--type", "Q", "--text", "plain legacy", "--ask", "Say.")
    legacy = re.search(r"- (Q-\d{6}-\d+) \| plain legacy", queue_text(tmp_vault)).group(1)
    (d / "ranking-20261208.json").write_text(json.dumps({"top": [{"id": legacy, "rev": 1, "line": "plain", "tickable": True}]}), encoding="utf-8")
    [only] = json.loads(run_gen(tmp_vault, "--date", "2026-12-07").stdout)["your_three"]["items"]
    assert only["tickable"] is False and only["recommendation"] is None and only["tick_line"] == f"- {legacy} r1 · plain · answer in a sweep"
    # no ranking file, or one that is not the format: no section, a note saying why
    (d / "ranking-20261208.json").unlink()
    y = json.loads(run_gen(tmp_vault, "--date", "2026-12-07").stdout)["your_three"]
    assert y["items"] == [] and y["markdown"] == "" and "no ranking file" in y["note"]
    (d / "ranking-20261208.json").write_text('{"top": "nope"}', encoding="utf-8")
    assert json.loads(run_gen(tmp_vault, "--date", "2026-12-07").stdout)["your_three"]["items"] == []


def test_ranking_entry_for_a_changed_revision_is_dropped(tmp_vault):
    a, b = add(tmp_vault), add(tmp_vault, text="c with d")
    d = tmp_vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True)
    (d / "ranking-20261208.json").write_text(json.dumps({"top": [
        {"id": a, "rev": 1, "line": "described at r1", "tickable": True},
        {"id": b, "rev": 1, "line": "c gets Keyword d", "tickable": True}]}), encoding="utf-8")
    q(tmp_vault, "update", a, "--on-approve", cmd("--other"), "--on-reject", "none")              # r2 after the ranking
    y = json.loads(run_gen(tmp_vault, "--date", "2026-12-07").stdout)["your_three"]
    assert y["dropped"] == [{"id": a, "why": "changed since ranked"}]
    assert [i["id"] for i in y["items"]] == [b] and a not in y["markdown"] and "described at r1" not in y["markdown"]


def test_your_three_rendered_with_non_tickable_marker(tmp_vault):
    d = tmp_vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True)
    lines = [tick("CV-261204-1", 2, "x"), tick("CV-261204-2", 1, " "), tick("Q-261204-3", 1, ">"),
             "- MB-261203-4 r1 · split of a note · recommend hold: needs the target notes · answer in a sweep",
             "  - the owner's own sub-bullet"]
    briefing(tmp_vault, "2026-12-08", lines)
    out = tmp_vault / "page.html"
    run("render_briefing.py", tmp_vault, "--out", out)
    page = out.read_text(encoding="utf-8")
    assert "Tick them in Obsidian, or answer in a sweep." in page
    assert page.count('<li class="tick"') == 4 and page.count('<li class="tick" data-id=') == 3
    assert "ticked: approve" in page and "not ticked" in page and "ticked: hold" in page
    assert re.search(r'<span class="st st-sweep">answer in a sweep</span><code>MB-261203-4 r1</code>', page)
    assert "<input" not in page and "owner's own sub-bullet" not in page                              # no form inputs on the lines; the owner's notes stay in Obsidian
    assert page.count("answer in a sweep") >= 3                                                      # legend, marker, line's own ending


# ---- a quiet night has no ranking file of its own ----

def test_a_quiet_night_after_an_older_ranking_still_renders_the_open_items(tmp_vault):
    a, b = add(tmp_vault), add(tmp_vault, text="c with d")
    ranking_for(tmp_vault, "2026-12-05", [{"id": a, "rev": 1, "line": "a gets Keyword b", "tickable": True},
                                          {"id": b, "rev": 1, "line": "c gets Keyword d", "tickable": True}])
    ranking_for(tmp_vault, "2026-12-09", [{"id": b, "rev": 1, "line": "dated after the morning", "tickable": True}])
    y = json.loads(run_gen(tmp_vault, "--date", "2026-12-06").stdout)["your_three"]                 # the morning of the 7th: no ranking-20261207
    assert y["source"] == "augment_wiki/view/briefings/ranking-20261205.json"                      # the newest on or before it
    assert [i["id"] for i in y["items"]] == [a, b] and y["dropped"] == []
    q(tmp_vault, "update", a, "--on-approve", cmd("--other"), "--on-reject", "none")                # an older entry's revision moved: still dropped
    y = json.loads(run_gen(tmp_vault, "--date", "2026-12-06").stdout)["your_three"]
    assert [i["id"] for i in y["items"]] == [b] and y["dropped"] == [{"id": a, "why": "changed since ranked"}]


def test_not_tickable_reads_the_newest_ranking_on_or_before_the_briefing(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, WED, [tick(item, 1, "x")])                                                  # no ranking-20261209 (a quiet night)
    ranking_for(tmp_vault, TUE, [{"id": item, "rev": 1, "tickable": False}])
    r = apply(tmp_vault)
    assert statuses(r) == ["SKIPPED"] and "not tickable" in r.stdout and calls(tmp_vault) == []


def test_a_changed_mark_on_an_item_already_applied_is_reported_not_silent(tmp_vault):
    item = add(tmp_vault)
    briefing(tmp_vault, MON, [tick(item, 1, "x")])
    assert statuses(apply(tmp_vault)) == ["APPLIED"]
    assert apply(tmp_vault).stdout.strip() == ""                                                   # the same mark again: nothing to say
    briefing(tmp_vault, MON, [tick(item, 1, "-")])                                                 # the owner changes his mind in the old briefing
    r = apply(tmp_vault)
    assert statuses(r) == ["IGNORED"] and f"IGNORED {item} r1 (briefing {MON}) reject: already applied as approve" in r.stdout
    assert calls(tmp_vault) == [["--approved"]]                                                    # nothing run twice
