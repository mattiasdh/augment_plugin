"""Prepared decisions on the vault queue: revisions, states and the one answer path ticks and sweeps share."""
import datetime
import importlib.util
import json
import subprocess
import sys

from conftest import SCRIPTS

TODAY = datetime.date.today()
YYMMDD = TODAY.strftime("%y%m%d")
MARK = "## Queued for confirmation"
HEADER = "# VERIFY / DREAM queue\n\nLast regenerated: 2026-12-01\n\n"


def q(vault, *args, check=True):
    r = subprocess.run([sys.executable, str(SCRIPTS / "sweep_queue.py"), str(vault), *map(str, args)],
                       capture_output=True, text=True)
    if check:
        assert r.returncode == 0, r.stdout + r.stderr
    return r


def read_queue(vault):
    return (vault / "augment_wiki" / "verify-queue.md").read_text(encoding="utf-8")


def read_archive(vault):
    p = vault / "augment_wiki" / "verify-queue.archive.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def load(name):
    spec = importlib.util.spec_from_file_location("td_" + name, SCRIPTS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def add(vault, type_="CV", on_approve=("echo approved >> approved.txt",), on_reject=None, signals="age=2 blocks=yes settles=1",
        recommendation="approve", reason="both rest on the same mechanism"):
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


# ---- the item as written ----

def test_add_writes_the_prepared_lines(tmp_vault):
    cid = add(tmp_vault, on_reject="none")
    assert cid == f"CV-{YYMMDD}-1"
    text = read_queue(tmp_vault)
    block = text[text.index(f"- {cid} |"):].split("\n\n")[0].splitlines()
    assert block == [
        f"- {cid} | `a-note` with `b-note` | Tag or dismiss.",
        "  - rev: 1",
        "  - state: open",
        "  - recommendation: approve: both rest on the same mechanism",
        "  - on-approve: `echo approved >> approved.txt`",
        "  - on-reject: none",
        "  - signals: age=2 blocks=yes settles=1",
    ]
    [r] = ranked(tmp_vault)
    assert r["id"] == cid and r["rev"] == 1 and r["recommendation"] == "approve" and r["tickable"] is True
    assert r["signals"] == {"age": 2, "blocks": "yes", "settles": 1} and r["approve"] == "commands"


def test_add_refuses_malformed_prepared_fields(tmp_vault):
    base = ["add", "--type", "CV", "--text", "t", "--ask", "a"]
    assert q(tmp_vault, *base, "--recommendation", "maybe", "--reason", "r", check=False).returncode == 1
    assert q(tmp_vault, *base, "--recommendation", "approve", check=False).returncode == 1           # no reason
    assert q(tmp_vault, *base, "--signals", "age=two", check=False).returncode == 1
    assert q(tmp_vault, *base, "--on-approve", "echo a", "--on-approve",
             "queue for rebuild: augment_wiki/concept/x.md -- split", check=False).returncode == 1  # mixed
    assert q(tmp_vault, *base, "--on-approve", "queue for rebuild: augment_wiki/concept/x.md", check=False).returncode == 1
    assert q(tmp_vault, *base, "--on-approve", "echo a\necho b", check=False).returncode == 1
    assert not (tmp_vault / "augment_wiki" / "verify-queue.md").exists()


def test_add_without_prepared_fields_keeps_the_plain_shape(tmp_vault):
    q(tmp_vault, "add", "--type", "Q", "--text", "plain", "--ask", "Say.")
    assert f"- Q-{YYMMDD}-1 | plain | Say.\n" in read_queue(tmp_vault)
    assert "rev:" not in read_queue(tmp_vault)


def test_command_with_pipe_and_backtick_round_trips(tmp_vault):
    cmd = "echo 'a|b' | tr '|' '-' > out.txt && echo `echo x` >> out.txt"
    cid = add(tmp_vault, on_approve=(cmd,))
    assert "| tr" in read_queue(tmp_vault)
    q(tmp_vault, "answer", cid, "approve", "--channel", "sweep")
    assert (tmp_vault / "out.txt").read_text().split() == ["a-b", "x"]


# ---- update and revisions ----

def test_update_bumps_rev_and_refuses_after_answer(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "update", cid, "--reason", "a sharper reason")
    assert ranked(tmp_vault)[0]["rev"] == 2 and ranked(tmp_vault)[0]["reason"] == "a sharper reason"
    q(tmp_vault, "update", cid, "--on-approve", "echo one > one.txt", "--on-approve", "echo two > two.txt")
    assert ranked(tmp_vault)[0]["rev"] == 3
    assert "on-approve: `echo approved" not in read_queue(tmp_vault)
    q(tmp_vault, "update", cid, "--signals", "age=5 blocks=no settles=2")      # signals are not the decision
    assert ranked(tmp_vault)[0]["rev"] == 3 and ranked(tmp_vault)[0]["signals"]["age"] == 5
    assert q(tmp_vault, "update", cid, check=False).returncode == 2              # nothing to change
    q(tmp_vault, "answer", cid, "hold", "--channel", "tick", "--rev", "3")
    before = read_queue(tmp_vault)
    r = q(tmp_vault, "update", cid, "--reason", "too late", check=False)
    assert r.returncode == 3 and "already answered" in r.stderr
    assert read_queue(tmp_vault) == before
    q(tmp_vault, "update", cid, "--signals", "age=6 blocks=no settles=2")      # a held item's signals still move
    assert "signals: age=6" in read_queue(tmp_vault) and "rev: 3" in read_queue(tmp_vault)
    assert q(tmp_vault, "update", "CV-999999-9", "--reason", "x", check=False).returncode == 1


def test_update_prepares_a_legacy_item(tmp_vault):
    (tmp_vault / "augment_wiki" / "verify-queue.md").write_text(
        HEADER + f"{MARK}\n\n- Q-1027-3 | Invented open question | Re-read, or mark.\n", encoding="utf-8")
    q(tmp_vault, "update", "Q-1027-3", "--recommendation", "reject", "--reason", "already covered",
      "--on-reject", "none")
    text = read_queue(tmp_vault)
    assert "- Q-1027-3 | Invented open question | Re-read, or mark.\n  - rev: 2\n  - state: open\n" in text
    q(tmp_vault, "answer", "Q-1027-3", "reject", "--channel", "sweep", "--rev", "2")
    assert "Q-1027-3" not in read_queue(tmp_vault) and "Q-1027-3" in read_archive(tmp_vault)


# ---- answer ----

def test_answer_approve_runs_commands_and_resolves(tmp_vault):
    cid = add(tmp_vault, on_approve=("echo one > one.txt", "cat one.txt > two.txt"))
    r = q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "1", "--date", "2026-12-04",
          "--note", "from the briefing")
    assert (tmp_vault / "one.txt").read_text().strip() == "one"                 # run from the vault root, in order
    assert (tmp_vault / "two.txt").read_text().strip() == "one"
    assert "resolved" in r.stdout
    assert cid not in read_queue(tmp_vault) and ids(tmp_vault) == []
    arch = read_archive(tmp_vault)
    assert f"- {cid} |" in arch and "  - state: resolved" in arch
    assert "  - **2026-12-04 (VERIFY, person):** approve, tick r1. from the briefing" in arch


