"""Prepared decisions on the vault queue: revisions, states and the one answer path ticks and sweeps share.

Prepared commands must name an allowlisted plugin script, so these tests point
`CLAUDE_PLUGIN_ROOT` at a tiny fake plugin whose `scripts/note_record.py` records its
arguments to `calls.jsonl` in the vault and obeys `--touch PATH`, `--sleep S` and `--fail N`.
"""
import datetime
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time

import pytest

from conftest import SCRIPTS

TODAY = datetime.date.today()
YYMMDD = TODAY.strftime("%y%m%d")
MARK = "## Queued for confirmation"
HEADER = "# VERIFY / DREAM queue\n\nLast regenerated: 2026-12-01\n\n"

FAKE = r'''import json, sys, time
args = sys.argv[1:]
with open("calls.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")
i = 0
while i < len(args):
    if args[i] == "--touch":
        with open(args[i + 1], "a", encoding="utf-8") as f:
            f.write("x\n")
        i += 2
    elif args[i] == "--sleep":
        time.sleep(float(args[i + 1]))
        i += 2
    elif args[i] == "--fail":
        print("boom-line")
        sys.exit(int(args[i + 1]))
    else:
        i += 1
'''
ROOT = {}


@pytest.fixture(autouse=True)
def fake_plugin(tmp_path_factory):
    root = tmp_path_factory.mktemp("fake plugin's root")            # a space and an apostrophe
    (root / "scripts").mkdir()
    (root / "scripts" / "note_record.py").write_text(FAKE, encoding="utf-8")
    ROOT["path"] = str(root)
    yield root


def env():
    return dict(os.environ, CLAUDE_PLUGIN_ROOT=ROOT["path"])


def cmd(*args):
    """A prepared command calling the fake `note_record.py`."""
    return 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/note_record.py" ' + " ".join(shlex.quote(a) for a in args)


def q(vault, *args, check=True):
    r = subprocess.run([sys.executable, str(SCRIPTS / "sweep_queue.py"), str(vault), *map(str, args)],
                       capture_output=True, text=True, env=env())
    if check:
        assert r.returncode == 0, r.stdout + r.stderr
    return r


def calls(vault):
    p = vault / "calls.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def read_queue(vault):
    return (vault / "augment_wiki" / "verify-queue.md").read_text(encoding="utf-8")


def write_queue(vault, text):
    (vault / "augment_wiki" / "verify-queue.md").write_text(text, encoding="utf-8")


