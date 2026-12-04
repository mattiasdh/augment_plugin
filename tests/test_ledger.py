"""ledger.py: the write profile, validation, the one append path, and the id helpers."""
import json
import os
import time
from datetime import date
from pathlib import Path

import pytest

import ledger
from conftest import NOTE_ENTRY, NOTE_ID, SOURCE_ID

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ledger"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def history(v):
    return (v / "augment_wiki" / "history.jsonl").read_bytes()


PROMO = {"id": "promotion:aa_memory/conventions/office-numbers.md#office-numbers", "kind": "promotion",
         "item": "augment_wiki/concept/office-numbers.md", "aa_path": "aa_memory/conventions/office-numbers.md",
         "item_hash": "0a1b2c3d", "state": "queued", "date": "2026-12-03"}
GOOD_RUN = {"id": "verify-run-2026-12-03", "kind": "verify_run", "ran": "2026-12-03 10:00"}


def test_profile_version_read_from_file():
    profile = load(Path(ledger.__file__).resolve().parents[1] / "schema" / "write-profile.json")
    assert ledger.PROFILE_VERSION == profile["version"] == "1"


def test_valid_fixtures_pass():
    files = sorted((FIXTURES / "valid").glob("*.json"))
    assert files
    for f in files:
        assert ledger.validate(load(f)) == [], f.name


def test_invalid_fixtures_report():
    files = sorted((FIXTURES / "invalid").glob("*.json"))
    assert files
    for f in files:
        e = load(f)
        expect = e.pop("_expect")
        problems = ledger.validate(e)
        assert problems, f.name
        for want in expect:
            assert any(want in p for p in problems), (f.name, want, problems)


def test_validate_reports_every_problem_not_the_first():
    e = {"id": NOTE_ID, "type": "concept", "kind": "principle", "title": "", "status": "#fresh",
         "compiled": "2026-12-03", "flags": 0}
    problems = ledger.validate(e)
    assert len(problems) == 3, problems          # title, status, compiled_from


def test_validate_non_object():
    assert ledger.validate(["not", "an", "object"]) == ["entry is not a JSON object"]


def test_infer_kind():
    assert ledger.infer_kind({"id": SOURCE_ID, "kind": "note"}) == "source"
    assert ledger.infer_kind({"id": NOTE_ID, "type": "concept"}) == "wiki"
    assert ledger.infer_kind(GOOD_RUN) == "run"
    assert ledger.infer_kind({"id": SOURCE_ID, "event": "comment", "date": "2026-12-03"}) == "event"
    assert ledger.infer_kind({"id": "restyle", "kind": "restyle"}) == "tooling"
    assert ledger.infer_kind(PROMO) == "promotion"
    assert ledger.infer_kind({"id": NOTE_ID, "kind": "promotion"}) == "promotion"   # kind wins over the id fallback


def test_validate_explicit_kind():
    assert any("unknown entry kind" in p for p in ledger.validate(GOOD_RUN, kind="bogus"))
    assert ledger.validate(GOOD_RUN, kind="wiki")       # a run marker is not a wiki entry


def test_append_writes_nothing_on_any_invalid(tmp_vault):
    before = history(tmp_vault)
    bad = {"id": "dream-run-2026-12-03", "kind": "dream_run", "date": "2026-12-03"}
    with pytest.raises(ledger.LedgerError) as exc:
        ledger.append(str(tmp_vault), [GOOD_RUN, bad])
    assert any("entry 2" in p and "ran" in p for p in exc.value.problems), exc.value.problems
    assert history(tmp_vault) == before
    assert not (tmp_vault / "augment_wiki" / ".ledger.lock").exists()


def test_append_one_line_per_entry(tmp_vault):
    before = history(tmp_vault).decode("utf-8").splitlines()
    second = dict(GOOD_RUN, id="dream-run-2026-12-03", kind="dream_run", phases=["drift"])
    ledger.append(str(tmp_vault), [GOOD_RUN, second])
    text = history(tmp_vault).decode("utf-8")
    assert text.endswith("\n")
    lines = text.splitlines()
    assert lines[:len(before)] == before
    assert [json.loads(l) for l in lines[len(before):]] == [GOOD_RUN, second]
    assert not (tmp_vault / "augment_wiki" / ".ledger.lock").exists()