def test_answer_failed_command_keeps_item_open(tmp_vault):
    cid = add(tmp_vault, on_approve=("echo ok > first.txt", "echo boom-line && exit 4", "echo never > third.txt"))
    r = q(tmp_vault, "answer", cid, "approve", "--channel", "sweep", "--date", "2026-12-04", check=False)
    assert r.returncode == 1
    assert "echo boom-line && exit 4" in r.stderr and "exited 4" in r.stderr and "boom-line" in r.stderr
    assert not (tmp_vault / "third.txt").exists()                               # stops at the first failure
    assert ids(tmp_vault, "--open") == [cid] and read_archive(tmp_vault) == ""
    text = read_queue(tmp_vault)
    assert "  - state: open" in text
    assert "**2026-12-04 (sweep_queue): approve failed** sweep r1. `echo boom-line && exit 4` exited 4: boom-line" in text
    assert "(VERIFY, person)" not in text                                        # a failure is not an answer
    q(tmp_vault, "update", cid, "--on-approve", "echo fixed > fixed.txt")       # still unanswered, so preparable
    q(tmp_vault, "answer", cid, "approve", "--channel", "sweep")
    assert (tmp_vault / "fixed.txt").exists() and ids(tmp_vault) == []


def test_answer_command_timeout_is_a_failure(tmp_vault):
    sq = load("sweep_queue")
    failure = sq.run_commands(str(tmp_vault), ["echo before", "sleep 5"], timeout=1)
    assert failure[0] == "sleep 5" and "timed out after 1 s" in failure[1]


def test_answer_reject_runs_on_reject(tmp_vault):
    cid = add(tmp_vault, on_reject="echo dismissed > dismissed.txt")
    q(tmp_vault, "answer", cid, "reject", "--channel", "sweep", "--date", "2026-12-04", "--note", "vocabulary only")
    assert (tmp_vault / "dismissed.txt").exists() and not (tmp_vault / "approved.txt").exists()
    assert "**2026-12-04 (VERIFY, person):** reject, sweep r1. vocabulary only" in read_archive(tmp_vault)
    nid = add(tmp_vault, on_reject="none")
    q(tmp_vault, "answer", nid, "reject", "--channel", "tick")                  # none: resolves, runs nothing
    assert ids(tmp_vault) == [] and nid in read_archive(tmp_vault)
    fid = add(tmp_vault, on_reject="exit 2")
    assert q(tmp_vault, "answer", fid, "reject", "--channel", "tick", check=False).returncode == 1
    assert ids(tmp_vault, "--open") == [fid]