def read_archive(vault):
    p = vault / "augment_wiki" / "verify-queue.archive.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def load(name):
    spec = importlib.util.spec_from_file_location("td_" + name, SCRIPTS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


APPROVE = cmd("--touch", "approved.txt")


def add(vault, type_="CV", on_approve=None, on_reject=None, signals="age=2 blocks=yes settles=1",
        recommendation="approve", reason="both rest on the same mechanism"):
    on_approve = (APPROVE,) if on_approve is None else on_approve
    args = ["add", "--type", type_, "--text", "`a-note` with `b-note`", "--ask", "Tag or dismiss."]
    if recommendation:
        args += ["--recommendation", recommendation, "--reason", reason]
    for c in on_approve:
        args += ["--on-approve", c]
    if on_reject is not None:
        args += ["--on-reject", on_reject]
    if signals:
        args += ["--signals", signals]
    return q(vault, *args).stdout.strip()


def ids(vault, *flags):
    return [l.split(" | ")[0][2:] for l in q(vault, "list", *flags).stdout.splitlines()]


def ranked(vault):
    return json.loads(q(vault, "ranked", "--json").stdout)


def gate(vault):
    return subprocess.run([sys.executable, str(SCRIPTS / "gen_relations.py"), str(vault), "--status"],
                          capture_output=True, text=True).stdout


# ---- the item as written ----

def test_add_writes_the_prepared_lines(tmp_vault):
    cid = add(tmp_vault, on_reject="none")
    assert cid == f"CV-{YYMMDD}-1"
    text = read_queue(tmp_vault)
    block = text[text.index(f"- {cid} |"):].split("\n\n")[0].splitlines()
    assert block[0] == f"- {cid} | `a-note` with `b-note` | Tag or dismiss."
    assert re.fullmatch(r"  - rev: 1 actions=[0-9a-f]{8}", block[1])
    assert block[2:] == [
        "  - state: open",
        "  - recommendation: approve: both rest on the same mechanism",
        f"  - on-approve: `{APPROVE}`",
        "  - on-reject: none",
        "  - signals: age=2 blocks=yes settles=1",
    ]
    [r] = ranked(tmp_vault)
    assert r["id"] == cid and r["rev"] == 1 and r["recommendation"] == "approve" and r["tickable"] is True
    assert r["signals"] == {"age": 2, "blocks": "yes", "settles": 1} and r["approve"] == "commands"
    assert r["sealed"] is True


def test_add_refuses_malformed_prepared_fields(tmp_vault):
    base = ["add", "--type", "CV", "--text", "t", "--ask", "a"]
    assert q(tmp_vault, *base, "--recommendation", "maybe", "--reason", "r", check=False).returncode == 1
    assert q(tmp_vault, *base, "--recommendation", "approve", check=False).returncode == 1           # no reason
    assert q(tmp_vault, *base, "--signals", "age=two", check=False).returncode == 1
    assert q(tmp_vault, *base, "--on-approve", APPROVE, "--on-approve",
             "queue for rebuild: augment_wiki/concept/x.md -- split", check=False).returncode == 1  # mixed
    assert q(tmp_vault, *base, "--on-approve", "queue for rebuild: augment_wiki/concept/x.md", check=False).returncode == 1
    assert q(tmp_vault, *base, "--on-approve", APPROVE + "\n" + APPROVE, check=False).returncode == 2
    assert not (tmp_vault / "augment_wiki" / "verify-queue.md").exists()


def test_add_refuses_commands_outside_the_allowed_form(tmp_vault):
    base = ["add", "--type", "CV", "--text", "t", "--ask", "a"]
    for bad, why in ((APPROVE + "; rm -rf notes", "';'"),
                     (APPROVE + " $(id)", "no `$`"),
                     (APPROVE + " `id`", "backtick"),
                     (APPROVE + " && echo x", "'&&'"),
                     (APPROVE + " > out.txt", "'>'"),
                     ('python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gen_hubs.py" .', "one of apply_keywords"),
                     ('python3 /tmp/note_record.py .', "one of apply_keywords"),
                     ("echo approved", "one of apply_keywords"),
                     # a nested queue command would wait on its parent's lock and fail
                     ('python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_queue.py" . resolve CV-1 --note x', "one of apply_keywords")):
        for flag in ("--on-approve", "--on-reject"):
            r = q(tmp_vault, *base, flag, bad, check=False)
            assert r.returncode == 2 and why in r.stderr, (bad, r.stderr)
    assert not (tmp_vault / "augment_wiki" / "verify-queue.md").exists()


def test_update_refuses_a_queue_command_in_a_prepared_command(tmp_vault):
    cid = add(tmp_vault)
    nested = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_queue.py" . resolve CV-1 --note x'
    assert "sweep_queue" not in _queue_items().ALLOWED_SCRIPTS
    for flag in ("--on-approve", "--on-reject"):
        r = q(tmp_vault, "update", cid, flag, nested, check=False)
        assert r.returncode == 2 and "one of apply_keywords" in r.stderr, r.stderr
    assert "sweep_queue.py\" ." not in read_queue(tmp_vault)


def _queue_items():
    return load("_queue_items")


def test_add_without_prepared_fields_keeps_the_plain_shape(tmp_vault):
    q(tmp_vault, "add", "--type", "Q", "--text", "plain", "--ask", "Say.")
    assert f"- Q-{YYMMDD}-1 | plain | Say.\n" in read_queue(tmp_vault)
    assert "rev:" not in read_queue(tmp_vault)


def test_path_with_spaces_and_apostrophe_round_trips_and_runs(tmp_vault):
    (tmp_vault / "notes" / "It's a note").mkdir(parents=True)
    target = "notes/It's a note/done; really.md"
    cid = add(tmp_vault, on_approve=(cmd("--touch", target, "a|b"),))
    q(tmp_vault, "answer", cid, "approve", "--channel", "sweep")
    assert (tmp_vault / target).exists()
    assert calls(tmp_vault) == [["--touch", target, "a|b"]]                     # arguments exactly, no shell


# ---- update and revisions ----

def test_update_bumps_rev_and_refuses_after_answer(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "update", cid, "--reason", "a sharper reason")
    assert ranked(tmp_vault)[0]["rev"] == 2 and ranked(tmp_vault)[0]["reason"] == "a sharper reason"
    q(tmp_vault, "update", cid, "--on-approve", cmd("--touch", "one.txt"), "--on-approve", cmd("--touch", "two.txt"))
    assert ranked(tmp_vault)[0]["rev"] == 3 and ranked(tmp_vault)[0]["sealed"] is True
    assert "approved.txt" not in read_queue(tmp_vault)
    q(tmp_vault, "update", cid, "--signals", "age=5 blocks=yes settles=1")     # signals are not the decision
    assert ranked(tmp_vault)[0]["rev"] == 3 and ranked(tmp_vault)[0]["signals"]["age"] == 5
    assert q(tmp_vault, "update", cid, check=False).returncode == 2              # nothing to change
    assert q(tmp_vault, "update", cid, "--on-reject", "echo no", check=False).returncode == 2
    q(tmp_vault, "answer", cid, "hold", "--channel", "tick", "--rev", "3")
    before = read_queue(tmp_vault)
    r = q(tmp_vault, "update", cid, "--reason", "too late", check=False)
    assert r.returncode == 3 and "already answered" in r.stderr
    assert read_queue(tmp_vault) == before
    q(tmp_vault, "update", cid, "--signals", "age=6 blocks=yes settles=1")     # age alone: still held
    assert "signals: age=6" in read_queue(tmp_vault) and "rev: 3 " in read_queue(tmp_vault)
    assert ids(tmp_vault, "--held") == [cid]
    assert q(tmp_vault, "update", "CV-999999-9", "--reason", "x", check=False).returncode == 1


def test_update_prepares_a_legacy_item(tmp_vault):
    write_queue(tmp_vault, HEADER + f"{MARK}\n\n- Q-1027-3 | Invented open question | Re-read, or mark.\n")
    q(tmp_vault, "update", "Q-1027-3", "--recommendation", "reject", "--reason", "already covered",
      "--on-reject", "none")
    text = read_queue(tmp_vault)
    assert re.search(r"- Q-1027-3 \| Invented open question \| Re-read, or mark\.\n  - rev: 2 actions=[0-9a-f]{8}\n"
                     r"  - state: open\n", text)
    q(tmp_vault, "answer", "Q-1027-3", "reject", "--channel", "sweep", "--rev", "2")
    assert "Q-1027-3" not in read_queue(tmp_vault) and "Q-1027-3" in read_archive(tmp_vault)


def test_hand_edited_command_makes_answer_report_changed(tmp_vault):
    cid = add(tmp_vault, on_reject=cmd("--touch", "dismissed.txt"))
    write_queue(tmp_vault, read_queue(tmp_vault).replace("approved.txt", "other.txt"))   # an edit in Obsidian
    before = read_queue(tmp_vault)
    for verdict in ("approve", "reject", "hold"):
        r = q(tmp_vault, "answer", cid, verdict, "--channel", "tick", "--rev", "1", check=False)
        assert r.returncode == 3 and "changed since you ticked" in r.stderr and "edited by hand" in r.stderr
    assert calls(tmp_vault) == [] and read_queue(tmp_vault) == before
    assert ranked(tmp_vault)[0]["sealed"] is False
    q(tmp_vault, "update", cid, "--signals", "age=9 blocks=yes settles=1")     # signals never re-seal
    assert q(tmp_vault, "answer", cid, "approve", "--channel", "sweep", check=False).returncode == 3
    r = q(tmp_vault, "update", cid, "--reason", "x", check=False)               # one field cannot re-seal both
    assert r.returncode == 3 and "changed by hand" in r.stderr
    assert q(tmp_vault, "update", cid, "--on-approve", APPROVE, check=False).returncode == 3
    q(tmp_vault, "update", cid, "--on-approve", APPROVE, "--on-reject", "none")
    q(tmp_vault, "answer", cid, "approve", "--channel", "sweep", "--rev", "2")
    assert calls(tmp_vault) == [["--touch", "approved.txt"]]


# ---- answer ----

def test_answer_approve_runs_commands_and_resolves(tmp_vault):
    cid = add(tmp_vault, on_approve=(cmd("--touch", "one.txt"), cmd("--touch", "notes/two.txt")))
    (tmp_vault / "notes").mkdir(exist_ok=True)
    r = q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "1", "--date", "2026-12-04",
          "--note", "from the briefing")
    assert (tmp_vault / "one.txt").exists() and (tmp_vault / "notes" / "two.txt").exists()   # from the vault root
    assert calls(tmp_vault) == [["--touch", "one.txt"], ["--touch", "notes/two.txt"]]       # in order
    assert "resolved" in r.stdout
    assert cid not in read_queue(tmp_vault) and ids(tmp_vault) == []
    arch = read_archive(tmp_vault)
    assert f"- {cid} |" in arch and "  - state: resolved" in arch
    assert "  - **2026-12-04 (VERIFY, person):** approve, tick r1. from the briefing" in arch
    assert not (tmp_vault / "augment_wiki" / ".queue.lock").exists()