def test_append_after_torn_tail_starts_a_new_line(tmp_vault):
    h = tmp_vault / "augment_wiki" / "history.jsonl"
    h.write_bytes(h.read_bytes() + b'{"id": "torn", ')
    ledger.append(str(tmp_vault), [GOOD_RUN])
    assert h.read_text(encoding="utf-8").splitlines()[-1] == json.dumps(GOOD_RUN)


def test_append_breaks_a_stale_lock(tmp_vault):
    lock = tmp_vault / "augment_wiki" / ".ledger.lock"
    lock.write_text("12345\n")
    old = time.time() - 120
    os.utime(lock, (old, old))
    ledger.append(str(tmp_vault), [GOOD_RUN])
    assert not lock.exists()
    assert json.loads(history(tmp_vault).decode().splitlines()[-1]) == GOOD_RUN


def test_append_refuses_while_locked(tmp_vault, monkeypatch):
    monkeypatch.setattr(ledger, "LOCK_WAIT", 0.2)
    lock = tmp_vault / "augment_wiki" / ".ledger.lock"
    lock.write_text("12345\n")
    before = history(tmp_vault)
    with pytest.raises(ledger.LedgerError) as exc:
        ledger.append(str(tmp_vault), [GOOD_RUN])
    assert any("locked" in p for p in exc.value.problems)
    assert history(tmp_vault) == before
    assert lock.exists()                             # someone else's lock is not ours to remove


def test_read_index(tmp_vault):
    idx = ledger.read_index(str(tmp_vault))
    assert set(idx) == {SOURCE_ID, NOTE_ID}
    assert idx[NOTE_ID]["title"] == NOTE_ENTRY["title"]


def test_read_index_last_entry_wins(tmp_vault):
    p = tmp_vault / "augment_wiki" / "index.jsonl"
    p.write_text(p.read_text() + json.dumps(dict(NOTE_ENTRY, flags=2)) + "\n")
    assert ledger.read_index(str(tmp_vault))[NOTE_ID]["flags"] == 2


def test_read_index_missing_is_empty(tmp_path):
    assert ledger.read_index(str(tmp_path)) == {}


def test_source_entry_valid():
    e = ledger.source_entry(SOURCE_ID, "note", "0a1b2c3d", "renamed", "2026-11-20", [NOTE_ID],
                            note="moved", renamed_to="notes/10-19 Practice/moved.md")
    assert ledger.validate(e) == []
    assert e["renamed_to"] == "notes/10-19 Practice/moved.md" and e["note"] == "moved"
    assert "note" not in ledger.source_entry(SOURCE_ID, "note", "0a1b2c3d", "processed", "2026-11-20", [])


def test_wiki_entry_from_index(tmp_vault):
    e = ledger.wiki_entry(str(tmp_vault), NOTE_ID, "Keyword [[b]] gained", auto=True, run="dream-run-2026-12-03")
    assert ledger.validate(e) == []
    assert e["title"] == NOTE_ENTRY["title"] and e["compiled_from"] == NOTE_ENTRY["compiled_from"]
    assert (e["note"], e["auto"], e["run"]) == ("Keyword [[b]] gained", True, "dream-run-2026-12-03")


def test_wiki_entry_drops_projection_and_previous_write_keys(tmp_vault):
    p = tmp_vault / "augment_wiki" / "history.jsonl"
    carried = dict(NOTE_ENTRY, public_figure=True, note="old reason", auto=True, run="dream-run-2026-11-01",
                   used={"opens": 3})
    p.write_text(p.read_text() + json.dumps(carried) + "\n")
    e = ledger.wiki_entry(str(tmp_vault), NOTE_ID, "new reason")
    assert e["public_figure"] is True                # state is carried
    assert e["note"] == "new reason"
    assert "auto" not in e and "run" not in e and "used" not in e
    assert ledger.validate(e) == []


def test_wiki_entry_overrides(tmp_vault):
    e = ledger.wiki_entry(str(tmp_vault), NOTE_ID, "r", status="#stale", stale_reason="source edited", flags=None)
    assert e["status"] == "#stale" and e["stale_reason"] == "source edited" and "flags" not in e


def test_wiki_entry_title_fallback(tmp_vault):
    untitled = {k: v for k, v in NOTE_ENTRY.items() if k != "title"}
    for p in (tmp_vault / "augment_wiki" / "index.jsonl", tmp_vault / "augment_wiki" / "history.jsonl"):
        p.write_text(json.dumps(untitled) + "\n")
    e = ledger.wiki_entry(str(tmp_vault), NOTE_ID, "r")
    assert e["title"] == "Sample concept holds for the fixture"
    p.write_text(json.dumps(dict(NOTE_ENTRY, title="")) + "\n")
    assert ledger.wiki_entry(str(tmp_vault), NOTE_ID, "r")["title"] == "Sample concept holds for the fixture"


