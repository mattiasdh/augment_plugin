"""run_marker.py, note_record.py, sweep_close.py, the runner's validated append, and restyle's ledger writes."""
import json
import os
import subprocess
import sys

import pytest

import ledger
import runner_mcp
from conftest import NOTE_ID, SCRIPTS, SOURCE_ID, commit, git

NOTE_LINKS = """
## Links
- related [[another-concept]]
  Why: the fixture needs one link.
  Source: [[sample-source]]
"""


def run(script, *args, check=False, env=None, cwd=None):
    r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True,
                       text=True, env=env, cwd=cwd)
    if check:
        assert r.returncode == 0, r.stdout + r.stderr
    return r


def ledger_lines(v):
    p = v / "augment_wiki" / "history.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def markers(v, kind="sweep_run"):
    return [e for e in ledger_lines(v) if e.get("kind") == kind]


# ---- the runner ----

@pytest.fixture
def runner_vault(tmp_vault, monkeypatch):
    monkeypatch.setenv("AUGMENT_VAULT", str(tmp_vault))
    return tmp_vault


def test_runner_refuses_invalid_entry(runner_vault):
    before = (runner_vault / "augment_wiki" / "history.jsonl").read_bytes()
    text, is_error = runner_mcp.tool_append_history({"entries": [{"id": "x"}]})
    assert is_error and text.startswith("REFUSED")
    assert "nothing written" in text
    assert (runner_vault / "augment_wiki" / "history.jsonl").read_bytes() == before


def test_runner_refuses_whole_call_naming_each_problem(runner_vault):
    before = (runner_vault / "augment_wiki" / "history.jsonl").read_bytes()
    good = {"id": "verify-run-2026-12-03", "kind": "verify_run", "ran": "2026-12-03"}
    bad = {"id": "verify-run-2026-12-04", "kind": "verify_run", "ran": "2026-12-04", "date": "2026-12-04"}
    text, is_error = runner_mcp.tool_append_history({"entries": [good, bad, "text"]})
    assert is_error
    assert "entry 2" in text and "'date' is not written" in text
    assert "entry 3" in text and "not a JSON object" in text
    assert (runner_vault / "augment_wiki" / "history.jsonl").read_bytes() == before


def test_runner_appends_valid_entries(runner_vault):
    good = {"id": "verify-run-2026-12-03", "kind": "verify_run", "ran": "2026-12-03 10:00"}
    text, is_error = runner_mcp.tool_append_history({"entries": [good]})
    assert not is_error, text
    assert ledger_lines(runner_vault)[-1] == good
    assert not (runner_vault / ledger.LOCK).exists()


def _imports(path):
    import ast
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_runner_and_ledger_stay_stdlib_only():
    stdlib = {"json", "os", "re", "time", "subprocess", "sys", "tempfile"}
    assert _imports(SCRIPTS / "ledger.py") <= stdlib
    # the runner reaches the writer and, for the status probe and the bug signal, optional siblings
    assert _imports(SCRIPTS / "runner_mcp.py") <= stdlib | {"ledger", "yaml", "bug_signal"}


# ---- run_marker.py ----

def test_run_marker_cli_one_shape(tmp_vault):
    r = run("run_marker.py", tmp_vault, "verify", "--ran", "2026-12-03 10:30", "--field", "summary=weekly",
            "--field", "items=3", "--phases", '{"queue": "done"}')
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip() == "verify-run-2026-12-03"
    e = markers(tmp_vault, "verify_run")[-1]
    assert e["kind"] == "verify_run" and e["ran"] == "2026-12-03 10:30" and "date" not in e
    assert e["summary"] == "weekly" and e["items"] == 3 and e["phases"] == {"queue": "done"}
    assert ledger.validate(e) == []


def test_run_marker_cli_letters_a_second_marker_and_defaults_ran(tmp_vault):
    run("run_marker.py", tmp_vault, "dream", "--ran", "2026-12-03", check=True)
    r = run("run_marker.py", tmp_vault, "dream", "--ran", "2026-12-03", check=True)
    assert r.stdout.strip() == "dream-run-2026-12-03b"
    r = run("run_marker.py", tmp_vault, "process", check=True)
    e = markers(tmp_vault, "process_run")[-1]
    assert e["ran"][:10] == r.stdout.strip()[len("process-run-"):][:10]
    assert "date" not in e