def test_answer_failed_command_keeps_item_open(tmp_vault):
    fail = cmd("--fail", "4")
    cid = add(tmp_vault, on_approve=(cmd("--touch", "first.txt"), fail, cmd("--touch", "third.txt")))
    r = q(tmp_vault, "answer", cid, "approve", "--channel", "sweep", "--date", "2026-12-04", check=False)
    assert r.returncode == 1
    assert fail in r.stderr and "exited 4" in r.stderr and "boom-line" in r.stderr
    assert (tmp_vault / "first.txt").exists() and not (tmp_vault / "third.txt").exists()   # stops at the failure
    assert ids(tmp_vault, "--open") == [cid] and read_archive(tmp_vault) == ""
    text = read_queue(tmp_vault)
    assert "  - state: open" in text
    assert f"**2026-12-04 (sweep_queue): approve failed** sweep r1. `{fail}` exited 4: boom-line" in text
    assert "(VERIFY, person)" not in text                                        # a failure is not an answer
    assert not (tmp_vault / "augment_wiki" / ".queue.lock").exists()
    q(tmp_vault, "update", cid, "--on-approve", cmd("--touch", "fixed.txt"))     # still unanswered, so preparable
    q(tmp_vault, "answer", cid, "approve", "--channel", "sweep")
    assert (tmp_vault / "fixed.txt").exists() and ids(tmp_vault) == []