def test_wiki_entry_newer_history_line_wins_over_index(tmp_vault):
    with open(tmp_vault / "augment_wiki" / "history.jsonl", "a") as f:
        f.write(json.dumps(dict(NOTE_ENTRY, status="#stale", stale_reason="source edited")) + "\n")
    e = ledger.wiki_entry(str(tmp_vault), NOTE_ID, "r")
    assert (e["status"], e["stale_reason"]) == ("#stale", "source edited")


def test_wiki_entry_finds_uncompacted_mint(tmp_vault):
    minted = dict(NOTE_ENTRY, id="augment_wiki/concept/minted-note.md", title="Minted note")
    with open(tmp_vault / "augment_wiki" / "history.jsonl", "a") as f:
        f.write("\n" + json.dumps(minted) + "\n")
    e = ledger.wiki_entry(str(tmp_vault), minted["id"], "r")
    assert e["compiled_from"] == NOTE_ENTRY["compiled_from"] and e["title"] == "Minted note"


def test_wiki_entry_pending_line_wins_over_history(tmp_vault):
    pending = tmp_vault / "augment_wiki" / "history.pending"
    pending.mkdir()
    (pending / "20261203T1000.jsonl").write_text(json.dumps(dict(NOTE_ENTRY, flags=1)) + "\n")
    (pending / "20261203T1100.jsonl").write_text(json.dumps(dict(NOTE_ENTRY, flags=2)) + "\n")
    assert ledger.wiki_entry(str(tmp_vault), NOTE_ID, "r")["flags"] == 2


def test_count_accepts_integral_float_never_bool():
    e = dict(NOTE_ENTRY, flags=1.0)
    assert ledger.validate(e) == []
    assert ledger.validate(dict(NOTE_ENTRY, flags=True))
    assert ledger.validate(dict(NOTE_ENTRY, flags=-1))


def test_wiki_entry_unrecorded_note_from_frontmatter(tmp_vault):
    (tmp_vault / "augment_wiki" / "index.jsonl").write_text("")
    (tmp_vault / "augment_wiki" / "history.jsonl").write_text("")
    e = ledger.wiki_entry(str(tmp_vault), NOTE_ID, "minted")
    assert (e["type"], e["kind"], e["status"], e["compiled"]) == ("concept", "principle", "#current", "2026-11-20")
    assert e["title"] == "Sample concept holds for the fixture"
    assert e["compiled_from"] == [] and e["flags"] == 0


def test_run_marker_first_of_the_day(tmp_vault):
    e = ledger.run_marker(str(tmp_vault), "dream", "2026-12-03 02:10", phases=["drift"])
    assert e == {"id": "dream-run-2026-12-03", "kind": "dream_run", "ran": "2026-12-03 02:10", "phases": ["drift"]}
    assert ledger.validate(e) == []


def test_run_marker_letter_suffix(tmp_vault):
    ledger.append(str(tmp_vault), [GOOD_RUN])
    assert ledger.run_marker(str(tmp_vault), "verify", "2026-12-03")["id"] == "verify-run-2026-12-03b"
    ledger.append(str(tmp_vault), [dict(GOOD_RUN, id="verify-run-2026-12-03b")])
    assert ledger.run_marker(str(tmp_vault), "verify", "2026-12-03")["id"] == "verify-run-2026-12-03c"
    assert ledger.run_marker(str(tmp_vault), "dream", "2026-12-03")["id"] == "dream-run-2026-12-03"


def test_queue_id_new_form():
    assert ledger.queue_id("CV", date(2026, 12, 3), {"CV-261203-1"}) == "CV-261203-2"
    assert ledger.queue_id("Q", date(2026, 12, 3), {"CV-261203-4", "Q-261202-7"}) == "Q-261203-1"
    assert ledger.queue_id("MB", date(2026, 12, 3), {"MB-261203-1", "MB-261203-3"}) == "MB-261203-4"
    with pytest.raises(ValueError):
        ledger.queue_id("XX", date(2026, 12, 3), set())


def test_regexes_accept_legacy():
    for s in ("Q-1203-1", "CV-2026-08-29-1", "Q-261203-4"):
        assert ledger.QUEUE_ID_RE.fullmatch(s), s
    for s in ("CV-2026-08-29-1", "MB-261203-2", "RM-261203-1"):
        assert ledger.GATE_ID_RE.fullmatch(s), s
    assert not ledger.GATE_ID_RE.search("Q-261203-1")