def test_run_marker_cli_refuses_bad_ran_and_field_that_sets_a_core_key(tmp_vault):
    before = (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes()
    r = run("run_marker.py", tmp_vault, "verify", "--ran", "yesterday")
    assert r.returncode == 1 and "ran" in r.stderr
    r = run("run_marker.py", tmp_vault, "verify", "--ran", "2026-12-03", "--field", "date=2026-12-03")
    assert r.returncode == 1 and "'date' is not written" in r.stderr
    r = run("run_marker.py", tmp_vault, "verify", "--ran", "2026-12-03", "--field", "id=x")
    assert r.returncode != 0
    assert (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes() == before


# ---- note_record.py ----

def test_note_record_source(tmp_vault):
    r = run("note_record.py", tmp_vault, "source", "--id", "notes/10-19 Practice/new-source.md", "--kind", "note",
            "--hash", "deadbeef", "--status", "processed", "--processed", "2026-12-03",
            "--produced", NOTE_ID, "--note", "first pass", "--run", "process-run-2026-12-03")
    assert r.returncode == 0, r.stdout + r.stderr
    e = ledger_lines(tmp_vault)[-1]
    assert e == {"id": "notes/10-19 Practice/new-source.md", "kind": "note", "hash": "deadbeef",
                 "status": "processed", "processed": "2026-12-03", "produced": [NOTE_ID],
                 "note": "first pass", "run": "process-run-2026-12-03"}


def test_note_record_source_excluded_with_set(tmp_vault):
    r = run("note_record.py", tmp_vault, "source", "--id", "notes/10-19 Practice/skip.md", "--kind", "note",
            "--hash", "deadbeef", "--status", "excluded", "--set", "declared=2026-12-03")
    assert r.returncode == 0, r.stdout + r.stderr
    e = ledger_lines(tmp_vault)[-1]
    assert e["status"] == "excluded" and e["declared"] == "2026-12-03"
    assert "processed" not in e and "produced" not in e


def test_note_record_wiki_carries_state_and_stamps_the_write(tmp_vault):
    r = run("note_record.py", tmp_vault, "wiki", "--rel", NOTE_ID, "--note", "rebuilt", "--auto",
            "--run", "dream-run-2026-12-03", "--set", "flags=2")
    assert r.returncode == 0, r.stdout + r.stderr
    e = ledger_lines(tmp_vault)[-1]
    assert e["id"] == NOTE_ID and e["note"] == "rebuilt" and e["auto"] is True
    assert e["run"] == "dream-run-2026-12-03" and e["flags"] == 2
    assert e["compiled_from"][0]["source"] == SOURCE_ID and e["title"].startswith("Sample concept")


def test_note_record_refuses_an_invalid_entry_and_writes_nothing(tmp_vault):
    before = (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes()
    r = run("note_record.py", tmp_vault, "source", "--id", "notes/x.md", "--kind", "bogus", "--hash", "nothex",
            "--status", "processed", "--processed", "2026-12-03")
    assert r.returncode == 1
    assert "kind" in r.stderr and "hash" in r.stderr
    assert (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes() == before


def test_note_record_dry_run_prints_and_writes_nothing(tmp_vault):
    before = (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes()
    r = run("note_record.py", tmp_vault, "wiki", "--rel", NOTE_ID, "--note", "x", "--dry-run")
    assert r.returncode == 0
    assert json.loads(r.stdout)["id"] == NOTE_ID
    assert (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes() == before


# ---- restyle_queue.py ----

def test_restyle_writes_valid_lines(tmp_vault):
    before = len(ledger_lines(tmp_vault))
    run("restyle_queue.py", tmp_vault, "init", "--batch", "5", check=True)
    run("restyle_queue.py", tmp_vault, "batch", "7", check=True)
    run("restyle_queue.py", tmp_vault, "done", NOTE_ID, check=True)
    run("restyle_queue.py", tmp_vault, "close", check=True)
    new = ledger_lines(tmp_vault)[before:]
    assert [e["id"] for e in new] == ["restyle"] * 4
    for e in new:
        assert ledger.validate(e) == [], e
    assert new[-1]["retired"] is True
    assert not (tmp_vault / ledger.LOCK).exists()


def test_restyle_refuses_a_queue_the_profile_would_refuse(tmp_vault):
    hist = tmp_vault / "augment_wiki" / "history.jsonl"
    with open(hist, "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": "restyle", "kind": "restyle", "declared": "2026-12-01", "batch": 5,
                            "pending": [NOTE_ID], "done": [], "stray": 1}) + "\n")
    before = hist.read_bytes()
    r = run("restyle_queue.py", tmp_vault, "batch", "9")
    assert r.returncode != 0 and "stray" in (r.stdout + r.stderr)
    assert hist.read_bytes() == before


# ---- sweep_close.py ----

def setup_remote(v, tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    git(v, "remote", "add", "origin", str(remote))
    git(v, "push", "-q", "origin", "HEAD:main")
    return remote


def clone(remote, dest):
    subprocess.run(["git", "clone", "-q", "-b", "main", str(remote), str(dest)], check=True)
    git(dest, "config", "user.email", "o@example.com")
    git(dest, "config", "user.name", "o")
    git(dest, "config", "commit.gpgsign", "false")
    return dest


@pytest.fixture
def closable(tmp_repo_vault, tmp_path):
    """A clean vault: conformance passes, a bare remote holds `main`, nothing to commit but regeneration."""
    v = tmp_repo_vault
    note = v / NOTE_ID
    text = note.read_text(encoding="utf-8")
    assert NOTE_LINKS.strip() in text
    note.write_text(text.replace(NOTE_LINKS, ""), encoding="utf-8")
    commit(v, "drop the dangling link")
    setup_remote(v, tmp_path)
    return v


def remote_of(v):
    return v.parent / "remote.git"


def seed_defect(v):
    """A dangling relationship link: conformance reports it as a defect."""
    note = v / NOTE_ID
    note.write_text(note.read_text(encoding="utf-8") + NOTE_LINKS, encoding="utf-8")
    commit(v, "seed a defect")
    git(v, "push", "-q", "origin", "HEAD:main")


def close(v, *args, **kw):
    return run("sweep_close.py", v, "--summary", "weekly sweep", *args, **kw)


def head_message(v):
    return git(v, "log", "-1", "--format=%B").strip()


def remote_head(remote, branch="main"):
    return subprocess.run(["git", "--git-dir", str(remote), "rev-parse", branch], capture_output=True,
                          text=True, check=True).stdout.strip()


def test_close_pushes_branch(closable):
    before = remote_head(remote_of(closable))
    r = close(closable, "--trailer", "Claude-Session: https://example.com/s/1")
    assert r.returncode == 0, r.stdout + r.stderr
    after = remote_head(remote_of(closable))
    assert after != before and after == git(closable, "rev-parse", "HEAD").strip()
    msg = head_message(closable)
    assert msg.startswith("SWEEP ") and ": weekly sweep" in msg.splitlines()[0]
    assert msg.splitlines()[1] == "" and msg.splitlines()[2] == "Claude-Session: https://example.com/s/1"
    (m,) = markers(closable)
    assert m["id"].startswith("sweep-run-") and m["summary"] == "weekly sweep" and "date" not in m
    assert "accepted_defects" not in m
    assert git(closable, "status", "--porcelain").strip() == ""
    assert not (closable / ledger.LOCK).exists()


def test_close_trailer_repeatable_and_newline_escape(closable):
    r = close(closable, "--trailer", "Co-Authored-By: A <a@example.com>", "--trailer",
              "Claude-Session: s\\nExtra: line")
    assert r.returncode == 0, r.stdout + r.stderr
    body = head_message(closable).splitlines()[2:]
    assert body == ["Co-Authored-By: A <a@example.com>", "Claude-Session: s", "Extra: line"]


def test_close_stops_on_defect_before_marker(closable):
    seed_defect(closable)
    head = git(closable, "rev-parse", "HEAD").strip()
    r = close(closable)
    assert r.returncode == 1
    assert "dangling relationship link" in r.stdout
    assert markers(closable) == []
    assert git(closable, "rev-parse", "HEAD").strip() == head
    assert remote_head(remote_of(closable)) == head


def test_close_accept_defect_recorded(closable):
    seed_defect(closable)
    r = close(closable, "--accept-defect", "dangling relationship link [[another-concept]] -- the target is minted next week")
    assert r.returncode == 0, r.stdout + r.stderr
    (m,) = markers(closable)
    (acc,) = m["accepted_defects"]
    assert acc["defect"].startswith("dangling relationship link [[another-concept]]")
    assert acc["reason"] == "the target is minted next week"
    assert head_message(closable).startswith("SWEEP ")
    assert remote_head(remote_of(closable)) == git(closable, "rev-parse", "HEAD").strip()


def test_close_unmatched_accept_is_not_recorded_and_does_not_excuse(closable):
    seed_defect(closable)
    r = close(closable, "--accept-defect", "some other defect -- reason")
    assert r.returncode == 1
    assert markers(closable) == []
    assert "matched no defect" in r.stdout + r.stderr


def test_close_retries_after_reject(closable, tmp_path):
    other = clone(remote_of(closable), tmp_path / "other")
    (other / "notes").mkdir(exist_ok=True)
    (other / "notes" / "elsewhere.md").write_text("# Elsewhere\n\nInvented.\n", encoding="utf-8")
    commit(other, "a note from another side")
    hook = closable / ".git" / "hooks" / "pre-push"
    flag = tmp_path / "pushed-once"
    hook.write_text(f"#!/bin/sh\nif [ ! -e '{flag}' ]; then touch '{flag}'; git -C '{other}' push -q origin HEAD:main; fi\nexit 0\n")
    hook.chmod(0o755)
    r = close(closable)
    assert r.returncode == 0, r.stdout + r.stderr
    assert flag.exists()
    assert "merge" in r.stdout.lower()
    assert remote_head(remote_of(closable)) == git(closable, "rev-parse", "HEAD").strip()
    assert (closable / "notes" / "elsewhere.md").exists()
    assert len(git(closable, "log", "-1", "--format=%P").split()) == 2      # a merge commit, not a rebase


def test_close_merge_conflict_stops_and_leaves_the_merge(closable, tmp_path):
    other = clone(remote_of(closable), tmp_path / "other")
    (other / "augment_wiki" / "search.json").write_text("{\"theirs\": true}\n", encoding="utf-8")
    commit(other, "a clashing file")
    hook = closable / ".git" / "hooks" / "pre-push"
    hook.write_text(f"#!/bin/sh\ngit -C '{other}' push -q origin HEAD:main 2>/dev/null\nexit 0\n")
    hook.chmod(0o755)
    r = close(closable)
    assert r.returncode == 1
    assert "git merge --abort" in r.stdout + r.stderr
    assert (closable / ".git" / "MERGE_HEAD").exists()


def test_close_gives_up_after_four_attempts(closable, tmp_path):
    other = clone(remote_of(closable), tmp_path / "other")
    hook = closable / ".git" / "hooks" / "pre-push"
    counter = tmp_path / "n"
    hook.write_text(f"#!/bin/sh\necho x >> '{counter}'\nn=$(wc -l < '{counter}')\ncd '{other}' && echo $n > c$n.txt && git add -A && git commit -q -m c$n && git push -q origin HEAD:main\nexit 0\n")
    hook.chmod(0o755)
    r = close(closable)
    assert r.returncode == 1
    assert len(counter.read_text().split()) == 4
    assert "4" in r.stdout + r.stderr


def test_close_nothing_to_commit(closable):
    assert close(closable).returncode == 0
    head = git(closable, "rev-parse", "HEAD").strip()
    n = len(ledger_lines(closable))
    r = close(closable)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "nothing to commit" in r.stdout.lower()
    assert git(closable, "rev-parse", "HEAD").strip() == head
    assert len(ledger_lines(closable)) == n              # no marker for a close that wrote nothing


def test_close_refuses_when_behind(closable, tmp_path):
    other = clone(remote_of(closable), tmp_path / "other")
    (other / "notes" / "elsewhere.md").write_text("# Elsewhere\n\nInvented.\n", encoding="utf-8")
    commit(other, "ahead of the clone")
    git(other, "push", "-q", "origin", "HEAD:main")
    r = close(closable)
    assert r.returncode == 1
    assert "BEHIND" in r.stdout + r.stderr
    assert markers(closable) == []


def test_close_refuses_without_a_reachable_remote_unless_no_push(closable):
    git(closable, "remote", "set-url", "origin", str(closable / "no-such-remote"))
    r = close(closable)
    assert r.returncode == 1 and "cannot confirm" in (r.stdout + r.stderr).lower()
    assert markers(closable) == []
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(markers(closable)) == 1
    assert head_message(closable).startswith("SWEEP ")


def test_close_no_push_commits_only(closable):
    before = remote_head(remote_of(closable))
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    assert remote_head(remote_of(closable)) == before
    assert head_message(closable).startswith("SWEEP ")


def test_close_pushes_to_a_named_branch(closable):
    git(closable, "push", "-q", "origin", "HEAD:refs/heads/sweeps")    # freshness needs the branch to exist
    r = close(closable, "--branch", "sweeps")
    assert r.returncode == 0, r.stdout + r.stderr
    assert remote_head(remote_of(closable), "sweeps") == git(closable, "rev-parse", "HEAD").strip()


def test_close_refuses_to_commit_a_lock_file(closable):
    (closable / "augment_wiki" / ".ledger.lock").write_text("1234 now\n", encoding="utf-8")
    head = git(closable, "rev-parse", "HEAD").strip()
    r = close(closable)
    assert r.returncode == 1 and ".lock" in r.stdout + r.stderr
    assert git(closable, "rev-parse", "HEAD").strip() == head
    assert markers(closable) == []                                  # refused before the marker, not after
    assert git(closable, "diff", "--cached", "--name-only").strip() == ""


def test_close_untracked_note_alone_is_nothing_to_commit(closable):
    assert close(closable).returncode == 0
    inbox = closable / "notes" / "_inbox"          # out of scope in the fixture config, so no view changes
    inbox.mkdir()
    (inbox / "unrelated.md").write_text("# Unrelated\n\nInvented.\n", encoding="utf-8")
    r = close(closable)
    assert r.returncode == 0 and "nothing to commit" in r.stdout.lower()
    assert len(markers(closable)) == 1


def test_close_stages_frontmatter_edits_and_new_wiki_files_only(closable):
    stray = closable / "notes" / "10-19 Practice" / "unrelated.md"
    stray.write_text("# Unrelated\n\nInvented.\n", encoding="utf-8")
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    changed = git(closable, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert "augment_wiki/history.jsonl" in changed and "augment_wiki/search.json" in changed
    assert "notes/10-19 Practice/unrelated.md" not in changed
    assert "notes/10-19 Practice/sample-source.md" in changed       # sync_source_state's frontmatter lines
    assert git(closable, "status", "--porcelain").strip() == "?? \"notes/10-19 Practice/unrelated.md\""


def test_close_archives_resolved_queue_items(closable):
    q = closable / "augment_wiki" / "verify-queue.md"
    run("sweep_queue.py", closable, "add", "--type", "Q", "--text", "a question", "--ask", "decide", check=True)
    qid = run("sweep_queue.py", closable, "list", check=True).stdout.split("|")[0].strip().lstrip("- ").strip()
    run("sweep_queue.py", closable, "resolve", qid, "--note", "done", check=True)
    commit(closable, "queue work")
    git(closable, "push", "-q", "origin", "HEAD:main")
    r = close(closable)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "archived" in r.stdout


def test_close_help_and_usage(closable):
    assert run("sweep_close.py", "--help").returncode == 0
    r = run("sweep_close.py", closable)          # no --summary
    assert r.returncode == 2


# ---- fix round 1 ----

def test_close_accept_defect_needs_a_reason(closable):
    seed_defect(closable)
    for bad in ("dangling relationship link", "dangling relationship link -- ", " -- only a reason"):
        r = close(closable, "--accept-defect", bad)
        assert r.returncode == 2, (bad, r.stdout)
        assert "reason" in r.stdout
    assert markers(closable) == []


def test_close_does_not_regenerate_relations(closable):
    assert close(closable).returncode == 0
    assert not (closable / "augment_wiki" / "view" / "relations.md").exists()


def test_close_leaves_a_clean_tree_after_a_merged_retry(closable, tmp_path):
    other = clone(remote_of(closable), tmp_path / "other")
    pending = other / "augment_wiki" / "history.pending"
    pending.mkdir()
    entry = {"id": "verify-run-2026-12-01", "kind": "verify_run", "ran": "2026-12-01"}
    (pending / "20261201T000000-x.jsonl").write_text(json.dumps(entry) + "\n", encoding="utf-8")
    commit(other, "a pending write from the connector")
    hook = closable / ".git" / "hooks" / "pre-push"
    flag = tmp_path / "pushed-once"
    hook.write_text(f"#!/bin/sh\nif [ ! -e '{flag}' ]; then touch '{flag}'; git -C '{other}' push -q origin HEAD:main; fi\nexit 0\n")
    hook.chmod(0o755)
    r = close(closable)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (closable / "augment_wiki" / "history.pending" / "20261201T000000-x.jsonl").exists()
    assert git(closable, "status", "--porcelain").strip() == ""
    assert remote_head(remote_of(closable)) == git(closable, "rev-parse", "HEAD").strip()


def commit_note(v, rel, text):
    p = v / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    commit(v, "add " + rel)
    git(v, "push", "-q", "origin", "HEAD:main")
    return p


def test_close_leaves_a_body_edited_note_and_commits_nothing_else(closable):
    note = commit_note(closable, "notes/_inbox/mine.md", "# Mine\n\nOriginal body.\n")
    assert close(closable).returncode == 0                      # settle the regeneration first
    note.write_text("# Mine\n\nOriginal body, edited in Obsidian.\n", encoding="utf-8")
    head = git(closable, "rev-parse", "HEAD").strip()
    r = close(closable)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "left for you: notes/_inbox/mine.md (body edited)" in r.stdout
    assert "nothing to commit" in r.stdout.lower()
    assert git(closable, "rev-parse", "HEAD").strip() == head
    assert len(markers(closable)) == 1                          # no second marker
    assert git(closable, "status", "--porcelain").strip() == "M notes/_inbox/mine.md"


def test_close_body_edit_is_listed_but_not_in_the_commit(closable):
    note = commit_note(closable, "notes/_inbox/mine.md", "# Mine\n\nOriginal body.\n")
    note.write_text("# Mine\n\nEdited body.\n", encoding="utf-8")
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "left for you: notes/_inbox/mine.md (body edited)" in r.stdout
    changed = git(closable, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert "notes/_inbox/mine.md" not in changed and "augment_wiki/history.jsonl" in changed
    assert "staged " in r.stdout and "augment_wiki/history.jsonl" in r.stdout
    assert git(closable, "status", "--porcelain").strip() == "M notes/_inbox/mine.md"


def test_close_commits_a_frontmatter_only_note_change(closable):
    note = commit_note(closable, "notes/_inbox/fm.md", "# Title\n\nBody stays.\n")
    assert close(closable).returncode == 0
    note.write_text("---\ntags: [x]\n---\n# Title\n\nBody stays.\n", encoding="utf-8")
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "notes/_inbox/fm.md" in git(closable, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert "left for you" not in r.stdout
    assert len(markers(closable)) == 2


def test_close_refuses_when_paths_are_already_staged(closable):
    p = closable / "notes" / "_inbox" / "staged.md"
    p.parent.mkdir(parents=True)
    p.write_text("# Staged\n\nInvented.\n", encoding="utf-8")
    git(closable, "add", "notes/_inbox/staged.md")
    r = close(closable)
    assert r.returncode == 1
    assert "already holds staged paths" in r.stdout and "notes/_inbox/staged.md" in r.stdout
    assert markers(closable) == []


def test_close_never_stages_outside_wiki_and_notes(closable):
    obs = closable / ".obsidian" / "workspace.json"
    obs.parent.mkdir()
    obs.write_text("{}\n", encoding="utf-8")
    commit(closable, "track the editor state")
    git(closable, "push", "-q", "origin", "HEAD:main")
    obs.write_text("{\"changed\": true}\n", encoding="utf-8")
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    changed = git(closable, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert ".obsidian/workspace.json" not in changed and "augment_wiki/history.jsonl" in changed
    assert git(closable, "status", "--porcelain").strip() == "M .obsidian/workspace.json"


# ---- task 11 fix round: --no-commit and the close's scope ----

def test_close_no_commit_marks_and_lists_but_commits_nothing(closable):
    head = git(closable, "rev-parse", "HEAD").strip()
    r = close(closable, "--no-commit")
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(markers(closable)) == 1                                  # the marker and compaction ran
    assert "would stage: augment_wiki/history.jsonl" in r.stdout
    assert git(closable, "rev-parse", "HEAD").strip() == head
    assert git(closable, "diff", "--cached", "--name-only").strip() == ""
    assert remote_head(remote_of(closable)) == head


def test_close_stages_memory_skills_root_and_assisted_inbox_captures(closable):
    cfg = closable / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "skills:\n  root: augment_skills\n", encoding="utf-8")
    offer = closable / "augment_memory" / "offers" / "o-1.md"
    offer.parent.mkdir(parents=True)
    offer.write_text("---\nkind: content\n---\nAn invented offer.\n", encoding="utf-8")
    ref = closable / "augment_skills" / "demo" / "references" / "rules.md"
    ref.parent.mkdir(parents=True)
    ref.write_text("# Rules\n\n- one\n", encoding="utf-8")
    commit(closable, "memory offer and a skill")
    git(closable, "push", "-q", "origin", "HEAD:main")
    assert close(closable).returncode == 0                              # settle the regeneration first

    offer.unlink()                                                      # the sweep removes the offer
    card = closable / "augment_memory" / "card" / "c-1.md"
    card.parent.mkdir(parents=True)
    card.write_text("---\ntitle: invented\n---\nA lesson.\n", encoding="utf-8")
    ref.write_text("# Rules\n\n- one\n- two\n", encoding="utf-8")
    (closable / "augment_skills" / "demo" / "CHANGELOG.md").write_text("- 2026-12-03 two\n", encoding="utf-8")
    inbox = closable / "notes" / "_inbox"
    inbox.mkdir(exist_ok=True)
    (inbox / "captured.md").write_text("---\nassisted_by: claude\naugment: \"#to-process\"\n---\n# Captured\n\nInvented.\n",
                                       encoding="utf-8")
    (inbox / "mine.md").write_text("# Mine\n\nInvented.\n", encoding="utf-8")
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    changed = git(closable, "show", "--name-only", "--format=", "HEAD").splitlines()
    for p in ("augment_memory/offers/o-1.md", "augment_memory/card/c-1.md",
              "augment_skills/demo/references/rules.md", "augment_skills/demo/CHANGELOG.md",
              "notes/_inbox/captured.md", "augment_wiki/history.jsonl"):
        assert p in changed, p
    assert "notes/_inbox/mine.md" not in changed
    assert git(closable, "status", "--porcelain").strip() == "?? notes/_inbox/mine.md"


# ---- task 11 fix round: run_marker --next-id and --id ----

def test_run_marker_next_id_prints_and_writes_nothing(tmp_vault):
    import datetime
    today = datetime.date.today().isoformat()
    before = (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes()
    r = run("run_marker.py", tmp_vault, "dream", "--next-id", check=True)
    assert r.stdout.strip() == f"dream-run-{today}"
    assert (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes() == before
    run("run_marker.py", tmp_vault, "dream", check=True)
    assert run("run_marker.py", tmp_vault, "dream", "--next-id", check=True).stdout.strip() == f"dream-run-{today}b"


def test_run_marker_id_writes_exactly_that_id_and_refuses_a_taken_one(tmp_vault):
    r = run("run_marker.py", tmp_vault, "dream", "--id", "dream-run-2026-12-02", "--ran", "2026-12-03 04:10",
            "--phases", '{"detect": "ok"}')
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip() == "dream-run-2026-12-02"
    e = markers(tmp_vault, "dream_run")[-1]
    assert e["id"] == "dream-run-2026-12-02" and e["ran"] == "2026-12-03 04:10" and e["phases"] == {"detect": "ok"}
    before = (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes()
    r = run("run_marker.py", tmp_vault, "dream", "--id", "dream-run-2026-12-02")
    assert r.returncode == 1 and "already" in r.stderr
    r = run("run_marker.py", tmp_vault, "dream", "--id", "verify-run-2026-12-02")
    assert r.returncode in (1, 2) and "dream" in r.stderr
    assert (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes() == before


# ---- task 11 fix round: note_record re-stamps from the current entry ----

def test_note_record_restamp_keeps_produced_and_the_rest(tmp_vault):
    r = run("note_record.py", tmp_vault, "source", "--id", SOURCE_ID, "--hash", "feedf00d",
            "--processed", "2026-12-03", "--auto", "--run", "dream-run-2026-12-03")
    assert r.returncode == 0, r.stdout + r.stderr
    e = ledger_lines(tmp_vault)[-1]
    assert e["id"] == SOURCE_ID and e["hash"] == "feedf00d" and e["processed"] == "2026-12-03"
    assert e["produced"] == [NOTE_ID] and e["kind"] == "note" and e["status"] == "processed"
    assert e["auto"] is True and e["run"] == "dream-run-2026-12-03"


def test_note_record_add_produced_appends_without_duplicates(tmp_vault):
    new = "augment_wiki/concept/minted-concept.md"
    run("note_record.py", tmp_vault, "source", "--id", SOURCE_ID, "--add-produced", new, NOTE_ID, check=True)
    assert ledger_lines(tmp_vault)[-1]["produced"] == [NOTE_ID, new]
    run("note_record.py", tmp_vault, "source", "--id", SOURCE_ID, "--add-produced", new, check=True)
    assert ledger_lines(tmp_vault)[-1]["produced"] == [NOTE_ID, new]


def test_note_record_new_source_still_needs_kind_hash_status(tmp_vault):
    before = (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes()
    r = run("note_record.py", tmp_vault, "source", "--id", "notes/10-19 Practice/unknown.md", "--hash", "deadbeef")
    assert r.returncode in (1, 2) and "--kind" in r.stderr
    assert (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes() == before


# ---- final review fixes ----

def test_close_labels_a_deleted_note_deleted_or_moved(closable):
    commit_note(closable, "notes/_inbox/gone.md", "# Gone\n\nBody.\n")
    (closable / "notes" / "_inbox" / "gone.md").unlink()
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "left for you: notes/_inbox/gone.md (deleted or moved)" in r.stdout
    assert "body edited" not in r.stdout


def fm_line(path, key):
    import re
    m = re.search(rf"^{key}:(.*?)\r?$", path.read_text(encoding="utf-8-sig"), re.M)
    return m.group(1).strip() if m else None


def test_note_record_wiki_set_status_writes_the_note_frontmatter(tmp_vault):
    r = run("note_record.py", tmp_vault, "wiki", "--rel", NOTE_ID, "--note", "queued for a rebuild",
            "--set", "status=#stale", "--set", "stale_reason=source rewritten")
    assert r.returncode == 0, r.stdout + r.stderr
    assert ledger_lines(tmp_vault)[-1]["status"] == "#stale"
    assert fm_line(tmp_vault / NOTE_ID, "status") == '"#stale"'


def test_note_record_wiki_dry_run_leaves_the_note_alone(tmp_vault):
    before = (tmp_vault / NOTE_ID).read_bytes()
    r = run("note_record.py", tmp_vault, "wiki", "--rel", NOTE_ID, "--note", "x", "--set", "status=#stale",
            "--dry-run")
    assert r.returncode == 0
    assert (tmp_vault / NOTE_ID).read_bytes() == before


def test_close_id_writes_the_marker_under_that_id(closable):
    commit_note(closable, "notes/_inbox/fm2.md", "# T\n\nBody.\n")
    (closable / "notes" / "_inbox" / "fm2.md").write_text("---\ntags: [y]\n---\n# T\n\nBody.\n", encoding="utf-8")
    r = run("run_marker.py", closable, "sweep", "--next-id", check=True)
    rid = r.stdout.strip()
    r = close(closable, "--no-push", "--id", rid)
    assert r.returncode == 0, r.stdout + r.stderr
    assert [m["id"] for m in markers(closable)] == [rid]


def test_close_id_refuses_a_taken_or_malformed_id(closable):
    before = (closable / "augment_wiki" / "history.jsonl").read_bytes()
    r = close(closable, "--no-push", "--id", "dream-run-2026-12-03")
    assert r.returncode == 2 and "--id" in r.stdout + r.stderr
    ledger.append(str(closable), [{"id": "verify-run-2026-12-01", "kind": "verify_run", "ran": "2026-12-01"}])
    commit(closable, "an earlier sweep")
    r = close(closable, "--no-push", "--id", "verify-run-2026-12-01")
    assert r.returncode == 2 and "cannot name a sweep marker" in r.stdout + r.stderr
    assert len(markers(closable, "verify_run")) == 1 and markers(closable) == []


def test_close_with_a_fresh_sweep_id_on_a_day_that_has_a_verify_marker(closable):
    import datetime
    today = datetime.date.today().isoformat()
    ledger.append(str(closable), [{"id": f"verify-run-{today}", "kind": "verify_run", "ran": today}])
    commit(closable, "an earlier sweep under the old name")
    rid = run("run_marker.py", closable, "sweep", "--next-id", check=True).stdout.strip()
    assert rid == f"sweep-run-{today}"
    r = close(closable, "--no-push", "--id", rid)
    assert r.returncode == 0, r.stdout + r.stderr
    assert [m["id"] for m in markers(closable)] == [rid]
    r = close(closable, "--no-push", "--id", f"verify-run-{today}")
    assert r.returncode == 2 and "run_marker.py <vault> sweep --next-id" in r.stdout + r.stderr


def _answer_and_commit(v, channel, verdict="hold", date=None):
    """Add a queue item, answer it on `channel`, and commit the way a sweep does after each answer."""
    iid = run("sweep_queue.py", v, "add", "--type", "Q", "--text", f"{channel} item", "--ask", "Say.", check=True).stdout.strip()
    extra = ["--date", date] if date else []
    run("sweep_queue.py", v, "answer", iid, verdict, "--channel", channel, *extra, check=True)
    run("gen_verify_queue.py", v, check=True)
    git(v, "add", "-A")
    git(v, "commit", "-q", "-m", f"answer {iid}")
    return iid


def test_close_id_writes_the_marker_for_sweep_answers_even_with_nothing_to_stage(closable):
    assert close(closable, "--no-push").returncode == 0
    first = [m["id"] for m in markers(closable)]
    _answer_and_commit(closable, "sweep")
    head = git(closable, "rev-parse", "HEAD").strip()
    rid = run("run_marker.py", closable, "sweep", "--next-id", check=True).stdout.strip()
    r = close(closable, "--no-push", "--id", rid)
    assert r.returncode == 0, r.stdout + r.stderr
    assert [m["id"] for m in markers(closable)] == first + [rid]
    assert "sweep answer" in r.stdout and git(closable, "rev-parse", "HEAD").strip() != head   # the marker is committed
    # without --id the close keeps its old behaviour: nothing staged, no marker
    _answer_and_commit(closable, "sweep")
    r = close(closable, "--no-push")
    assert r.returncode == 0 and "nothing to commit" in r.stdout.lower() and len(markers(closable)) == len(first) + 1


def test_close_id_ignores_tick_answers_and_answers_before_the_last_marker(closable):
    import datetime
    today = datetime.date.today().isoformat()
    assert close(closable, "--no-push").returncode == 0
    # a marker from before the `answers` field: it covers by day
    ledger.append(str(closable), [{"id": f"sweep-run-{today}z", "kind": "sweep_run", "ran": f"{today} 08:00"}])
    commit(closable, "an earlier sweep")
    n = len(markers(closable))
    _answer_and_commit(closable, "tick")
    _answer_and_commit(closable, "sweep", date="2026-01-02")          # answered before the last marker
    rid = run("run_marker.py", closable, "sweep", "--next-id", check=True).stdout.strip()
    head = git(closable, "rev-parse", "HEAD").strip()
    r = close(closable, "--no-push", "--id", rid)
    assert r.returncode == 0 and "nothing to commit" in r.stdout.lower(), r.stdout + r.stderr
    assert len(markers(closable)) == n and git(closable, "rev-parse", "HEAD").strip() == head


def test_close_id_empty_sweep_with_no_answers_writes_no_marker(closable):
    assert close(closable, "--no-push").returncode == 0
    n = len(markers(closable))
    rid = run("run_marker.py", closable, "sweep", "--next-id", check=True).stdout.strip()
    r = close(closable, "--no-push", "--id", rid)
    assert r.returncode == 0 and "nothing to commit" in r.stdout.lower()
    assert len(markers(closable)) == n


def test_a_marker_covers_its_answers_so_a_second_close_the_same_day_adds_none(closable):
    assert close(closable, "--no-push").returncode == 0
    n = len(markers(closable))
    iid = _answer_and_commit(closable, "sweep")
    r = close(closable, "--no-push", "--id", run("run_marker.py", closable, "sweep", "--next-id", check=True).stdout.strip())
    assert r.returncode == 0, r.stdout + r.stderr
    (_, *later) = markers(closable)
    assert len(later) == n and later[-1]["answers"] == [{"id": iid, "date": later[-1]["ran"][:10], "rev": 1}]
    # the same day, nothing answered since: no second marker, and the ledger stays as it was
    lines = ledger_lines(closable)
    r = close(closable, "--no-push", "--id", run("run_marker.py", closable, "sweep", "--next-id", check=True).stdout.strip())
    assert r.returncode == 0 and "nothing to commit" in r.stdout.lower()
    assert ledger_lines(closable) == lines and len(markers(closable)) == n + 1
    # a new answer after it is covered by the next marker alone
    iid2 = _answer_and_commit(closable, "sweep")
    r = close(closable, "--no-push", "--id", run("run_marker.py", closable, "sweep", "--next-id", check=True).stdout.strip())
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(markers(closable)) == n + 2
    assert [a["id"] for a in markers(closable)[-1]["answers"]] == [iid2]


def test_a_close_with_something_to_stage_records_the_answers_it_covers(closable):
    iid = _answer_and_commit(closable, "sweep")
    assert close(closable, "--no-push").returncode == 0
    (m,) = markers(closable)
    assert [a["id"] for a in m["answers"]] == [iid]
    # ... so a later --id close with nothing new to stage does not count them again
    r = close(closable, "--no-push", "--id", run("run_marker.py", closable, "sweep", "--next-id", check=True).stdout.strip())
    assert r.returncode == 0 and "nothing to commit" in r.stdout.lower() and len(markers(closable)) == 1


def test_close_merge_refused_by_a_dirty_file_does_not_advise_abort(closable, tmp_path):
    obs = closable / ".obsidian" / "workspace.json"
    obs.parent.mkdir()
    obs.write_text("{}\n", encoding="utf-8")
    commit(closable, "track the editor state")
    git(closable, "push", "-q", "origin", "HEAD:main")
    other = clone(remote_of(closable), tmp_path / "other")
    (other / ".obsidian" / "workspace.json").write_text("{\"remote\": true}\n", encoding="utf-8")
    commit(other, "remote editor state")
    obs.write_text("{\"local\": true}\n", encoding="utf-8")       # dirty here, never staged by the close
    hook = closable / ".git" / "hooks" / "pre-push"
    hook.write_text(f"#!/bin/sh\ngit -C '{other}' push -q origin HEAD:main 2>/dev/null\nexit 0\n")
    hook.chmod(0o755)
    r = close(closable)
    assert r.returncode == 1
    assert "git merge --abort" not in r.stdout + r.stderr
    assert ".obsidian/workspace.json" in r.stdout
    assert not (closable / ".git" / "MERGE_HEAD").exists()


def test_close_add_takes_paths_literally(closable):
    inbox = closable / "notes" / "_inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    (inbox / "x[1].md").write_text("---\nassisted_by: claude\n---\n# X\n\nCaptured.\n", encoding="utf-8")
    (inbox / "x1.md").write_text("# Mine\n\nNot a capture.\n", encoding="utf-8")
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    changed = git(closable, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert "notes/_inbox/x[1].md" in changed and "notes/_inbox/x1.md" not in changed


def test_infer_kind_tolerates_a_non_string_kind():
    assert ledger.infer_kind({"id": "notes/x.md", "kind": ["note"]}) == "source"
    assert ledger.infer_kind({"id": "notes/x.md", "kind": {"a": 1}}) == "source"
    assert ledger.validate({"id": "notes/x.md", "kind": ["note"]})