def test_answer_command_timeout_is_a_failure(tmp_vault):
    sq = load("sweep_queue")
    failure = sq.run_commands(str(tmp_vault), [cmd("--touch", "before.txt"), cmd("--sleep", "5")], timeout=1,
                              plugin_root=ROOT["path"])
    assert failure[0] == cmd("--sleep", "5") and "timed out after 1 s" in failure[1]
    assert (tmp_vault / "before.txt").exists()


def test_answer_reject_runs_on_reject(tmp_vault):
    cid = add(tmp_vault, on_reject=cmd("--touch", "dismissed.txt"))
    q(tmp_vault, "answer", cid, "reject", "--channel", "sweep", "--date", "2026-12-04", "--note", "vocabulary only")
    assert (tmp_vault / "dismissed.txt").exists() and not (tmp_vault / "approved.txt").exists()
    assert "**2026-12-04 (VERIFY, person):** reject, sweep r1. vocabulary only" in read_archive(tmp_vault)
    nid = add(tmp_vault, on_reject="none")
    q(tmp_vault, "answer", nid, "reject", "--channel", "tick")                  # none: resolves, runs nothing
    assert ids(tmp_vault) == [] and nid in read_archive(tmp_vault)
    fid = add(tmp_vault, on_reject=cmd("--fail", "2"))
    assert q(tmp_vault, "answer", fid, "reject", "--channel", "tick", check=False).returncode == 1
    assert ids(tmp_vault, "--open") == [fid]