def test_regexes_find_whole_ids_in_a_queue_line():
    m = ledger.GATE_ID_RE.search("1. CV-2026-08-29-1 | `a-note` and `b-note`")
    assert m and m.group(0) == "CV-2026-08-29-1"
    m = ledger.QUEUE_ID_RE.search("- Q-1203-12 | a question")
    assert m and m.group(0) == "Q-1203-12"


def test_rewrote_object_shape():
    good = dict(NOTE_ENTRY, rewrote={"from": "a", "to": "b", "count": 2})
    assert ledger.validate(good) == []
    bad = ledger.validate(dict(NOTE_ENTRY, rewrote={"from": "a", "count": -1, "extra": 1}))
    assert any("rewrote: missing required key 'to'" in p for p in bad), bad
    assert any("rewrote: unexpected key 'extra'" in p for p in bad), bad
    assert any("rewrote must be object" in p for p in ledger.validate(dict(NOTE_ENTRY, rewrote=[1])))
    assert "rewrote" in ledger._PER_WRITE


def test_renamed_and_deleted_carry_excluded_shape():
    base = {"id": SOURCE_ID, "kind": "note", "hash": "0a1b2c3d", "declared": "2026-11-01", "note": "x"}
    assert ledger.validate(dict(base, status="renamed", renamed_to="notes/x.md", renamed="2026-12-03")) == []
    assert ledger.validate(dict(base, status="deleted", deleted="2026-12-03")) == []
    assert ledger.validate(dict(base, status="excluded", processed="2026-11-01"))   # still forbidden there


# ---- promotion lines ----

def test_promotion_line_valid_and_appendable(tmp_vault):
    assert ledger.validate(PROMO) == []
    ledger.append(tmp_vault, [PROMO])
    assert json.loads(history(tmp_vault).splitlines()[-1])["state"] == "queued"


def test_promotion_every_state_accepted_unknown_refused():
    for st in ("queued", "proposed", "merged", "closed", "held", "declined", "linked"):
        extra = {"held_hash": "0a1b2c3d"} if st == "held" else {}
        assert ledger.validate(dict(PROMO, state=st, **extra)) == [], st
    assert ledger.validate(dict(PROMO, state="moved", to="augment_wiki/concept/new.md")) == []
    assert any("state" in p for p in ledger.validate(dict(PROMO, state="open")))


def test_promotion_unknown_key_refused():
    assert any("unexpected key 'colour'" in p for p in ledger.validate(dict(PROMO, colour="x")))


def test_promotion_empty_hash_only_when_linked():
    assert any("item_hash" in p for p in ledger.validate(dict(PROMO, item_hash="")))
    assert ledger.validate(dict(PROMO, item_hash="", state="linked")) == []
    assert any("item_hash" in p for p in ledger.validate(dict(PROMO, item_hash="0a1b2c3d4")))
    assert any("item_hash" in p for p in ledger.validate(dict(PROMO, item_hash="0A1B2C3D")))
    assert any("item_hash" in p for p in ledger.validate(dict(PROMO, item_hash="0a1b2c3d4", state="linked")))


def test_promotion_moved_needs_to():
    assert any("'to'" in p for p in ledger.validate(dict(PROMO, state="moved")))


def test_promotion_id_and_aa_path():
    assert any("id" in p for p in ledger.validate(dict(PROMO, id="promotion:notes/x.md#k")))
    assert any("does not match the id" in p for p in ledger.validate(dict(PROMO, aa_path="aa_memory/other.md")))


def test_promotion_state_keeps_last_line_per_id(tmp_vault):
    other = dict(PROMO, id="promotion:aa_memory/b.md#k", aa_path="aa_memory/b.md")
    ledger.append(tmp_vault, [PROMO, other, ledger.run_marker(tmp_vault, "verify", "2026-12-03 10:00")])
    ledger.append(tmp_vault, [dict(PROMO, state="proposed", mr_iid=4)])
    st = ledger.promotion_state(tmp_vault)
    assert set(st) == {PROMO["id"], other["id"]}
    assert st[PROMO["id"]]["state"] == "proposed" and st[PROMO["id"]]["mr_iid"] == 4
    assert st[other["id"]]["state"] == "queued"


def test_promotion_state_empty_without_history(tmp_path):
    assert ledger.promotion_state(tmp_path) == {}
