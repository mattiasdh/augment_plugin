"""undo_run reverts a night's tag and alias writes and names what it cannot; ledger_guard states its depth."""
import json
import subprocess
import sys

import pytest

import apply_aliases
import apply_keywords
import ledger
import ledger_guard
import undo_run
from conftest import NOTE, NOTE_ID, SOURCE_ID

RUN = "dream-run-2026-12-03"
OTHER_ID = "augment_wiki/concept/another-concept.md"


def call(mod, monkeypatch, vault, *args):
    monkeypatch.setattr(sys, "argv", [mod.__name__ + ".py", str(vault), *args])
    try:
        mod.main()
    except SystemExit as e:
        return e.code
    return 0


def history(vault):
    p = vault / "augment_wiki" / "history.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


@pytest.fixture
def vault(tmp_vault):
    (tmp_vault / OTHER_ID).write_text(
        NOTE.replace("Sample concept holds for the fixture", "Another concept for the fixture"), encoding="utf-8")
    (tmp_vault / SOURCE_ID).write_text("# Sample source\n\nAlpha and Beta and Gamma are names.\n", encoding="utf-8")
    return tmp_vault


def alias(monkeypatch, vault, *names, extra=("--auto", "--run", RUN)):
    assert call(apply_aliases, monkeypatch, vault, "sample-concept", *names, "--reason", "r", *extra) == 0


def test_undo_reverts_alias(vault, monkeypatch, capsys):
    alias(monkeypatch, vault, "Alpha", extra=())
    alias(monkeypatch, vault, "Alpha", "Beta")
    before = len(history(vault))
    assert call(undo_run, monkeypatch, vault, RUN) == 0
    text = (vault / NOTE_ID).read_text(encoding="utf-8")
    assert 'aliases: ["Alpha"]' in text and "Beta" not in text
    last = history(vault)[-1]
    assert len(history(vault)) == before + 1
    assert last["run"] == f"undo-{RUN}" and last["prev"] == ["Alpha", "Beta"] and last["aliases"] == ["Alpha"] and not last.get("auto")
    assert RUN in last["note"]


def test_undo_alias_changed_since_is_not_overwritten(vault, monkeypatch, capsys):
    alias(monkeypatch, vault, "Alpha")
    alias(monkeypatch, vault, "Gamma", extra=())
    assert call(undo_run, monkeypatch, vault, RUN) == 0
    assert f"NOT REVERTED: aliases on sample-concept changed since {RUN}" in capsys.readouterr().out
    assert 'aliases: ["Gamma"]' in (vault / NOTE_ID).read_text(encoding="utf-8")


def test_undo_comma_alias_split_by_person_is_not_overwritten(vault, monkeypatch, capsys):
    (vault / SOURCE_ID).write_text("# Sample source\n\nSmith, John and Smith and John.\n", encoding="utf-8")
    alias(monkeypatch, vault, "Smith, John")
    assert history(vault)[-1]["aliases"] == ["Smith, John"]
    alias(monkeypatch, vault, "Smith", "John", extra=())
    assert call(undo_run, monkeypatch, vault, RUN) == 0
    assert f"NOT REVERTED: aliases on sample-concept changed since {RUN}" in capsys.readouterr().out
    assert 'aliases: ["Smith", "John"]' in (vault / NOTE_ID).read_text(encoding="utf-8")


def test_undo_alias_line_without_aliases_field(vault, monkeypatch, capsys):
    alias(monkeypatch, vault, "Alpha")
    p = vault / "augment_wiki" / "history.jsonl"
    rows = history(vault)
    del rows[-1]["aliases"]
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert call(undo_run, monkeypatch, vault, RUN) == 0
    assert "NOT REVERTED: aliases on sample-concept (no written list recorded)" in capsys.readouterr().out
    assert 'aliases: ["Alpha"]' in (vault / NOTE_ID).read_text(encoding="utf-8")


def test_undo_alias_without_prev_is_reported(vault, monkeypatch, capsys):
    alias(monkeypatch, vault, "Alpha", extra=())
    alias(monkeypatch, vault, "Alpha", extra=("--auto", "--run", RUN, "--record-only"))
    assert call(undo_run, monkeypatch, vault, RUN) == 0
    assert "NOT REVERTED: aliases on sample-concept (no prior list recorded)" in capsys.readouterr().out
    assert 'aliases: ["Alpha"]' in (vault / NOTE_ID).read_text(encoding="utf-8")


def test_undo_reports_unrevertable_mint(vault, monkeypatch, capsys):
    alias(monkeypatch, vault, "Alpha")
    ledger.append(vault, [ledger.wiki_entry(vault, OTHER_ID, "MINT: a new concept", auto=True, run=RUN)])
    assert call(undo_run, monkeypatch, vault, RUN) == 0
    out = capsys.readouterr().out
    assert "NOT REVERTED: " + OTHER_ID in out
    assert "aliases" in out and "restored" in out


def test_undo_keyword_records_no_link_dismissal(vault, monkeypatch):
    assert call(apply_keywords, monkeypatch, vault, "--auto", "--run", RUN, "--reason", "r",
                "sample-concept::another-concept") == 0
    assert call(undo_run, monkeypatch, vault, RUN) == 0
    side = vault / "augment_wiki" / "relations_dismissed.jsonl"
    recs = [json.loads(l) for l in side.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert [r["pair"] for r in recs] == [["sample-concept", "another-concept"]]


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_guard_reports_shallow(tmp_path, capsys):
    src = tmp_path / "src"
    (src / "augment_wiki").mkdir(parents=True)
    _git(src, "init", "-q")
    _git(src, "config", "user.email", "t@example.com")
    _git(src, "config", "user.name", "t")
    for i in range(5):
        with open(src / "augment_wiki/history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"n": i}) + "\n")
        _git(src, "add", "-A")
        _git(src, "commit", "-q", "-m", f"c{i}")
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--depth", "2", f"file://{src}", str(clone))
    assert ledger_guard.losses(str(clone)) == []
    checked, missing = ledger_guard.depth(str(clone))
    assert (checked, missing) == (2, 1)
    sys.argv = ["ledger_guard.py", str(clone)]
    ledger_guard.main()
    assert "checked 2 commits (1 parents missing: shallow clone)" in capsys.readouterr().out
    full = ledger_guard.depth(str(src))
    assert full == (5, 0)