def test_two_concurrent_answers_apply_once(tmp_vault):
    cid = add(tmp_vault, on_approve=(cmd("--sleep", "1.5", "--touch", "approved.txt"),))
    base = [sys.executable, str(SCRIPTS / "sweep_queue.py"), str(tmp_vault), "answer", cid, "approve", "--rev", "1"]
    first = subprocess.Popen(base + ["--channel", "tick"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, env=env())
    lock = tmp_vault / "augment_wiki" / ".queue.lock"
    deadline = time.time() + 10
    while not calls(tmp_vault) and time.time() < deadline:                       # the first's command is running
        time.sleep(0.02)
    assert calls(tmp_vault)
    second = subprocess.run(base + ["--channel", "sweep"], capture_output=True, text=True, env=env())
    out, err = first.communicate(timeout=30)
    assert first.returncode == 0, out + err
    assert second.returncode == 3 and "already settled: approve, tick r1" in second.stderr
    assert len(calls(tmp_vault)) == 1                                           # the command ran once
    assert (tmp_vault / "approved.txt").read_text().count("x") == 1
    assert read_archive(tmp_vault).count(f"- {cid} |") == 1 and not lock.exists()


def test_stale_lock_is_broken_and_live_lock_refuses(tmp_vault):
    cid = add(tmp_vault)
    lock = tmp_vault / "augment_wiki" / ".queue.lock"
    lock.write_text("99999 old\n", encoding="utf-8")
    old = time.time() - 120
    os.utime(lock, (old, old))
    q(tmp_vault, "answer", cid, "hold", "--channel", "sweep")                   # a dead holder's lock is broken
    assert not lock.exists()
    sq = load("sweep_queue")
    sq.LOCK_WAIT = 0.2
    lock.write_text("1 now\n", encoding="utf-8")
    with pytest.raises(sq.QueueError, match="being answered by another process"):
        sq.answer_item(str(tmp_vault), cid, "approve", "sweep")
    assert lock.exists() and calls(tmp_vault) == []


def test_item_leaving_the_queue_while_commands_ran_reports_a_possible_double(tmp_vault):
    sq = load("sweep_queue")
    cid = add(tmp_vault)
    real = sq.run_commands

    def run_and_remove(vault, commands, timeout, log=None, lock=None):
        out = real(vault, commands, timeout, log, lock, plugin_root=ROOT["path"])
        text = read_queue(tmp_vault)
        write_queue(tmp_vault, text[:text.index(f"- {cid} |")])                 # gone, as if answered elsewhere
        return out
    sq.run_commands = run_and_remove
    with pytest.raises(sq.Settled, match="may have been answered twice"):
        sq.answer_item(str(tmp_vault), cid, "approve", "sweep")


def test_hold_is_an_answer_but_item_stays(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "answer", cid, "hold", "--channel", "tick", "--rev", "1", "--date", "2026-12-04", "--note", "after the meeting")
    assert calls(tmp_vault) == []
    assert ids(tmp_vault, "--held") == [cid] and ids(tmp_vault, "--open") == [] and ids(tmp_vault) == [cid]
    text = read_queue(tmp_vault)
    assert "  - state: held" in text
    assert "  - **2026-12-04 (VERIFY, person): held** tick r1. after the meeting" in text
    assert ranked(tmp_vault) == []                                               # leaves the ranking pool
    ledger = load("ledger")
    block = text[text.index(f"- {cid} |"):].split("\n\n")[0]
    assert ledger.item_is_held(block) and ledger.item_state(block) == "held"
    assert "OUTSTANDING" not in gate(tmp_vault)                                  # held gates nothing
    r = q(tmp_vault, "answer", cid, "hold", "--channel", "tick", check=False)  # a tick re-read next night
    assert r.returncode == 3 and "already settled: hold, tick r1 on 2026-12-04" in r.stderr
    assert read_queue(tmp_vault) == text


def test_held_item_can_later_be_approved(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "hold", cid, "--note", "wait")                                 # the sweep's own hold command
    assert ids(tmp_vault, "--held") == [cid]
    q(tmp_vault, "answer", cid, "approve", "--channel", "sweep", "--rev", "1")
    assert (tmp_vault / "approved.txt").exists() and ids(tmp_vault) == []
    arch = read_archive(tmp_vault)
    assert arch.index("held** sweep r1. wait") < arch.index("approve, sweep r1.")


def test_held_item_reopens_when_blocks_or_settles_change(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "answer", cid, "hold", "--channel", "tick", "--rev", "1")
    q(tmp_vault, "update", cid, "--signals", "age=30 blocks=yes settles=1")    # age alone: stays held
    assert ids(tmp_vault, "--held") == [cid] and ranked(tmp_vault) == []
    q(tmp_vault, "update", cid, "--signals", "age=31 blocks=yes settles=3", "--date", "2026-12-06")
    assert ids(tmp_vault, "--open") == [cid] and [r["id"] for r in ranked(tmp_vault)] == [cid]
    text = read_queue(tmp_vault)
    assert "  - **2026-12-06 (sweep_queue): reopened** signals changed: settles=1->3" in text
    assert "rev: 1 " in text                                                     # reopening is not a revision
    assert "OUTSTANDING" in gate(tmp_vault)                                      # awaiting the person again
    q(tmp_vault, "update", cid, "--reason", "now it settles three")             # unanswered again: preparable
    q(tmp_vault, "answer", cid, "hold", "--channel", "tick", "--rev", "2")
    q(tmp_vault, "update", cid, "--signals", "age=32 blocks=no settles=3")
    assert ids(tmp_vault, "--open") == [cid]


def test_reopen_returns_a_held_item_to_open(tmp_vault):
    cid = add(tmp_vault)
    assert q(tmp_vault, "reopen", cid, "--note", "x", check=False).returncode == 1     # open: refused
    q(tmp_vault, "answer", cid, "hold", "--channel", "tick", "--rev", "1")
    q(tmp_vault, "reopen", cid, "--note", "ask again after the meeting", "--date", "2026-12-07")
    assert ids(tmp_vault, "--open") == [cid] and [r["id"] for r in ranked(tmp_vault)] == [cid]
    assert "  - **2026-12-07 (VERIFY, person):** reopened. ask again after the meeting" in read_queue(tmp_vault)
    q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "1")
    r = q(tmp_vault, "reopen", cid, "--note", "x", check=False)
    assert r.returncode == 3 and "already settled" in r.stderr
    write_queue(tmp_vault, HEADER + f"{MARK}\n\n- Q-1027-3 | Invented | Ask. **2026-11-19 (VERIFY, person):** held.\n")
    q(tmp_vault, "reopen", "Q-1027-3", "--note", "again")                       # a legacy held item too
    assert ids(tmp_vault, "--open") == ["Q-1027-3"]


