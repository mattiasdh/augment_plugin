"""Tag, alias and dismissal writes all reach the ledger (and only after it accepts them)."""
import json
import sys

import pytest

import apply_aliases
import apply_keywords
import dismiss_pairs
import ledger
from conftest import NOTE, NOTE_ID, SOURCE_ID

RUN = "verify-run-2026-12-03"
OTHER_ID = "augment_wiki/concept/another-concept.md"


def run(mod, monkeypatch, vault, *args):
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
        NOTE.replace("Sample concept holds for the fixture", "Another concept for the fixture"),
        encoding="utf-8")
    return tmp_vault


def test_keyword_write_requires_reason(vault, monkeypatch):
    before = (vault / NOTE_ID).read_bytes()
    assert run(apply_keywords, monkeypatch, vault, "sample-concept::another-concept") != 0
    assert (vault / NOTE_ID).read_bytes() == before
    assert len(history(vault)) == 2


def test_keyword_ledger_line_written(vault, monkeypatch):
    assert run(apply_keywords, monkeypatch, vault, "--reason", "r", "--run", RUN,
               "sample-concept::another-concept") == 0
    lines = history(vault)
    assert len(lines) == 3
    assert lines[-1]["run"] == RUN and lines[-1]["id"] == NOTE_ID
    assert "Keyword [[another-concept]] gained" in lines[-1]["note"]
    assert '[[another-concept]]' in (vault / NOTE_ID).read_text(encoding="utf-8")


def test_record_only_after_untracked_write(vault, monkeypatch):
    path = vault / NOTE_ID
    path.write_text(path.read_text(encoding="utf-8").replace(
        "sources:", 'keywords: ["[[another-concept]]"]\nsources:'), encoding="utf-8")
    before = path.read_bytes()
    assert run(apply_keywords, monkeypatch, vault, "--record-only", "--reason", "r",
               "sample-concept::another-concept") == 0
    assert path.read_bytes() == before
    lines = history(vault)
    assert len(lines) == 3 and "Keyword [[another-concept]] gained" in lines[-1]["note"]


def test_record_only_refuses_absent_tag(vault, monkeypatch):
    assert run(apply_keywords, monkeypatch, vault, "--record-only", "--reason", "r",
               "sample-concept::another-concept") != 0
    assert len(history(vault)) == 2


def test_invalid_entry_leaves_note_untouched(vault, monkeypatch):
    monkeypatch.setitem(ledger.PROFILE["kinds"]["wiki"]["required"], "zzz", "text")
    before = (vault / NOTE_ID).read_bytes()
    assert run(apply_keywords, monkeypatch, vault, "--reason", "r",
               "sample-concept::another-concept") != 0
    assert (vault / NOTE_ID).read_bytes() == before
    assert len(history(vault)) == 2


def test_alias_line_carries_prev(vault, monkeypatch):
    (vault / SOURCE_ID).write_text("# Sample source\n\nAlpha and Beta are names.\n", encoding="utf-8")
    assert run(apply_aliases, monkeypatch, vault, "sample-concept", "Alpha", "--reason", "r") == 0
    assert run(apply_aliases, monkeypatch, vault, "sample-concept", "Alpha", "Beta", "--reason", "r") == 0
    lines = history(vault)
    assert lines[-1]["prev"] == ["Alpha"]
    assert lines[-2]["prev"] == []
    assert "Beta" in (vault / NOTE_ID).read_text(encoding="utf-8")


def test_alias_requires_reason(vault, monkeypatch):
    (vault / SOURCE_ID).write_text("Alpha\n", encoding="utf-8")
    before = (vault / NOTE_ID).read_bytes()
    assert run(apply_aliases, monkeypatch, vault, "sample-concept", "Alpha") != 0
    assert (vault / NOTE_ID).read_bytes() == before


def test_dismiss_rejects_unknown_slug(vault, monkeypatch):
    assert run(dismiss_pairs, monkeypatch, vault, "--note", "why", "sample-concept::does-not-exist") != 0
    assert not (vault / "augment_wiki" / "relations_dismissed.jsonl").exists()


def test_dismiss_root_is_first_arg(vault, monkeypatch):
    assert run(dismiss_pairs, monkeypatch, vault, "--note", "why", "sample-concept::another-concept") == 0
    side = vault / "augment_wiki" / "relations_dismissed.jsonl"
    assert json.loads(side.read_text(encoding="utf-8").splitlines()[0])["pair"] == \
        ["sample-concept", "another-concept"]


def _tag_note(vault):
    path = vault / NOTE_ID
    path.write_text(path.read_text(encoding="utf-8").replace(
        "sources:", 'keywords: ["[[another-concept]]"]\nsources:'), encoding="utf-8")


def _sidecar(vault):
    p = vault / "augment_wiki" / "relations_dismissed.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def test_plain_remove_leaves_sidecar_alone(vault, monkeypatch):
    _tag_note(vault)
    assert run(apply_keywords, monkeypatch, vault, "--remove", "--reason", "r",
               "sample-concept::another-concept") == 0
    assert "another-concept]]\"" not in (vault / NOTE_ID).read_text(encoding="utf-8")
    assert "Keyword [[another-concept]] removed" in history(vault)[-1]["note"]
    assert _sidecar(vault) == []


def test_remove_no_link_records_removed_pair_only(vault, monkeypatch):
    _tag_note(vault)
    assert run(apply_keywords, monkeypatch, vault, "--remove", "--no-link", "--reason", "r",
               "sample-concept::another-concept", "another-concept::sample-concept") == 0
    recs = _sidecar(vault)
    assert len(recs) == 1 and "ruling" not in recs[0]
    assert recs[0]["pair"] == ["sample-concept", "another-concept"] and recs[0]["note"] == "r"


def test_no_link_needs_remove(vault, monkeypatch):
    assert run(apply_keywords, monkeypatch, vault, "--no-link", "--reason", "r",
               "sample-concept::another-concept") != 0


def test_keyword_note_write_failure_is_loud(vault, monkeypatch):
    def boom(path, text):
        raise OSError("disk full")
    monkeypatch.setattr(apply_keywords, "_write", boom)
    code = run(apply_keywords, monkeypatch, vault, "--reason", "r", "sample-concept::another-concept")
    assert code != 0 and "ledger line" in str(code) and "WAS written" in str(code)
    assert len(history(vault)) == 3


def test_alias_note_write_failure_is_loud(vault, monkeypatch):
    (vault / SOURCE_ID).write_text("Alpha\n", encoding="utf-8")
    def boom(path, text):
        raise OSError("disk full")
    monkeypatch.setattr(apply_aliases, "put", boom)
    code = run(apply_aliases, monkeypatch, vault, "sample-concept", "Alpha", "--reason", "r")
    assert code != 0 and "WAS written" in str(code)
    assert len(history(vault)) == 3


def test_alias_malformed_frontmatter_refused_before_ledger(vault, monkeypatch):
    (vault / SOURCE_ID).write_text("Alpha\n", encoding="utf-8")
    (vault / NOTE_ID).write_text("---\ntype: \"[[concept]]\"\nkind: \"[[principle]]\"\n", encoding="utf-8")
    before = (vault / NOTE_ID).read_bytes()
    assert run(apply_aliases, monkeypatch, vault, "sample-concept", "Alpha", "--reason", "r") != 0
    assert (vault / NOTE_ID).read_bytes() == before
    assert len(history(vault)) == 2
