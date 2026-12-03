"""The curated queue has one owner: verify_queue.py and observe.py, the gate that reads it, the generator that preserves it."""
import datetime
import importlib.util
import json
import re
import subprocess
import sys

from conftest import SCRIPTS, commit, git

TODAY = datetime.date.today()
YYMMDD = TODAY.strftime("%y%m%d")

HEADER = "# VERIFY / DREAM queue\n\nLast regenerated: 2026-12-01\n\n"
MARK = "## Queued for confirmation"


def run(script, *args, check=True):
    """Run a plugin script as a subprocess; the completed process."""
    r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True)
    if check:
        assert r.returncode == 0, r.stdout + r.stderr
    return r


def q(vault, *args, check=True):
    return run("verify_queue.py", vault, *args, check=check)


def write_queue(vault, tail, header=HEADER):
    (vault / "augment_wiki" / "verify-queue.md").write_text(header + tail, encoding="utf-8")


def read_queue(vault):
    return (vault / "augment_wiki" / "verify-queue.md").read_text(encoding="utf-8")


def read_archive(vault):
    return (vault / "augment_wiki" / "verify-queue.archive.md").read_text(encoding="utf-8")


def load(name):
    """A plugin script loaded by path (imported by path, as the generators do)."""
    spec = importlib.util.spec_from_file_location("t_" + name, SCRIPTS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LEGACY_TAIL = f"""{MARK}

- ~~Q-1027-1 | Invented question one | Confirm it.~~ **Resolved 2026-11-19 (VERIFY, person: act as proposed).** Done.
- Q-1027-3 | Invented open question | Re-read, or mark. **2026-11-19 (VERIFY, person):** hold; re-read first. **2026-12-03 (VERIFY, person):** held.
- ~~Q-1120-1 | Invented question two | Say process.~~ **Resolved 2026-11-27 (VERIFY, person).** Tagged.
- Q-1129-1 | Invented package rebuilt | Upload it. **2026-12-03 (VERIFY, person):** your action: upload.
- ~~Q-1130-1 | Invented question three | Say tag.~~ **Resolved 2026-12-03 (VERIFY, person).** Rejected.

Live judgement items only.

~~Critical (2026-09-25 DREAM): invented standing note.~~ **Resolved 2026-09-25.** Fixed.

## System observations

Self-improvement items.
- ~~**Invented script fails.**~~ **Resolved 2026-10-31.** Released.
  ```diff
  -old
  +new
  ```
- **Invented open observation.** Noticed 2026-12-01. Awaiting sign-off.

## Previous run (log)

**2026-11-27, VERIFY, `verify-run-2026-11-27`.** Older run.



**2026-12-03, DREAM, run `dream-run-2026-12-03`.** Newest run.

**2026-12-01, DREAM, run `dream-run-2026-12-01`.** Middle run.
"""


# ---- verify_queue.py ----

def test_add_assigns_new_form_id(tmp_vault):
    r1 = q(tmp_vault, "add", "--type", "Q", "--text", "Invented question", "--ask", "Say yes.")
    r2 = q(tmp_vault, "add", "--type", "Q", "--text", "Another", "--ask", "Say no.")
    assert r1.stdout.strip() == f"Q-{YYMMDD}-1"
    assert r2.stdout.strip() == f"Q-{YYMMDD}-2"
    text = read_queue(tmp_vault)
    assert f"- Q-{YYMMDD}-1 | Invented question | Say yes." in text
    assert text.index(f"Q-{YYMMDD}-1") < text.index(f"Q-{YYMMDD}-2")
    assert q(tmp_vault, "list").stdout.splitlines() == [
        f"- Q-{YYMMDD}-1 | Invented question | Say yes.", f"- Q-{YYMMDD}-2 | Another | Say no."]


def test_add_refuses_unknown_type_and_empty_text(tmp_vault):
    assert q(tmp_vault, "add", "--type", "ZZ", "--text", "x", "--ask", "y", check=False).returncode == 1
    assert q(tmp_vault, "add", "--type", "Q", "--text", " ", "--ask", "y", check=False).returncode == 1


def test_add_folds_separators_and_keeps_the_item_on_one_line(tmp_vault):
    q(tmp_vault, "add", "--type", "CV", "--text", "a | b\nsecond line", "--ask", "c")
    [line] = q(tmp_vault, "list").stdout.splitlines()
    assert line == f"- CV-{YYMMDD}-1 | a / b second line | c"


def test_add_after_legacy_ids_and_archive_never_reuses(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-{YYMMDD}-1 | one | ask\n")
    q(tmp_vault, "resolve", f"Q-{YYMMDD}-1", "--note", "done")
    assert q(tmp_vault, "add", "--type", "Q", "--text", "next", "--ask", "a").stdout.strip() == f"Q-{YYMMDD}-2"


def test_add_creates_queue_when_missing_and_drops_none_placeholder(tmp_vault):
    assert not (tmp_vault / "augment_wiki" / "verify-queue.md").exists()
    q(tmp_vault, "add", "--type", "Q", "--text", "first", "--ask", "a")
    assert MARK in read_queue(tmp_vault)
    write_queue(tmp_vault, f"{MARK}\n\n(none)\n")
    q(tmp_vault, "add", "--type", "Q", "--text", "second", "--ask", "a")
    assert "(none)" not in read_queue(tmp_vault)


def test_hold_keeps_item_live(tmp_vault):
    q(tmp_vault, "add", "--type", "CV", "--text", "pair", "--ask", "tag or not")
    cid = f"CV-{YYMMDD}-1"
    out = q(tmp_vault, "hold", cid, "--note", "wait for the next slice").stdout.strip()
    assert f"**{TODAY.isoformat()} (VERIFY, person): held** wait for the next slice" in out
    [line] = q(tmp_vault, "list").stdout.splitlines()
    assert line.startswith(f"- {cid} | pair | tag or not")
    assert not (tmp_vault / "augment_wiki" / "verify-queue.archive.md").exists()
    ledger = load("ledger")
    assert ledger.item_is_held(line)
    assert q(tmp_vault, "hold", "Q-999999-9", "--note", "x", check=False).returncode == 1


def test_resolve_moves_to_archive(tmp_vault):
    q(tmp_vault, "add", "--type", "Q", "--text", "keep me", "--ask", "a")
    q(tmp_vault, "add", "--type", "Q", "--text", "close me", "--ask", "b")
    q(tmp_vault, "resolve", f"Q-{YYMMDD}-2", "--note", "answered: leave it")
    assert q(tmp_vault, "list").stdout.splitlines() == [f"- Q-{YYMMDD}-1 | keep me | a"]
    assert f"Q-{YYMMDD}-2" not in read_queue(tmp_vault)
    last = read_archive(tmp_vault).rstrip("\n").splitlines()[-1]
    assert last == f"- Q-{YYMMDD}-2 | close me | b **Resolved {TODAY.isoformat()}:** answered: leave it"
    # a second resolve of the same id is refused and the archive is not touched twice
    assert q(tmp_vault, "resolve", f"Q-{YYMMDD}-2", "--note", "again", check=False).returncode == 1
    assert read_archive(tmp_vault).count(f"Q-{YYMMDD}-2") == 1


def test_resolve_appends_newest_last(tmp_vault):
    for n in range(3):
        q(tmp_vault, "add", "--type", "Q", "--text", f"item {n}", "--ask", "a")
    q(tmp_vault, "resolve", f"Q-{YYMMDD}-3", "--note", "n")
    q(tmp_vault, "resolve", f"Q-{YYMMDD}-1", "--note", "n")
    ids = re.findall(r"Q-\d{6}-\d", read_archive(tmp_vault))
    assert ids == [f"Q-{YYMMDD}-3", f"Q-{YYMMDD}-1"]


def test_archive_all_resolved_legacy(tmp_vault):
    write_queue(tmp_vault, LEGACY_TAIL)
    out = q(tmp_vault, "archive", "--all-resolved").stdout
    live = q(tmp_vault, "list").stdout.splitlines()
    assert [l.split(" | ")[0] for l in live] == ["- Q-1027-3", "- Q-1129-1"]          # both open ones stay
    arch = read_archive(tmp_vault)
    for rid in ("Q-1027-1", "Q-1120-1", "Q-1130-1"):
        assert f"- ~~{rid} |" in arch
        assert rid not in read_queue(tmp_vault)
    assert "Critical (2026-09-25 DREAM)" in arch                                     # a struck paragraph, no id
    assert "Invented script fails" in arch and "+new" in arch                         # struck observation, with its fence
    assert "Invented open observation" in read_queue(tmp_vault)                       # open observation stays
    assert "Invented open observation" not in arch
    assert "archived 4 item(s), 1 observation(s), 2 run log(s)" in out
    # every open item is still in the live tail, verbatim
    for line in LEGACY_TAIL.splitlines():
        if line.startswith("- Q-1027-3") or line.startswith("- Q-1129-1"):
            assert line in read_queue(tmp_vault)
    # a second run moves nothing more
    again = q(tmp_vault, "archive", "--all-resolved").stdout
    assert "archived 0 item(s), 0 observation(s), 0 run log(s)" in again


def test_archive_without_flag_keeps_non_id_struck_entries(tmp_vault):
    write_queue(tmp_vault, LEGACY_TAIL)
    q(tmp_vault, "archive")
    text = read_queue(tmp_vault)
    assert "Critical (2026-09-25 DREAM)" in text and "Invented script fails" in text
    assert "Q-1027-1 |" not in text and "Q-1130-1 |" not in text


def test_archive_keeps_only_the_latest_run_log(tmp_vault):
    write_queue(tmp_vault, LEGACY_TAIL)
    q(tmp_vault, "archive")
    text = read_queue(tmp_vault)
    log = text.split("## Previous run (log)", 1)[1]
    assert "Newest run" in log and "Older run" not in log and "Middle run" not in log
    arch = read_archive(tmp_vault)
    assert "Older run" in arch and "Middle run" in arch and "Newest run" not in arch


def test_item_state_helpers_on_legacy_and_new_forms():
    ledger = load("ledger")
    assert ledger.item_is_held("- Q-1 | a | b **2026-11-19 (VERIFY, person):** hold; read. **2026-11-27 (VERIFY, person):** held.")
    assert not ledger.item_is_held("- Q-1 | a | b **2026-11-19 (VERIFY, person):** hold. **2026-12-03 (VERIFY, person):** act as proposed.")
    assert not ledger.item_is_held("- Q-1 | a | b")
    assert not ledger.item_is_held("- ~~Q-1 | a | b~~ **Resolved 2026-11-19 (VERIFY, person):** held")
    assert ledger.item_is_held("- CV-261203-1 | a | b **2026-12-03 (VERIFY, person): held** later")
    assert ledger.item_is_struck("- ~~Q-1 | a~~ **Resolved") and not ledger.item_is_struck("- Q-1 | a ~~x~~")


# ---- observe.py and the generator ----

def gen(vault):
    return run("gen_verify_queue.py", vault)


def test_observation_merged_once(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n(none)\n")
    gen(tmp_vault)
    p = run("observe.py", tmp_vault, "add", "--where", "invented.py line 3", "--what", "Invented failure.",
            "--fix", "Guard the call.").stdout.strip()
    pending = tmp_vault / "augment_wiki" / "observations.pending"
    [f] = list(pending.glob("*.md"))
    assert re.fullmatch(r"\d{14}-[0-9a-f]{6}\.md", f.name) and str(f) == p
    gen(tmp_vault)
    text = read_queue(tmp_vault)
    assert text.count("Invented failure.") == 1
    obs = text.split("## System observations", 1)[1]
    assert "Invented failure." in obs and "invented.py line 3" in obs and "Guard the call." in obs
    assert not list(pending.glob("*.md"))
    gen(tmp_vault)
    assert read_queue(tmp_vault).count("Invented failure.") == 1


def test_observation_keeps_multiline_fix_inside_one_entry(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | open | ask\n\n## System observations\n\nIntro.\n- **Older.** Noticed.\n\n## Previous run (log)\n\n**2026-12-03, DREAM.** Run.\n")
    run("observe.py", tmp_vault, "add", "--where", "w", "--what", "x", "--fix", "```diff\n-a\n+b\n```")
    gen(tmp_vault)
    text = read_queue(tmp_vault)
    assert "  +b" in text and "Intro.\n- **Older.** Noticed." in text
    assert text.index("## System observations") < text.index("**x**") < text.index("## Previous run (log)")
    assert q(tmp_vault, "list").stdout.splitlines() == ["- Q-1203-1 | open | ask"]


def test_generator_preserves_live_tail_only(tmp_vault):
    q(tmp_vault, "add", "--type", "Q", "--text", "keep open", "--ask", "a")
    q(tmp_vault, "add", "--type", "CV", "--text", "keep held", "--ask", "b")
    q(tmp_vault, "hold", f"CV-{YYMMDD}-1", "--note", "later")
    q(tmp_vault, "add", "--type", "Q", "--text", "gone", "--ask", "c")
    stale = read_queue(tmp_vault)                                  # a copy that still has the item
    q(tmp_vault, "resolve", f"Q-{YYMMDD}-2", "--note", "done")
    write_queue(tmp_vault, stale[stale.index(MARK):] +
                "\n## Previous run (log)\n\n**2026-12-01, DREAM.** Older run.\n\n**2026-12-03, DREAM.** Newest run.\n", header="")
    before = read_queue(tmp_vault)
    gen(tmp_vault)
    text = read_queue(tmp_vault)
    tail = text[text.index(MARK):]
    assert f"- Q-{YYMMDD}-1 | keep open | a" in tail
    held = [l for l in tail.splitlines() if l.startswith(f"- CV-{YYMMDD}-1")]
    assert held and held[0] in before                              # verbatim, marker included
    assert f"Q-{YYMMDD}-2" not in tail                            # the archived item is not resurrected
    assert "Newest run" in tail and "Older run" not in tail
    assert "Older run" in read_archive(tmp_vault)
    assert text.startswith("# VERIFY / DREAM queue")             # header regenerated
    before_second = text
    gen(tmp_vault)
    assert read_queue(tmp_vault).split("Last regenerated")[0] == before_second.split("Last regenerated")[0]
    assert read_queue(tmp_vault)[read_queue(tmp_vault).index(MARK):] == tail


# ---- the gate ----

def gate(vault):
    r = run("gen_relations.py", vault, "--status")
    return r.stdout


def test_gate_ignores_q_and_held(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | a general question | Say.\n")
    assert "OUTSTANDING" not in gate(tmp_vault)                    # an open Q- item never gates
    write_queue(tmp_vault, f"{MARK}\n\n- CV-2026-12-03-1 | `a` with `b` | Tag or dismiss.\n")
    assert "batch OUTSTANDING" in gate(tmp_vault)                  # an open legacy CV- item gates
    write_queue(tmp_vault, f"{MARK}\n\n- CV-{YYMMDD}-1 | `a` with `b` | Tag or dismiss.\n")
    assert "batch OUTSTANDING" in gate(tmp_vault)                  # and so does the new form
    q(tmp_vault, "hold", f"CV-{YYMMDD}-1", "--note", "later")
    assert "OUTSTANDING" not in gate(tmp_vault)                    # held is an answer
    write_queue(tmp_vault, f"{MARK}\n\n- CV-2026-12-03-2 | x | y **2026-11-19 (VERIFY, person):** hold; wait. **2026-12-03 (VERIFY, person):** held.\n")
    assert "OUTSTANDING" not in gate(tmp_vault)                    # legacy held
    write_queue(tmp_vault, f"{MARK}\n\n- ~~MB-2026-12-03-3 | x | y~~ **Resolved 2026-12-03 (VERIFY, person).** Done.\n")
    assert "OUTSTANDING" not in gate(tmp_vault)                    # struck is resolved
    write_queue(tmp_vault, f"{MARK}\n\n- RM-{YYMMDD}-1 | x | y\n")
    assert "batch OUTSTANDING" in gate(tmp_vault)                  # RM gates too


# ---- the other readers and writers ----

def test_bug_signal_points_to_observe():
    bug = load("bug_signal")
    text = ('Traceback (most recent call last):\n  File "%s/gen_hubs.py", line 12, in main\n'
            "    x()\nValueError: invented\n" % SCRIPTS)
    msg = bug.message(text)
    assert "observe.py" in msg and "add --where" in msg and "--what" in msg and "--fix" in msg
    assert "verify-queue.md" not in msg
    assert "subagent" in msg and "result" in msg


def test_briefing_reads_every_queue_id_form(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | legacy | ask\n- Q-{YYMMDD}-2 | new | ask\n"
                           f"- CV-{YYMMDD}-1 | pair | ask\n- ~~Q-1027-1 | struck | ask~~ **Resolved.**\n")
    items = load("gen_briefing").queue_items(str(tmp_vault))
    assert [i["id"] for i in items] == ["Q-1203-1", f"Q-{YYMMDD}-2", f"CV-{YYMMDD}-1"]


def test_exceptional_deletion_is_queued(tmp_repo_vault):
    v = tmp_repo_vault
    src = v / "notes" / "10-19 Practice" / "sample-source.md"
    src.unlink()
    commit(v, "delete the only source")
    r = run("record_rename.py", v, "--from-detect", "--auto", "--run", "dream-run-invented", "--no-post", check=False)
    assert "EXCEPTIONAL DELETION" in r.stdout and "git restore --source=" in r.stdout          # the printed lines stay
    [item] = q(v, "list").stdout.splitlines()
    assert item.startswith(f"- Q-{YYMMDD}-1 | Exceptional deletion recorded by dream-run-invented")
    assert "git restore --source=" in item and "--worktree" in item and "--restore" in item
    assert f"queued as Q-{YYMMDD}-1" in r.stdout


# ---- blank-line separation survives a removal ----

def no_paragraph_under_item(text):
    """Lines where a col-0 prose line sits directly under a list item (a lazy continuation)."""
    lines = text.split("\n")
    return [lines[i + 1] for i in range(len(lines) - 1)
            if re.match(r"(?:[-*+]|\d+\.)\s", lines[i]) and lines[i + 1].strip()
            and not re.match(r"(?:[-*+]|\d+\.)\s|\s", lines[i + 1])]


def test_resolve_keeps_blank_line_before_following_paragraph(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | a | b\n\nSome intro paragraph.\n\n- Q-1203-2 | c | d\n\n## System observations\n\nIntro.\n")
    q(tmp_vault, "resolve", "Q-1203-1", "--note", "done")
    text = read_queue(tmp_vault)
    assert f"{MARK}\n\nSome intro paragraph.\n\n- Q-1203-2 | c | d\n\n## System observations" in text
    q(tmp_vault, "resolve", "Q-1203-2", "--note", "done")
    text = read_queue(tmp_vault)
    assert f"{MARK}\n\nSome intro paragraph.\n\n## System observations" in text
    assert no_paragraph_under_item(text) == []


def test_archive_keeps_blank_line_before_following_paragraph(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- ~~Q-1203-1 | a | b~~ **Resolved 2026-11-01.** Done.\n\nSome intro paragraph.\n\n"
                           "- Q-1203-2 | open | ask\n- ~~Q-1203-3 | c | d~~ **Resolved 2026-11-01.** Done.\n\nMore prose.\n")
    q(tmp_vault, "archive")
    text = read_queue(tmp_vault)
    assert f"{MARK}\n\nSome intro paragraph.\n\n- Q-1203-2 | open | ask\n\nMore prose.\n" in text
    assert no_paragraph_under_item(text) == []


def test_archive_all_resolved_keeps_paragraph_and_list_separation(tmp_vault):
    write_queue(tmp_vault, LEGACY_TAIL)
    assert no_paragraph_under_item(LEGACY_TAIL) == []
    q(tmp_vault, "archive", "--all-resolved")
    text = read_queue(tmp_vault)
    assert no_paragraph_under_item(text) == []
    assert "- Q-1129-1 | Invented package rebuilt | Upload it. **2026-12-03 (VERIFY, person):** your action: upload.\n\nLive judgement items only.\n" in text
    assert "\n\n\n" not in text.split("## Previous run (log)")[0]


def test_generator_drop_of_archived_item_keeps_separation(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | a | b\n\nProse.\n")
    q(tmp_vault, "resolve", "Q-1203-1", "--note", "done")
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | a | b\n\nProse.\n")       # a stale copy brings it back
    gen(tmp_vault)
    text = read_queue(tmp_vault)
    assert "Q-1203-1 |" not in text and f"{MARK}\n\nProse.\n" in text


def test_resolve_last_item_keeps_blank_line_under_previous_item(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | a | b\n- Q-1203-2 | c | d\n\nSome intro paragraph.\n")
    q(tmp_vault, "resolve", "Q-1203-2", "--note", "done")
    assert f"- Q-1203-1 | a | b\n\nSome intro paragraph.\n" in read_queue(tmp_vault)


# ---- task 11 fix round: the run log and observations have commands ----

def test_log_writes_the_run_log_entry_keeping_only_the_latest(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | open | ask\n\n## System observations\n\nIntro.\n\n"
                "## Previous run (log)\n\n**2026-12-01, DREAM, run `dream-run-2026-12-01`.** Older run.\n")
    q(tmp_vault, "log", "--text", "DREAM, run `dream-run-x`. Newest run.", "--date", TODAY.isoformat())
    log = read_queue(tmp_vault).split("## Previous run (log)", 1)[1]
    assert f"**{TODAY.isoformat()}.** DREAM, run `dream-run-x`. Newest run." in log
    assert "Older run" not in log and "Older run" in read_archive(tmp_vault)
    assert "- Q-1203-1 | open | ask" in read_queue(tmp_vault)


def test_log_creates_the_section_and_keeps_a_dated_text_as_given(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | open | ask\n")
    q(tmp_vault, "log", "--text", "**2026-12-03, DREAM.** Ran.")
    text = read_queue(tmp_vault)
    assert text.rstrip().endswith("## Previous run (log)\n\n**2026-12-03, DREAM.** Ran.")


def test_resolve_observation_moves_one_match_to_the_archive(tmp_vault):
    write_queue(tmp_vault, f"{MARK}\n\n- Q-1203-1 | open | ask\n\n## System observations\n\nIntro.\n"
                "- **Invented script fails.** Noticed 2026-12-01 (x.py:3). Proposed fix: y.\n"
                "- **Invented friction.** Noticed 2026-12-02 (z). Proposed fix: w.\n")
    q(tmp_vault, "resolve", "--observation", "script fails", "--note", "fixed in 1.2")
    text = read_queue(tmp_vault)
    assert "script fails" not in text and "Invented friction" in text
    assert f"- **Invented script fails.** Noticed 2026-12-01 (x.py:3). Proposed fix: y. **Resolved {TODAY.isoformat()}:** fixed in 1.2" \
        in read_archive(tmp_vault)
    before = read_queue(tmp_vault)
    assert q(tmp_vault, "resolve", "--observation", "nothing like this", "--note", "n", check=False).returncode == 1
    assert read_queue(tmp_vault) == before
    assert q(tmp_vault, "resolve", "--observation", "Invented", "--note", "n", check=False).returncode == 0
    write_queue(tmp_vault, f"{MARK}\n\n## System observations\n\n- **Twin a.** x\n- **Twin b.** x\n")
    r = q(tmp_vault, "resolve", "--observation", "Twin", "--note", "n", check=False)
    assert r.returncode == 1 and "2" in r.stderr
    assert "Twin a" in read_queue(tmp_vault) and "Twin b" in read_queue(tmp_vault)
    assert q(tmp_vault, "resolve", "--note", "n", check=False).returncode == 2