def test_second_answer_reports_already_settled(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "answer", cid, "approve", "--channel", "sweep", "--date", "2026-12-04")
    for verdict, channel in (("approve", "tick"), ("reject", "sweep"), ("hold", "tick")):
        r = q(tmp_vault, "answer", cid, verdict, "--channel", channel, "--rev", "1", check=False)
        assert r.returncode == 3 and "already settled: approve, sweep r1 on 2026-12-04" in r.stderr
    assert len(calls(tmp_vault)) == 1                                            # never applied twice
    assert read_archive(tmp_vault).count(f"- {cid} |") == 1


def test_stale_rev_reports_changed(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "update", cid, "--recommendation", "reject", "--reason", "on second thought")
    before = read_queue(tmp_vault)
    r = q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "1", check=False)
    assert r.returncode == 3 and "changed since you ticked: now r2" in r.stderr
    assert calls(tmp_vault) == [] and read_queue(tmp_vault) == before
    q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "2")
    assert (tmp_vault / "approved.txt").exists()


def test_rebuild_action_goes_pending_then_resolves(tmp_vault):
    cid = add(tmp_vault, type_="SL", on_approve=("queue for rebuild: augment_wiki/concept/sample-concept.md -- split into two notes",))
    assert ranked(tmp_vault)[0]["approve"] == "rebuild"
    q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "1", "--date", "2026-12-04")
    assert ids(tmp_vault, "--pending") == [cid] and ids(tmp_vault, "--open") == [] and ranked(tmp_vault) == []
    text = read_queue(tmp_vault)
    assert "  - state: pending-rebuild" in text and "approve, tick r1." in text
    assert "OUTSTANDING" not in gate(tmp_vault)                                  # answered: not awaiting the person
    r = q(tmp_vault, "answer", cid, "reject", "--channel", "sweep", check=False)
    assert r.returncode == 3 and "already settled: approve, tick r1 on 2026-12-04 (pending rebuild)" in r.stderr
    assert q(tmp_vault, "update", cid, "--reason", "x", check=False).returncode == 3
    assert q(tmp_vault, "reopen", cid, "--note", "x", check=False).returncode == 3
    pend = load("sweep_queue").pending_rebuilds(str(tmp_vault))
    assert pend == [{"id": cid, "note": "augment_wiki/concept/sample-concept.md", "instruction": "split into two notes"}]
    q(tmp_vault, "resolve-rebuild", cid, "--note", "split by dream-run-x", "--date", "2026-12-05")
    assert ids(tmp_vault) == []
    arch = read_archive(tmp_vault)
    assert "  - state: resolved" in arch and "  - **Resolved 2026-12-05:** split by dream-run-x" in arch
    assert q(tmp_vault, "resolve-rebuild", cid, "--note", "again", check=False).returncode == 3
    oid = add(tmp_vault)
    assert q(tmp_vault, "resolve-rebuild", oid, "--note", "n", check=False).returncode == 1  # not pending


def test_answer_usage_and_unknown_ids(tmp_vault):
    cid = add(tmp_vault)
    assert q(tmp_vault, "answer", cid, "maybe", "--channel", "tick", check=False).returncode == 2
    assert q(tmp_vault, "answer", cid, "approve", check=False).returncode == 2              # channel required
    assert q(tmp_vault, "answer", cid, "approve", "--channel", "mail", check=False).returncode == 2
    assert q(tmp_vault, "answer", "CV-999999-9", "approve", "--channel", "tick", check=False).returncode == 1
    assert ids(tmp_vault, "--open") == [cid]


# ---- legacy items ----