def test_hold_is_an_answer_but_item_stays(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "answer", cid, "hold", "--channel", "tick", "--rev", "1", "--date", "2026-12-04", "--note", "after the meeting")
    assert not (tmp_vault / "approved.txt").exists()
    assert ids(tmp_vault, "--held") == [cid] and ids(tmp_vault, "--open") == [] and ids(tmp_vault) == [cid]
    text = read_queue(tmp_vault)
    assert "  - state: held" in text
    assert "  - **2026-12-04 (VERIFY, person): held** tick r1. after the meeting" in text
    assert ranked(tmp_vault) == []                                               # leaves the ranking pool
    ledger = load("ledger")
    block = text[text.index(f"- {cid} |"):].split("\n\n")[0]
    assert ledger.item_is_held(block) and ledger.item_state(block) == "held"
    gate = subprocess.run([sys.executable, str(SCRIPTS / "gen_relations.py"), str(tmp_vault), "--status"],
                          capture_output=True, text=True).stdout
    assert "OUTSTANDING" not in gate                                             # held gates nothing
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


def test_second_answer_reports_already_settled(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "answer", cid, "approve", "--channel", "sweep", "--date", "2026-12-04")
    for verdict, channel in (("approve", "tick"), ("reject", "sweep"), ("hold", "tick")):
        r = q(tmp_vault, "answer", cid, verdict, "--channel", channel, "--rev", "1", check=False)
        assert r.returncode == 3 and "already settled: approve, sweep r1 on 2026-12-04" in r.stderr
    assert (tmp_vault / "approved.txt").read_text().count("approved") == 1      # never applied twice
    assert read_archive(tmp_vault).count(f"- {cid} |") == 1


def test_stale_rev_reports_changed(tmp_vault):
    cid = add(tmp_vault)
    q(tmp_vault, "update", cid, "--recommendation", "reject", "--reason", "on second thought")
    before = read_queue(tmp_vault)
    r = q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "1", check=False)
    assert r.returncode == 3 and "changed since you ticked: now r2" in r.stderr
    assert not (tmp_vault / "approved.txt").exists() and read_queue(tmp_vault) == before
    q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "2")
    assert (tmp_vault / "approved.txt").exists()


def test_rebuild_action_goes_pending_then_resolves(tmp_vault):
    cid = add(tmp_vault, type_="SL", on_approve=("queue for rebuild: augment_wiki/concept/sample-concept.md -- split into two notes",))
    assert ranked(tmp_vault)[0]["approve"] == "rebuild"
    q(tmp_vault, "answer", cid, "approve", "--channel", "tick", "--rev", "1", "--date", "2026-12-04")
    assert ids(tmp_vault, "--pending") == [cid] and ids(tmp_vault, "--open") == [] and ranked(tmp_vault) == []
    text = read_queue(tmp_vault)
    assert "  - state: pending-rebuild" in text and "approve, tick r1." in text
    gate = subprocess.run([sys.executable, str(SCRIPTS / "gen_relations.py"), str(tmp_vault), "--status"],
                          capture_output=True, text=True).stdout
    assert "OUTSTANDING" not in gate                                             # answered: not awaiting the person
    r = q(tmp_vault, "answer", cid, "reject", "--channel", "sweep", check=False)
    assert r.returncode == 3 and "already settled: approve, tick r1 on 2026-12-04 (pending rebuild)" in r.stderr
    assert q(tmp_vault, "update", cid, "--reason", "x", check=False).returncode == 3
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


def test_legacy_items_without_fields_still_list_and_resolve(tmp_vault):
    (tmp_vault / "augment_wiki" / "verify-queue.md").write_text(HEADER + LEGACY, encoding="utf-8")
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
    assert not (tmp_vault / "approved.txt").exists()
    r = q(tmp_vault, "answer", cid, "approve", "--channel", "tick", check=False)
    assert r.returncode == 3 and "already settled: resolved 2026-12-04" in r.stderr


def test_state_helper_reads_both_forms():
    ledger = load("ledger")
    assert ledger.item_state("- Q-1 | a | b") == "open"
    assert ledger.item_state("- Q-1 | a | b **2026-12-03 (VERIFY, person): held** x") == "held"
    assert ledger.item_state("- ~~Q-1 | a | b~~ **Resolved 2026-12-03.**") == "resolved"
    assert ledger.item_state("- CV-1 | a | b\n  - rev: 2\n  - state: pending-rebuild\n"
                             "  - **2026-12-03 (VERIFY, person): held** tick r1.\n"
                             "  - **2026-12-04 (VERIFY, person):** approve, sweep r2.") == "pending-rebuild"
    assert not ledger.item_is_held("- CV-1 | a | b\n  - rev: 2\n  - state: open\n"
                                   "  - **2026-12-03 (VERIFY, person): held** tick r1.")