LEGACY = f"""{MARK}

- ~~Q-1027-1 | Invented question one | Confirm it.~~ **Resolved 2026-11-19 (VERIFY, person: act as proposed).** Done.
- Q-1027-3 | Invented open question | Re-read, or mark. **2026-11-19 (VERIFY, person):** hold; re-read first. **2026-12-03 (VERIFY, person):** held.
- Q-1129-1 | Invented package rebuilt | Upload it. **2026-12-03 (VERIFY, person):** your action: upload.
- CV-2026-12-03-1 | `a-note` with `b-note` | Tag or dismiss.

## Previous run (log)

**2026-12-03, DREAM.** Run.
"""


def ranking_file(vault, day, top):
    d = vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"ranking-{day}.json").write_text(json.dumps({"top": top, "reasons": {}}), encoding="utf-8")


def ranked_ids(vault):
    return [r["id"] for r in ranked(vault)]


def test_ranked_prints_the_nights_three_first_then_the_rest_by_a_fixed_key(tmp_vault):
    a = add(tmp_vault, signals="age=9 blocks=no settles=1")
    b = add(tmp_vault, signals="age=1 blocks=yes settles=0")
    c = add(tmp_vault, signals="age=3 blocks=no settles=4")
    d = add(tmp_vault, signals="age=7 blocks=no settles=4")
    e = add(tmp_vault, signals="age=2 blocks=yes settles=2")
    f = add(tmp_vault, signals=None)                                        # no signals: last
    # no ranking file: the fixed key, blocking first, then what settles most, then what has waited longest
    fixed = [e, b, d, c, a, f]
    assert ranked_ids(tmp_vault) == fixed
    # the latest ranking's items lead, in its order; an older ranking file is ignored
    ranking_file(tmp_vault, "20261201", [{"id": a, "rev": 1}])
    ranking_file(tmp_vault, "20261203", [{"id": c, "rev": 1}, {"id": a, "rev": 1}, {"id": f, "rev": 1}])
    assert ranked_ids(tmp_vault) == [c, a, f, e, b, d]
    # an item whose revision changed since the ranking, or that is no longer open, is not led by it
    q(tmp_vault, "update", a, "--reason", "a sharper reason")                 # a is r2 now
    q(tmp_vault, "answer", f, "hold", "--channel", "sweep")
    got = ranked_ids(tmp_vault)
    assert got == [c, e, b, d, a] and f not in got
    # every open item appears once, and the order is the same on every run
    assert sorted(got) == sorted(r["id"] for r in ranked(tmp_vault)) and len(set(got)) == len(got)
    runs = {tuple(ranked_ids(tmp_vault)) for _ in range(3)}
    assert runs == {tuple(got)}
    text = [l.split(" r")[0] for l in q(tmp_vault, "ranked").stdout.splitlines()]
    assert text == got                                                        # the plain listing follows the same order


def test_ranked_pool_ignores_the_ranking_file(tmp_vault):
    a = add(tmp_vault, signals="age=9 blocks=no settles=1")
    b = add(tmp_vault, signals="age=1 blocks=yes settles=0")
    c = add(tmp_vault, signals="age=3 blocks=no settles=4")
    ranking_file(tmp_vault, "20261203", [{"id": a, "rev": 1}, {"id": c, "rev": 1}])
    assert ranked_ids(tmp_vault) == [a, c, b]                                  # the sweep's order: yesterday's lead first
    pool = [r["id"] for r in json.loads(q(tmp_vault, "ranked", "--json", "--pool").stdout)]
    assert pool == [b, c, a]                                                   # the night's input: the fixed key alone
    assert [l.split(" r")[0] for l in q(tmp_vault, "ranked", "--pool").stdout.splitlines()] == pool
    assert pool == [r["id"] for r in ranked_pool_module(tmp_vault)]


def ranked_pool_module(vault):
    return load("sweep_queue").ranked_items(str(vault), lead=False)


def test_the_rank_phase_reads_the_pool_not_the_sweeps_order():
    ref = (SCRIPTS.parent / "skills" / "dream" / "references" / "rank.md").read_text(encoding="utf-8")
    assert "sweep_queue.py\" <vault> ranked --json --pool" in ref
    sweep = (SCRIPTS.parent / "skills" / "sweep" / "SKILL.md").read_text(encoding="utf-8")
    assert "--pool" not in sweep


def test_ranked_survives_an_unreadable_ranking_file(tmp_vault):
    a = add(tmp_vault, signals="age=1 blocks=no settles=0")
    b = add(tmp_vault, signals="age=1 blocks=yes settles=0")
    d = tmp_vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True)
    (d / "ranking-20261203.json").write_text("{not json", encoding="utf-8")
    assert ranked_ids(tmp_vault) == [b, a]
    (d / "ranking-20261203.json").write_text('{"top": "nope"}', encoding="utf-8")
    assert ranked_ids(tmp_vault) == [b, a]


def test_legacy_items_without_fields_still_list_and_resolve(tmp_vault):
    write_queue(tmp_vault, HEADER + LEGACY)
    assert ids(tmp_vault) == ["Q-1027-3", "Q-1129-1", "CV-2026-12-03-1"]
    assert ids(tmp_vault, "--held") == ["Q-1027-3"] and ids(tmp_vault, "--open") == ["Q-1129-1", "CV-2026-12-03-1"]
    assert [r["id"] for r in ranked(tmp_vault)] == ["Q-1129-1", "CV-2026-12-03-1"]
    assert all(r["tickable"] is False and r["rev"] == 1 for r in ranked(tmp_vault))
    r = q(tmp_vault, "answer", "Q-1129-1", "approve", "--channel", "tick", check=False)
    assert r.returncode == 1 and "no prepared on-approve" in r.stderr
    assert ids(tmp_vault, "--open") == ["Q-1129-1", "CV-2026-12-03-1"]
    q(tmp_vault, "answer", "CV-2026-12-03-1", "hold", "--channel", "sweep", "--date", "2026-12-04", "--note", "later")
    assert "- CV-2026-12-03-1 | `a-note` with `b-note` | Tag or dismiss. **2026-12-04 (VERIFY, person): held** sweep r1. later" \
        in read_queue(tmp_vault)
    assert ids(tmp_vault, "--held") == ["Q-1027-3", "CV-2026-12-03-1"]
    q(tmp_vault, "answer", "Q-1027-3", "reject", "--channel", "sweep", "--date", "2026-12-04", "--note", "covered")
    assert "Q-1027-3" not in read_queue(tmp_vault)
    assert "**2026-12-04 (VERIFY, person):** reject, sweep r1. covered **Resolved 2026-12-04:** rejected" in read_archive(tmp_vault)
    r = q(tmp_vault, "answer", "Q-1027-3", "approve", "--channel", "tick", check=False)
    assert r.returncode == 3 and "already settled: reject, sweep r1 on 2026-12-04" in r.stderr
    r = q(tmp_vault, "answer", "Q-1027-1", "approve", "--channel", "tick", check=False)
    assert r.returncode == 3 and "already settled: resolved 2026-11-19" in r.stderr  # struck, still in the tail
    q(tmp_vault, "resolve", "Q-1129-1", "--note", "uploaded")
    q(tmp_vault, "hold", "CV-2026-12-03-1", "--note", "still later")            # legacy hold repeats as before
    assert ids(tmp_vault) == ["CV-2026-12-03-1"]
    q(tmp_vault, "archive", "--all-resolved")
    assert ids(tmp_vault) == ["CV-2026-12-03-1"]


def test_resolve_on_a_prepared_item_archives_it_with_its_lines(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "resolve", cid, "--note", "obsolete", "--date", "2026-12-04")
    arch = read_archive(tmp_vault)
    assert "  - state: resolved" in arch and "  - **Resolved 2026-12-04:** obsolete" in arch
    assert calls(tmp_vault) == []
    r = q(tmp_vault, "answer", cid, "approve", "--channel", "tick", check=False)
    assert r.returncode == 3 and "already settled: resolved 2026-12-04" in r.stderr


def test_state_helper_reads_both_forms():
    ledger = load("ledger")
    assert ledger.item_state("- Q-1 | a | b") == "open"
    assert ledger.item_state("- Q-1 | a | b **2026-12-03 (VERIFY, person): held** x") == "held"
    assert ledger.item_state("- ~~Q-1 | a | b~~ **Resolved 2026-12-03.**") == "resolved"
    assert ledger.item_state("- CV-1 | a | b\n  - rev: 2 actions=0a1b2c3d\n  - state: pending-rebuild\n"
                             "  - **2026-12-03 (VERIFY, person): held** tick r1.\n"
                             "  - **2026-12-04 (VERIFY, person):** approve, sweep r2.") == "pending-rebuild"
    assert not ledger.item_is_held("- CV-1 | a | b\n  - rev: 2\n  - state: open\n"
                                   "  - **2026-12-03 (VERIFY, person): held** tick r1.")
