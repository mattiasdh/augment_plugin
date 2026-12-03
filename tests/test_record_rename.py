"""record_rename: renames, deletions and restores, with their citations, ledger and text."""
import json
import os
import subprocess
import sys
import unicodedata

import pytest

import ledger
import record_rename
from conftest import (NOTE, NOTE_ID, REPO_SOURCE_TEXT, SCRIPTS, SOURCE_ID, commit, git,
                      write_jsonl)
from hash_source import content_hash

RUN = "dream-run-2026-12-03"
NEW_ID = "notes/10-19 Practice/renamed-source.md"
FOLDER = "notes/10-19 Practice"
CFG = {"scope": {"rules": [{"path": FOLDER, "in_scope": True, "default": "#to-process"}]}}

CITING_NOTE = """---
type: "[[concept]]"
kind: "[[principle]]"
status: "#current"
generated:
  by: augment/claude-code
  at: 2026-11-20 09:15
sources: ["[[sample-source]]", "[[other-source]]"]
---
# Sample concept holds for the fixture

A body paragraph that mentions [[sample-source]] in passing.

## Links
- related [[another-concept]]
  Why: the fixture needs one link, unlike [[sample-source]] here.
  Source: [[sample-source]]

## Decisions
- 2026-11-20, design: keep the fixture small. [[sample-source]]
- 2026-11-21, design: another decision. [[other-source]]

## See also
- [[sample-source]]
"""


def rr(vault, *args):
    out = subprocess.run([sys.executable, str(SCRIPTS / "record_rename.py"), str(vault), *args],
                         capture_output=True, text=True)
    return out


def ok(vault, *args):
    out = rr(vault, *args)
    assert out.returncode == 0, out.stdout + out.stderr
    return out.stdout


def hist_bytes(vault):
    return (vault / "augment_wiki" / "history.jsonl").read_bytes()


def hist(vault):
    return [json.loads(l) for l in hist_bytes(vault).decode("utf-8").splitlines() if l.strip()]


def last(vault, id_):
    return [e for e in hist(vault) if e.get("id") == id_][-1]


def index(vault):
    p = vault / "augment_wiki" / "index.jsonl"
    return {e["id"]: e for e in (json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip())}


def add_sources(vault, texts, cited_by=None):
    """Seed sources {id: text} into the ledger and index, real hashes, uncited unless named."""
    entries = []
    for sid, text in texts.items():
        p = vault / sid
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        entries.append({"id": sid, "kind": "note", "hash": content_hash(str(p)), "status": "processed",
                        "processed": "2026-11-20", "produced": list(cited_by or [])})
    for name in ("history.jsonl", "index.jsonl"):
        p = vault / "augment_wiki" / name
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        write_jsonl(p, rows + entries)
    return entries


def move(vault, old=SOURCE_ID, new=NEW_ID):
    git(vault, "mv", old, new)
    commit(vault, "rename")


# ---- renames ----

def test_rename_records_pair_and_citations(tmp_repo_vault):
    h = index(tmp_repo_vault)[SOURCE_ID]["hash"]
    move(tmp_repo_vault)
    out = ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    assert f"RECORDED  RENAME  {SOURCE_ID} => {NEW_ID}" in out
    old, new, note = last(tmp_repo_vault, SOURCE_ID), last(tmp_repo_vault, NEW_ID), last(tmp_repo_vault, NOTE_ID)
    assert (old["status"], old["renamed_to"], old["renamed"]) == ("renamed", NEW_ID, ledger_today())
    assert (new["status"], new["hash"], new["produced"], new["kind"], new["processed"]) == (
        "processed", h, [NOTE_ID], "note", "2026-11-20")
    assert note["compiled_from"] == [{"source": NEW_ID, "hash": h}]
    assert note["status"] == "#current" and SOURCE_ID in note["note"] and NEW_ID in note["note"]
    idx = index(tmp_repo_vault)                       # compaction ran
    assert idx[SOURCE_ID]["status"] == "renamed" and idx[NOTE_ID]["compiled_from"][0]["source"] == NEW_ID
    assert b'augment: "#processed #linked"' in (tmp_repo_vault / NEW_ID).read_bytes()   # source state synced


def ledger_today():
    import datetime
    return datetime.date.today().isoformat()


def test_rename_single_argument_form(tmp_repo_vault):
    move(tmp_repo_vault)
    ok(tmp_repo_vault, f"{SOURCE_ID} => {NEW_ID}")
    assert last(tmp_repo_vault, SOURCE_ID)["renamed_to"] == NEW_ID


def test_unquoted_arrow_refused(tmp_repo_vault):
    move(tmp_repo_vault)
    before = hist_bytes(tmp_repo_vault)
    out = rr(tmp_repo_vault, SOURCE_ID, "=")          # what the shell leaves of an unquoted =>
    assert out.returncode == 2 and "quote" in out.stderr
    assert hist_bytes(tmp_repo_vault) == before


def test_rename_rewrites_citation_text(tmp_repo_vault):
    (tmp_repo_vault / NOTE_ID).write_text(CITING_NOTE, encoding="utf-8")
    commit(tmp_repo_vault, "note")
    move(tmp_repo_vault)
    out = ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    want = (CITING_NOTE
            .replace('sources: ["[[sample-source]]"', 'sources: ["[[renamed-source]]"')
            .replace("  Source: [[sample-source]]", "  Source: [[renamed-source]]")
            .replace("small. [[sample-source]]", "small. [[renamed-source]]"))
    assert (tmp_repo_vault / NOTE_ID).read_text(encoding="utf-8") == want
    assert "text: 3" in out
    assert "3 citation" in last(tmp_repo_vault, NOTE_ID)["note"]


def test_rewrite_link_forms(tmp_path):
    p = tmp_path / "n.md"
    p.write_text("---\nsources: [\"[[old|Old label]]\"]\n---\n# T\n\n## Decisions\n"
                 "- a [[old|L]] b [[old#H]] c [[old-other]] d [[old#H|L2]]\n", encoding="utf-8")
    assert record_rename.rewrite_citations(str(p), "old", "new") == 4
    assert p.read_text(encoding="utf-8") == (
        "---\nsources: [\"[[new|Old label]]\"]\n---\n# T\n\n## Decisions\n"
        "- a [[new|L]] b [[new#H]] c [[old-other]] d [[new#H|L2]]\n")


def test_rewrite_skips_already_updated(tmp_repo_vault):
    (tmp_repo_vault / NOTE_ID).write_text(CITING_NOTE.replace("[[sample-source]]", "[[renamed-source]]"),
                                          encoding="utf-8")
    commit(tmp_repo_vault, "obsidian updated links")
    before = (tmp_repo_vault / NOTE_ID).read_bytes()
    assert record_rename.rewrite_citations(str(tmp_repo_vault / NOTE_ID), "sample-source", "renamed-source") == 0
    move(tmp_repo_vault)
    ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    assert (tmp_repo_vault / NOTE_ID).read_bytes() == before
    assert last(tmp_repo_vault, NOTE_ID)["compiled_from"][0]["source"] == NEW_ID


def test_rewrite_dedupes_sources_entry(tmp_path):
    p = tmp_path / "n.md"
    p.write_text('---\nsources: ["[[old]]", "[[new]]"]\n---\n# T\n', encoding="utf-8")
    assert record_rename.rewrite_citations(str(p), "old", "new") == 1
    assert p.read_text(encoding="utf-8") == '---\nsources: ["[[new]]"]\n---\n# T\n'


def test_rewrite_preserves_crlf_bom(tmp_repo_vault):
    raw = b"\xef\xbb\xbf" + CITING_NOTE.replace("\n", "\r\n").encode("utf-8")
    p = tmp_repo_vault / NOTE_ID
    p.write_bytes(raw)
    assert record_rename.rewrite_citations(str(p), "sample-source", "renamed-source") == 3
    got = p.read_bytes()
    assert got.startswith(b"\xef\xbb\xbf") and b"\n" not in got.replace(b"\r\n", b"")
    assert got.count(b"[[renamed-source]]") == 3 and got.count(b"[[sample-source]]") == 3


def test_rewrite_block_list_sources(tmp_path):
    p = tmp_path / "n.md"
    p.write_text('---\nsources:\n  - "[[old]]"\n  - "[[x]]"\ntitle: t\n---\n# T\n[[old]]\n', encoding="utf-8")
    assert record_rename.rewrite_citations(str(p), "old", "new") == 1
    assert p.read_text(encoding="utf-8") == '---\nsources:\n  - "[[new]]"\n  - "[[x]]"\ntitle: t\n---\n# T\n[[old]]\n'


def test_nfd_filename_matched(tmp_repo_vault):
    nfc = f"{FOLDER}/Métré.md"
    moved_nfc = f"{FOLDER}/2026/Métré.md"
    add_sources(tmp_repo_vault, {nfc: "# M\n\n" + "Invented line on quantities.\n" * 3})
    commit(tmp_repo_vault, "metre")
    (tmp_repo_vault / FOLDER / "2026").mkdir()
    os.rename(tmp_repo_vault / nfc, tmp_repo_vault / unicodedata.normalize("NFD", moved_nfc))
    commit(tmp_repo_vault, "move into year folder")
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  RENAME  {nfc} => {moved_nfc}" in out, out
    assert last(tmp_repo_vault, nfc)["renamed_to"] == moved_nfc
    assert last(tmp_repo_vault, moved_nfc)["status"] == "processed"
    assert "DELETED" not in out


def test_nfd_argument_normalised(tmp_repo_vault):
    move(tmp_repo_vault)
    ok(tmp_repo_vault, unicodedata.normalize("NFD", SOURCE_ID), "=>", NEW_ID)
    assert last(tmp_repo_vault, SOURCE_ID)["status"] == "renamed"


def test_hash_mismatch_refused_without_edited(tmp_repo_vault):
    move(tmp_repo_vault)
    (tmp_repo_vault / NEW_ID).write_text(REPO_SOURCE_TEXT + "Extra invented line.\n", encoding="utf-8")
    before = hist_bytes(tmp_repo_vault)
    out = rr(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    assert out.returncode == 1 and "--edited" in out.stdout + out.stderr
    assert hist_bytes(tmp_repo_vault) == before


def test_edited_flag_records_new_hash_and_stales(tmp_repo_vault):
    move(tmp_repo_vault)
    (tmp_repo_vault / NEW_ID).write_text(REPO_SOURCE_TEXT + "Extra invented line.\n", encoding="utf-8")
    ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID, "--edited")
    assert last(tmp_repo_vault, NEW_ID)["hash"] == content_hash(str(tmp_repo_vault / NEW_ID))
    assert last(tmp_repo_vault, NOTE_ID)["status"] == "#stale"


def test_edited_rename_marks_stale(tmp_repo_vault):
    old_hash = index(tmp_repo_vault)[SOURCE_ID]["hash"]
    text = (REPO_SOURCE_TEXT.replace("line 3 ", "line three ").replace("line 7 ", "line seven ")
            .replace("line 11 ", "line eleven "))                      # 17 of 20 lines kept: 85%
    git(tmp_repo_vault, "mv", SOURCE_ID, NEW_ID)
    (tmp_repo_vault / NEW_ID).write_text(text, encoding="utf-8")
    commit(tmp_repo_vault, "rename and edit")
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  RENAME (edited)  {SOURCE_ID} => {NEW_ID}" in out
    new_hash = content_hash(str(tmp_repo_vault / NEW_ID))
    assert last(tmp_repo_vault, NEW_ID)["hash"] == new_hash != old_hash
    note = last(tmp_repo_vault, NOTE_ID)
    assert note["status"] == "#stale" and SOURCE_ID in note["stale_reason"] and NEW_ID in note["stale_reason"]
    assert note["compiled_from"] == [{"source": NEW_ID, "hash": old_hash}]


def test_edited_without_git_evidence_not_written(tmp_repo_vault):
    text = REPO_SOURCE_TEXT.replace("line 3 ", "line three ")
    os.unlink(tmp_repo_vault / SOURCE_ID)                         # moved and edited, not committed
    (tmp_repo_vault / NEW_ID).write_text(text, encoding="utf-8")
    before = hist_bytes(tmp_repo_vault)
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert "NOT RECORDED" in out and "no git evidence" in out
    assert hist_bytes(tmp_repo_vault) == before


def test_ambiguous_not_written(tmp_repo_vault):
    a, b = f"{FOLDER}/copy-a.md", f"{FOLDER}/copy-b.md"
    for p in (a, b):
        (tmp_repo_vault / p).write_text(REPO_SOURCE_TEXT, encoding="utf-8")
    (tmp_repo_vault / SOURCE_ID).unlink()
    commit(tmp_repo_vault, "split")
    before = hist_bytes(tmp_repo_vault)
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert "NOT RECORDED  ambiguous" in out and a in out and b in out
    assert hist_bytes(tmp_repo_vault) == before


def test_from_detect_alone_writes_nothing(tmp_repo_vault):
    move(tmp_repo_vault)
    before = hist_bytes(tmp_repo_vault)
    out = ok(tmp_repo_vault, "--from-detect")
    assert f"WOULD RECORD  RENAME  {SOURCE_ID} => {NEW_ID}" in out
    assert hist_bytes(tmp_repo_vault) == before


def test_auto_needs_run(tmp_repo_vault):
    out = rr(tmp_repo_vault, "--from-detect", "--auto")
    assert out.returncode == 2 and "--run" in out.stderr


# ---- deletions ----

def test_deletion_recorded_keep(tmp_repo_vault):
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  DELETED  {SOURCE_ID}" in out
    src, note = last(tmp_repo_vault, SOURCE_ID), last(tmp_repo_vault, NOTE_ID)
    assert (src["status"], src["deleted"], src["produced"]) == ("deleted", ledger_today(), [NOTE_ID])
    assert note["keep_citation"] == [SOURCE_ID]
    assert note["compiled_from"] == index(tmp_repo_vault)[NOTE_ID]["compiled_from"]
    assert note["status"] == "#current"
    # Conformance allowing a kept citation of a deleted source is Task 8's check.


def test_keep_marks_accumulate(tmp_repo_vault):
    other = f"{FOLDER}/other-source.md"
    add_sources(tmp_repo_vault, {other: "# Other\n\nInvented other text.\n"}, cited_by=[NOTE_ID])
    commit(tmp_repo_vault, "other")
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID, other)
    commit(tmp_repo_vault, "delete both")
    ok(tmp_repo_vault, "--deleted", SOURCE_ID)
    ok(tmp_repo_vault, "--deleted", other, "--keep")
    assert last(tmp_repo_vault, NOTE_ID)["keep_citation"] == [other, SOURCE_ID]


def test_deletion_rebuild_and_supersede(tmp_repo_vault):
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    ok(tmp_repo_vault, "--deleted", SOURCE_ID, "--rebuild")
    note = last(tmp_repo_vault, NOTE_ID)
    assert note["status"] == "#stale" and SOURCE_ID in note["stale_reason"] and "keep_citation" not in note


def test_deletion_supersede_flags(tmp_repo_vault):
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    ok(tmp_repo_vault, "--deleted", SOURCE_ID, "--supersede")
    note = last(tmp_repo_vault, NOTE_ID)
    assert note["status"] == "#flagged" and note["flags"] == 1
    assert note["flag_log"][-1]["source"] == SOURCE_ID


def test_deleted_refused_while_file_exists(tmp_repo_vault):
    before = hist_bytes(tmp_repo_vault)
    out = rr(tmp_repo_vault, "--deleted", SOURCE_ID)
    assert out.returncode == 1 and "still exists" in out.stdout + out.stderr
    assert hist_bytes(tmp_repo_vault) == before


def test_folder_move_six_renames_no_signal(tmp_repo_vault):
    old_dir, new_dir = f"{FOLDER}/Old folder", f"{FOLDER}/New folder"
    texts = {f"{old_dir}/part {n}.md": f"# Part {n}\n\nInvented part {n} text.\n" for n in range(1, 7)}
    add_sources(tmp_repo_vault, texts, cited_by=[NOTE_ID])
    commit(tmp_repo_vault, "parts")
    git(tmp_repo_vault, "mv", old_dir, new_dir)
    commit(tmp_repo_vault, "move folder")
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert out.count("RECORDED  RENAME  ") == 6
    assert "EXCEPTIONAL" not in out and "git restore" not in out
    for old in texts:
        assert last(tmp_repo_vault, old)["renamed_to"] == old.replace(old_dir, new_dir)
    assert record_rename.exceptional([], index(tmp_repo_vault), CFG) == []


def test_bulk_deletion_signalled(tmp_repo_vault):
    texts = {f"{FOLDER}/bulk {n}.md": f"# Bulk {n}\n\nInvented bulk {n} text.\n" for n in range(1, 6)}
    add_sources(tmp_repo_vault, texts)
    commit(tmp_repo_vault, "bulk")
    git(tmp_repo_vault, "rm", "-q", *texts)
    commit(tmp_repo_vault, "delete bulk")
    sha = git(tmp_repo_vault, "log", "-1", "--format=%h").strip()
    reasons = record_rename.exceptional(sorted(texts), index(tmp_repo_vault), CFG)
    assert any("5 or more" in r for r in reasons), reasons
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert out.count("RECORDED  DELETED  ") == 5
    assert "EXCEPTIONAL DELETION" in out and f"git restore --source={sha}^ --worktree --" in out
    assert "'notes/10-19 Practice/bulk 1.md'" in out


def test_four_uncited_deletions_not_signalled(tmp_repo_vault):
    texts = {f"{FOLDER}/bulk {n}.md": f"# Bulk {n}\n\nInvented bulk {n} text.\n" for n in range(1, 5)}
    add_sources(tmp_repo_vault, texts)
    assert record_rename.exceptional(sorted(texts), index(tmp_repo_vault), CFG) == []


def test_cited_deletion_signalled(tmp_repo_vault):
    reasons = record_rename.exceptional([SOURCE_ID], index(tmp_repo_vault), CFG)
    assert any(SOURCE_ID in r and "cited" in r for r in reasons), reasons
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    sha = git(tmp_repo_vault, "log", "-1", "--format=%h").strip()
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert "EXCEPTIONAL DELETION" in out and f"git restore --source={sha}^ --worktree -- " in out


def test_folder_emptied_signalled(tmp_repo_vault):
    sub = f"{FOLDER}/Project X"
    texts = {f"{sub}/a.md": "# A\n\nInvented a.\n", f"{sub}/b.md": "# B\n\nInvented b.\n"}
    add_sources(tmp_repo_vault, texts)
    reasons = record_rename.exceptional(sorted(texts), index(tmp_repo_vault), CFG)
    assert any(sub in r and "no remaining source" in r for r in reasons), reasons


def test_signal_lines_shape():
    lines = record_rename.signal_lines(["5 sources deleted in one run (5 or more)"], "abc1234",
                                       ["notes/a b.md", "notes/c.md"])
    assert any("5 or more" in l for l in lines)
    assert "git restore --source=abc1234^ --worktree -- 'notes/a b.md' notes/c.md" in "\n".join(lines)
    assert "git restore --source=HEAD --worktree -- notes/c.md" in "\n".join(
        record_rename.signal_lines([], None, ["notes/c.md"]))


def test_restore_reactivates(tmp_repo_vault):
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert last(tmp_repo_vault, NOTE_ID)["keep_citation"] == [SOURCE_ID]
    git(tmp_repo_vault, "checkout", "HEAD^", "--", SOURCE_ID)
    out = ok(tmp_repo_vault, "--restore", SOURCE_ID)
    assert f"RECORDED  RESTORED  {SOURCE_ID}" in out
    src = last(tmp_repo_vault, SOURCE_ID)
    assert src["status"] == "processed" and "deleted" not in src and src["produced"] == [NOTE_ID]
    assert "keep_citation" not in last(tmp_repo_vault, NOTE_ID)
    assert index(tmp_repo_vault)[SOURCE_ID]["status"] == "processed"


def test_restore_refuses_live_and_missing(tmp_repo_vault):
    assert "already recorded" in ok(tmp_repo_vault, "--restore", SOURCE_ID)
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    ok(tmp_repo_vault, "--deleted", SOURCE_ID)
    before = hist_bytes(tmp_repo_vault)
    out = rr(tmp_repo_vault, "--restore", SOURCE_ID)            # recorded deleted, file still gone
    assert out.returncode == 1 and "not on disk" in out.stdout + out.stderr
    assert hist_bytes(tmp_repo_vault) == before


# ---- shared behaviour ----

def test_idempotent(tmp_repo_vault):
    move(tmp_repo_vault)
    ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    before = hist_bytes(tmp_repo_vault)
    out = ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    assert "already recorded" in out
    assert hist_bytes(tmp_repo_vault) == before


def test_idempotent_deletion(tmp_repo_vault):
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    ok(tmp_repo_vault, "--deleted", SOURCE_ID)
    before = hist_bytes(tmp_repo_vault)
    assert "already recorded" in ok(tmp_repo_vault, "--deleted", SOURCE_ID)
    assert hist_bytes(tmp_repo_vault) == before


def test_auto_lines_carry_run(tmp_repo_vault):
    other = f"{FOLDER}/other-source.md"
    add_sources(tmp_repo_vault, {other: "# Other\n\nInvented other text.\n"}, cited_by=[NOTE_ID])
    commit(tmp_repo_vault, "other")
    move(tmp_repo_vault)
    git(tmp_repo_vault, "rm", "-q", other)
    commit(tmp_repo_vault, "delete other")
    n = len(hist(tmp_repo_vault))
    ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    written = hist(tmp_repo_vault)[n:]
    assert len(written) >= 4
    assert all(e.get("auto") is True and e.get("run") == RUN for e in written), written


def test_find_citing_union():
    idx = {"s.md": {"id": "s.md", "produced": ["augment_wiki/concept/a.md"]},
           "augment_wiki/concept/a.md": {"id": "augment_wiki/concept/a.md", "compiled_from": []},
           "augment_wiki/concept/b.md": {"id": "augment_wiki/concept/b.md",
                                         "compiled_from": [{"source": "s.md", "hash": "0a1b2c3d"}]},
           "augment_wiki/concept/c.md": {"id": "augment_wiki/concept/c.md",
                                         "compiled_from": [{"source": "t.md", "hash": "0a1b2c3d"}]}}
    assert record_rename.find_citing(idx, "s.md") == ["augment_wiki/concept/a.md", "augment_wiki/concept/b.md"]


def test_keep_citation_in_profile():
    e = dict(json.loads(json.dumps({"id": NOTE_ID, "type": "concept", "kind": "principle", "title": "T",
                                    "status": "#current", "compiled": "2026-11-20", "compiled_from": [],
                                    "flags": 0})), keep_citation=[SOURCE_ID])
    assert ledger.validate(e) == []
    assert "keep_citation" not in ledger._PER_WRITE


# ---- fix round 1: excluded sources, the rewrote field, reversal ----

def add_excluded(vault, sid, text):
    p = vault / sid
    p.write_text(text, encoding="utf-8")
    e = {"id": sid, "kind": "note", "hash": content_hash(str(p)), "status": "excluded", "declared": "2026-11-01"}
    for name in ("history.jsonl", "index.jsonl"):
        f = vault / "augment_wiki" / name
        rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
        write_jsonl(f, rows + [e])
    return e


def test_excluded_rename_recorded(tmp_repo_vault):
    ex, moved = f"{FOLDER}/private.md", f"{FOLDER}/2026/private.md"
    e = add_excluded(tmp_repo_vault, ex, "# Private\n\nInvented private text.\n")
    commit(tmp_repo_vault, "excluded")
    (tmp_repo_vault / FOLDER / "2026").mkdir()
    git(tmp_repo_vault, "mv", ex, moved)
    commit(tmp_repo_vault, "move")
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  RENAME  {ex} => {moved}" in out and "REFUSED" not in out
    old, new = last(tmp_repo_vault, ex), last(tmp_repo_vault, moved)
    assert (old["status"], old["renamed_to"], old["declared"]) == ("renamed", moved, "2026-11-01")
    assert "processed" not in old and "produced" not in old
    assert (new["status"], new["declared"], new["hash"]) == ("excluded", "2026-11-01", e["hash"])
    assert "processed" not in new and "produced" not in new


def test_excluded_deletion_recorded(tmp_repo_vault):
    ex = f"{FOLDER}/private.md"
    add_excluded(tmp_repo_vault, ex, "# Private\n\nInvented private text.\n")
    commit(tmp_repo_vault, "excluded")
    git(tmp_repo_vault, "rm", "-q", ex)
    commit(tmp_repo_vault, "delete")
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  DELETED  {ex}" in out and "REFUSED" not in out
    e = last(tmp_repo_vault, ex)
    assert (e["status"], e["declared"], e["deleted"]) == ("deleted", "2026-11-01", ledger_today())
    assert "processed" not in e and "produced" not in e


def test_rename_from_deleted_becomes_processed(tmp_repo_vault):
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    ok(tmp_repo_vault, "--deleted", SOURCE_ID)
    (tmp_repo_vault / FOLDER).mkdir(parents=True, exist_ok=True)    # git rm took the emptied folders
    (tmp_repo_vault / NEW_ID).write_text(REPO_SOURCE_TEXT, encoding="utf-8")   # it was a move after all
    ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    assert last(tmp_repo_vault, NEW_ID)["status"] == "processed"
    assert "keep_citation" not in last(tmp_repo_vault, NOTE_ID)


def test_rewrote_field_per_write(tmp_repo_vault):
    (tmp_repo_vault / NOTE_ID).write_text(CITING_NOTE, encoding="utf-8")
    commit(tmp_repo_vault, "note")
    move(tmp_repo_vault)
    ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    assert last(tmp_repo_vault, NOTE_ID)["rewrote"] == {"from": "sample-source", "to": "renamed-source", "count": 3}
    assert "rewrote" not in ledger.wiki_entry(str(tmp_repo_vault), NOTE_ID, "next write")


def test_folder_move_rewrote_count_zero(tmp_repo_vault):
    moved = f"{FOLDER}/2026/sample-source.md"
    (tmp_repo_vault / FOLDER / "2026").mkdir()
    move(tmp_repo_vault, SOURCE_ID, moved)
    ok(tmp_repo_vault, SOURCE_ID, "=>", moved)
    assert last(tmp_repo_vault, NOTE_ID)["rewrote"] == {"from": "sample-source", "to": "sample-source", "count": 0}


def test_reverse_rename_restores_citations(tmp_repo_vault):
    (tmp_repo_vault / NOTE_ID).write_text(CITING_NOTE, encoding="utf-8")
    commit(tmp_repo_vault, "note")
    h = index(tmp_repo_vault)[SOURCE_ID]["hash"]
    move(tmp_repo_vault)
    ok(tmp_repo_vault, SOURCE_ID, "=>", NEW_ID)
    assert (tmp_repo_vault / NOTE_ID).read_text(encoding="utf-8") != CITING_NOTE
    move(tmp_repo_vault, NEW_ID, SOURCE_ID)
    ok(tmp_repo_vault, NEW_ID, "=>", SOURCE_ID)
    assert (tmp_repo_vault / NOTE_ID).read_text(encoding="utf-8") == CITING_NOTE
    note = last(tmp_repo_vault, NOTE_ID)
    assert note["compiled_from"] == [{"source": SOURCE_ID, "hash": h}]
    assert note["rewrote"] == {"from": "renamed-source", "to": "sample-source", "count": 3}
    assert (last(tmp_repo_vault, SOURCE_ID)["status"], last(tmp_repo_vault, NEW_ID)["status"]) == ("processed", "renamed")


def undo(vault, *args):
    out = subprocess.run([sys.executable, str(SCRIPTS / "undo_run.py"), str(vault), RUN, *args],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    return out.stdout


def test_undo_prints_reversing_commands(tmp_repo_vault):
    (tmp_repo_vault / NOTE_ID).write_text(CITING_NOTE, encoding="utf-8")
    other = f"{FOLDER}/other source.md"
    add_sources(tmp_repo_vault, {other: "# Other\n\nInvented other text.\n"}, cited_by=[NOTE_ID])
    commit(tmp_repo_vault, "seed")
    move(tmp_repo_vault)
    git(tmp_repo_vault, "rm", "-q", other)
    commit(tmp_repo_vault, "delete other")
    sha = git(tmp_repo_vault, "log", "-1", "--format=%h").strip()
    ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    commit(tmp_repo_vault, "nightly record")
    before = hist_bytes(tmp_repo_vault)
    out = undo(tmp_repo_vault)
    assert hist_bytes(tmp_repo_vault) == before                       # never a ledger-only revert
    lines = out.splitlines()
    i = lines.index(f"NOT REVERTED: {SOURCE_ID} renamed to {NEW_ID}; reverse it by recording the reverse, "
                    "run from the vault:")
    assert lines[i + 1] == f"  mkdir -p '{FOLDER}'"
    assert lines[i + 2] == f"  mv '{NEW_ID}' '{SOURCE_ID}'"
    assert lines[i + 3].endswith(f"record_rename.py {tmp_repo_vault} '{NEW_ID}' '=>' '{SOURCE_ID}'")
    j = lines.index(f"NOT REVERTED: {other} recorded deleted; reverse it by recording the reverse, "
                    "run from the vault:")
    assert lines[j + 1] == f"  git restore --source={sha}^ --worktree -- '{other}'"
    assert lines[j + 2].endswith(f"--restore '{other}'")
    assert any(l.startswith(f"NOT REVERTED: {NOTE_ID} (citation repointed") for l in lines)
    for cmd in lines[i + 1:i + 4] + lines[j + 1:j + 3]:                # the commands work as printed
        r = subprocess.run(cmd.strip(), shell=True, cwd=str(tmp_repo_vault), capture_output=True, text=True)
        assert r.returncode == 0, (cmd, r.stdout, r.stderr)
    assert (tmp_repo_vault / NOTE_ID).read_text(encoding="utf-8") == CITING_NOTE
    assert last(tmp_repo_vault, SOURCE_ID)["status"] == "processed"
    assert last(tmp_repo_vault, other)["status"] == "processed"
    assert "keep_citation" not in last(tmp_repo_vault, NOTE_ID)


def _rename_by_ledger_only(vault):
    """Record the rename in the ledger without repointing the citing note (the legacy state)."""
    src = ledger.current_entry(vault, SOURCE_ID)
    ledger.append(vault, [dict(src, status="renamed", renamed_to=NEW_ID),
                          dict(src, id=NEW_ID, status="processed")])
    (vault / SOURCE_ID).rename(vault / NEW_ID)


def test_repoint_rewrites_citation_and_text(tmp_repo_vault):
    v = tmp_repo_vault
    (v / NOTE_ID).write_text(CITING_NOTE, encoding="utf-8")
    _rename_by_ledger_only(v)
    out = rr(v, "--repoint", SOURCE_ID, "--no-post")
    assert out.returncode == 0, out.stdout + out.stderr
    e = ledger.current_entry(v, NOTE_ID)
    assert [c["source"] for c in e["compiled_from"]] == [NEW_ID]
    assert e["rewrote"]["from"] == "sample-source" and e["rewrote"]["count"] > 0
    assert "[[renamed-source]]" in (v / NOTE_ID).read_text(encoding="utf-8")
    again = rr(v, "--repoint", SOURCE_ID, "--no-post")
    assert again.returncode == 0 and "nothing to repoint" in again.stdout


def test_deleted_applies_choice_to_recorded_deletion(tmp_repo_vault):
    v = tmp_repo_vault
    src = ledger.current_entry(v, SOURCE_ID)
    ledger.append(v, [dict(src, status="deleted", deleted="2026-09-01")])
    (v / SOURCE_ID).unlink()
    out = rr(v, "--deleted", SOURCE_ID, "--keep", "--no-post")
    assert out.returncode == 0 and out.stdout.startswith("RECORDED"), out.stdout
    assert ledger.current_entry(v, NOTE_ID)["keep_citation"] == [SOURCE_ID]
    again = rr(v, "--deleted", SOURCE_ID, "--keep", "--no-post")
    assert "already recorded" in again.stdout


def fm_status(path):
    import re
    return re.search(r"^status:\s*(.*?)\r?$", (path).read_text(encoding="utf-8-sig"), re.M).group(1)


def test_set_status_bytes_keeps_everything_else():
    raw = b'\xef\xbb\xbf---\r\ntype: "[[concept]]"\r\nstatus: "#current"\r\nsources: []\r\n---\r\n# T\r\nbody\r\n'
    out = record_rename.set_status_bytes(raw, "#stale")
    assert out == raw.replace(b'"#current"', b'"#stale"')
    bare = b"---\ntype: x\nkind: y\nsources: []\n---\nbody\n"
    assert record_rename.set_status_bytes(bare, "#stale") == \
        b'---\ntype: x\nkind: y\nstatus: "#stale"\nsources: []\n---\nbody\n'
    assert record_rename.set_status_bytes(b"no frontmatter\n", "#stale") == b"no frontmatter\n"


def test_edited_rename_writes_frontmatter_status(tmp_repo_vault):
    v = tmp_repo_vault
    git(v, "mv", SOURCE_ID, NEW_ID)
    (v / NEW_ID).write_text(REPO_SOURCE_TEXT + "An added edit line.\n", encoding="utf-8")
    out = rr(v, SOURCE_ID, "=>", NEW_ID, "--edited", "--no-post")
    assert out.returncode == 0, out.stdout + out.stderr
    assert ledger.current_entry(v, NOTE_ID)["status"] == "#stale"
    assert fm_status(v / NOTE_ID) == '"#stale"'


def test_repoint_crlf_bom_note_keeps_bytes(tmp_repo_vault):
    v = tmp_repo_vault
    raw = b"\xef\xbb\xbf" + NOTE.replace("\n", "\r\n").encode()
    (v / NOTE_ID).write_bytes(raw)
    src = ledger.current_entry(v, SOURCE_ID)
    ledger.append(v, [dict(src, status="renamed", renamed_to=NEW_ID),
                      dict(src, id=NEW_ID, status="processed", hash="deadbeef")])
    (v / SOURCE_ID).rename(v / NEW_ID)
    out = rr(v, "--repoint", SOURCE_ID, "--no-post")
    assert out.returncode == 0, out.stdout + out.stderr
    got = (v / NOTE_ID).read_bytes()
    want = raw.replace(b'status: "#current"', b'status: "#stale"').replace(b"[[sample-source]]", b"[[renamed-source]]")
    assert got == want


# ---- final review I1: a move across scope folders ----

ASSETS = "notes/30-39 Assets/Concepts"
PRIVATE = "notes/90 Private"
CROSS_CONFIG = """contract_version: "2026-12-01"
house_language: en
author: tester
scope:
  ignore:
    - notes/_inbox
  rules:
    - path: "notes/10-19 Practice"
      in_scope: true
      default: "#to-process"
    - path: "notes/30-39 Assets"
      in_scope: true
      default: "#to-process"
    - path: "notes/90 Private"
      in_scope: false
"""


def cross_vault(v):
    """The repo vault with a second in-scope folder, an out-of-scope one, and the citing note."""
    (v / "augment_wiki" / "config.yaml").write_text(CROSS_CONFIG, encoding="utf-8")
    (v / NOTE_ID).write_text(CITING_NOTE.replace(', "[[other-source]]"', "").replace(
        "- 2026-11-21, design: another decision. [[other-source]]\n", "").replace(
        "[[another-concept]]", "[[sample-concept]]").split("\n## See also")[0], encoding="utf-8")
    for d in (ASSETS, PRIVATE):
        (v / d).mkdir(parents=True, exist_ok=True)
        (v / d / ".keep.md").write_text("# Keep\n\nA placeholder outside the ledger.\n", encoding="utf-8")
    commit(v, "cross-scope layout")
    return v


def queue_text(v):
    p = v / "augment_wiki" / "verify-queue.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def test_cross_scope_git_move_recorded_as_rename(tmp_repo_vault):
    v = cross_vault(tmp_repo_vault)
    new = f"{ASSETS}/sample source moved.md"
    git(v, "mv", SOURCE_ID, new)
    commit(v, "move across scope folders")
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  RENAME  {SOURCE_ID} => {new}" in out, out
    assert "DELETED" not in out and "EXCEPTIONAL" not in out
    assert last(v, SOURCE_ID)["renamed_to"] == new and last(v, new)["status"] == "processed"
    text = (v / NOTE_ID).read_text(encoding="utf-8")
    assert 'sources: ["[[sample source moved]]"]' in text and "  Source: [[sample source moved]]" in text
    assert "small. [[sample source moved]]" in text
    assert last(v, NOTE_ID)["compiled_from"][0]["source"] == new
    assert "CONFORMANCE: clean" in out, out
    assert "Exceptional deletion" not in queue_text(v)


def test_cross_scope_without_git_evidence_not_recorded(tmp_repo_vault):
    v = cross_vault(tmp_repo_vault)
    new = f"{ASSETS}/sample-source.md"
    os.rename(v / SOURCE_ID, v / new)                  # moved, nothing committed: git shows no move
    before = hist_bytes(v)
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    assert "NOT RECORDED" in out and new in out and f"'{SOURCE_ID}' '=>' '{new}'" in out, out
    assert "DELETED" not in out and "EXCEPTIONAL" not in out
    assert hist_bytes(v) == before
    assert "Exceptional deletion" not in queue_text(v)


def test_cross_scope_into_out_of_scope_folder_not_recorded(tmp_repo_vault):
    v = cross_vault(tmp_repo_vault)
    new = f"{PRIVATE}/sample-source.md"
    git(v, "mv", SOURCE_ID, new)
    commit(v, "move out of scope")
    before = hist_bytes(v)
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    assert "NOT RECORDED" in out and "out of scope" in out and new in out, out
    assert "DELETED" not in out and "EXCEPTIONAL" not in out and "git restore" not in out
    assert hist_bytes(v) == before
    assert "Exceptional deletion" not in queue_text(v)


def test_cross_scope_several_matches_not_recorded(tmp_repo_vault):
    v = cross_vault(tmp_repo_vault)
    a, b = f"{ASSETS}/copy-a.md", f"{PRIVATE}/copy-b.md"
    for p in (a, b):
        (v / p).write_text(REPO_SOURCE_TEXT, encoding="utf-8")
    (v / SOURCE_ID).unlink()
    commit(v, "copies elsewhere")
    before = hist_bytes(v)
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    assert "NOT RECORDED" in out and a in out and b in out, out
    assert "DELETED" not in out and "EXCEPTIONAL" not in out
    assert hist_bytes(v) == before


def test_deletion_still_recorded_with_no_vault_wide_match(tmp_repo_vault):
    v = cross_vault(tmp_repo_vault)
    git(v, "rm", "-q", SOURCE_ID)
    commit(v, "delete")
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  DELETED  {SOURCE_ID}" in out


# ---- final review I2: printed recovery and reversal commands never stage ----

def closing_vault(v):
    """The repo vault with a conformance-clean citing note that also cites `other source.md`."""
    other = f"{FOLDER}/other source.md"
    (v / NOTE_ID).write_text(CITING_NOTE.replace("[[another-concept]]", "[[sample-concept]]")
                             .replace("[[other-source]]", "[[other source]]").split("\n## See also")[0],
                             encoding="utf-8")
    add_sources(v, {other: "# Other\n\nInvented other text.\n"}, cited_by=[NOTE_ID])
    note = ledger.current_entry(str(v), NOTE_ID)
    cf = note["compiled_from"] + [{"source": other, "hash": last(v, other)["hash"]}]
    ledger.append(str(v), [ledger.wiki_entry(str(v), NOTE_ID, "cites the other source", compiled_from=cf)])
    subprocess.run([sys.executable, str(SCRIPTS / "compact_index.py"), str(v)], check=True,
                   capture_output=True)
    commit(v, "seed")
    return other


def staged(v):
    return git(v, "diff", "--cached", "--name-only").split()


def shell(v, cmd):
    r = subprocess.run(cmd, shell=True, cwd=str(v), capture_output=True, text=True)
    assert r.returncode == 0, (cmd, r.stdout, r.stderr)
    return r.stdout


def close_local(v):
    r = subprocess.run([sys.executable, str(SCRIPTS / "verify_close.py"), str(v), "--summary", "undo",
                        "--no-push"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def head_files(v):
    return set(git(v, "ls-tree", "-r", "--name-only", "-z", "HEAD").split("\0"))


def test_undo_commands_never_stage_and_close_commits_them(tmp_repo_vault):
    v = tmp_repo_vault
    other = closing_vault(v)
    move(v)
    git(v, "rm", "-q", other)
    commit(v, "rename one, delete the other")
    ok(v, "--from-detect", "--auto", "--run", RUN)
    commit(v, "nightly record")
    out = undo(v)
    cmds = [l.strip() for l in out.splitlines() if l.startswith("  ")]
    assert not any(c.startswith(("git mv", "git checkout", "git rm", "git add")) for c in cmds), cmds
    assert f"  mv '{NEW_ID}' '{SOURCE_ID}'" in out.splitlines()
    assert any(c.startswith("git restore --source=") and "--worktree" in c for c in cmds), cmds
    for c in cmds:
        shell(v, c)
        assert staged(v) == [], c
    close_local(v)
    files = head_files(v)
    assert SOURCE_ID in files and other in files and NEW_ID not in files
    assert git(v, "status", "--porcelain") == ""


def test_signal_restore_line_never_stages_and_close_commits_it(tmp_repo_vault):
    v = tmp_repo_vault
    closing_vault(v)
    git(v, "rm", "-q", SOURCE_ID)
    commit(v, "delete a cited source")
    sha = git(v, "log", "-1", "--format=%h").strip()
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    line = next(l for l in out.splitlines() if l.strip().startswith("restore: "))
    assert line.strip() == f"restore: git restore --source={sha}^ --worktree -- '{SOURCE_ID}'"
    assert f"git restore --source={sha}^ --worktree -- '{SOURCE_ID}'" in queue_text(v)
    commit(v, "nightly record")
    shell(v, line.strip()[len("restore: "):])
    assert staged(v) == []
    ok(v, "--restore", SOURCE_ID)
    close_local(v)
    assert SOURCE_ID in head_files(v)
    assert git(v, "status", "--porcelain") == ""


def test_undo_of_a_restore_never_stages_and_close_commits_the_deletion(tmp_repo_vault):
    v = tmp_repo_vault
    other = closing_vault(v)
    git(v, "rm", "-q", other)
    commit(v, "delete")
    ok(v, "--deleted", other)
    commit(v, "recorded")
    git(v, "checkout", "HEAD~2", "--", other)
    git(v, "reset", "-q")                                  # back on disk, unstaged
    ok(v, "--restore", other, "--auto", "--run", RUN)
    commit(v, "restored by a run")
    out = undo(v)
    cmds = [l.strip() for l in out.splitlines() if l.startswith("  ")]
    assert cmds[0] == f"rm '{other}'", cmds
    for c in cmds:
        shell(v, c)
        assert staged(v) == [], c
    close_local(v)
    assert other not in head_files(v)
    assert git(v, "status", "--porcelain") == ""


# ---- final review I3: names stored in NFD on disk ----

def nfd(s):
    return unicodedata.normalize("NFD", s)


def conformance_out(v):
    r = subprocess.run([sys.executable, str(SCRIPTS / "conformance.py"), str(v)], capture_output=True, text=True)
    return r.stdout + r.stderr


def nfd_vault(v):
    """A source synced from macOS: its id NFC, its name on disk and in git NFD, cited by the note."""
    sid = f"{FOLDER}/Métré.md"
    closing_vault(v)
    add_sources(v, {sid: "# M\n\n" + "".join(f"Invented quantity line {n}.\n" for n in range(1, 8))},
                cited_by=[NOTE_ID])
    os.rename(v / sid, v / nfd(sid))
    note = ledger.current_entry(str(v), NOTE_ID)
    cf = note["compiled_from"] + [{"source": sid, "hash": last(v, sid)["hash"]}]
    ledger.append(str(v), [ledger.wiki_entry(str(v), NOTE_ID, "cites the NFD source", compiled_from=cf)])
    p = v / NOTE_ID
    p.write_text(p.read_text(encoding="utf-8")
                 .replace('"[[other source]]"]', '"[[other source]]", "[[Métré]]"]')
                 .replace("  Source: [[sample-source]]", "  Source: [[sample-source]]\n- related [[sample-concept]]\n"
                          "  Why: quantities.\n  Source: [[Métré]]")
                 + "- 2026-11-22, design: measured. [[Métré]]\n", encoding="utf-8")
    subprocess.run([sys.executable, str(SCRIPTS / "compact_index.py"), str(v)], check=True, capture_output=True)
    commit(v, "an NFD source")
    assert "CONFORMANCE: clean" in conformance_out(v), conformance_out(v)
    return sid


def test_nfd_basename_rename_conformance_clean_and_undo_works(tmp_repo_vault):
    v = tmp_repo_vault
    sid = nfd_vault(v)
    new = f"{FOLDER}/Métré 2026.md"
    git(v, "mv", nfd(sid), nfd(new))
    commit(v, "rename on the Mac")
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  RENAME  {sid} => {new}" in out, out
    text = (v / NOTE_ID).read_text(encoding="utf-8")
    assert text.count("[[Métré 2026]]") == 3 and "[[Métré]]" not in text
    assert "CONFORMANCE: clean" in out, out
    commit(v, "nightly record")
    undone = undo(v)
    cmds = [l.strip() for l in undone.splitlines() if l.startswith("  ")]
    assert f"mv {shlex_q(nfd(new))} {shlex_q(sid)}" in cmds, cmds
    for c in cmds:
        shell(v, c)
        assert staged(v) == [], c
    assert "[[Métré]]" in (v / NOTE_ID).read_text(encoding="utf-8")
    assert "CONFORMANCE: clean" in conformance_out(v), conformance_out(v)
    close_local(v)
    assert git(v, "status", "--porcelain") == ""


def test_nfd_deletion_restore_line_names_the_stored_path(tmp_repo_vault):
    v = tmp_repo_vault
    sid = nfd_vault(v)
    git(v, "rm", "-q", nfd(sid))
    commit(v, "delete on the Mac")
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    line = next(l.strip() for l in out.splitlines() if l.strip().startswith("restore: "))
    assert nfd(sid) in line, line
    commit(v, "nightly record")
    shell(v, line[len("restore: "):])
    assert staged(v) == []
    ok(v, "--restore", sid)
    close_local(v)
    assert git(v, "status", "--porcelain") == ""


def shlex_q(s):
    import shlex
    return shlex.quote(s)


def test_nfd_processed_source_not_listed_as_backlog(tmp_repo_vault):
    v = tmp_repo_vault
    sid = nfd_vault(v)
    r = subprocess.run([sys.executable, str(SCRIPTS / "gen_verify_queue.py"), str(v)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    backlog = queue_text(v).split("## Declared-folder backlog (generated)")[1].split("\n## ")[0]
    assert "Métré" not in unicodedata.normalize("NFC", backlog), backlog


# ---- final review minors ----

def test_set_status_bytes_edge_cases():
    sb = record_rename.set_status_bytes
    assert sb(b"---\ntype: x\nstatus:\nsources: []\n---\nbody\n", "#stale") == \
        b'---\ntype: x\nstatus: "#stale"\nsources: []\n---\nbody\n'           # an empty value keeps its newline
    assert sb(b"---\nstatus: #current\n---\nbody\n", "#stale") == b'---\nstatus: "#stale"\n---\nbody\n'
    assert sb(b"---\ntype:\n  - concept\nkind: y\nsources: []\n---\nb\n", "#stale") == \
        b'---\ntype:\n  - concept\nkind: y\nstatus: "#stale"\nsources: []\n---\nb\n'
    assert sb(b"---\nkind:\n  - y\n  - z\nsources: []\n---\nb\n", "#stale") == \
        b'---\nkind:\n  - y\n  - z\nstatus: "#stale"\nsources: []\n---\nb\n'
    latin = b'---\nstatus: "#current"\ntitle: caf\xe9\n---\nbody \xe9\n'
    assert sb(latin, "#stale") == latin.replace(b'"#current"', b'"#stale"')   # not UTF-8: still written


def test_rename_of_a_deleted_excluded_source_stays_excluded(tmp_repo_vault):
    ex, moved = f"{FOLDER}/private.md", f"{FOLDER}/2026/private.md"
    add_excluded(tmp_repo_vault, ex, "# Private\n\nInvented private text.\n")
    commit(tmp_repo_vault, "excluded")
    git(tmp_repo_vault, "rm", "-q", ex)
    commit(tmp_repo_vault, "delete")
    ok(tmp_repo_vault, "--deleted", ex)
    (tmp_repo_vault / FOLDER / "2026").mkdir(parents=True)
    (tmp_repo_vault / moved).write_text("# Private\n\nInvented private text.\n", encoding="utf-8")
    out = ok(tmp_repo_vault, ex, "=>", moved)
    assert "RECORDED" in out, out
    new = last(tmp_repo_vault, moved)
    assert new["status"] == "excluded" and "processed" not in new and ledger.validate(new) == []


def test_from_detect_quiet_night_says_nothing_to_record(tmp_repo_vault):
    out = ok(tmp_repo_vault, "--from-detect", "--auto", "--run", RUN)
    assert out.strip() == "nothing to record: no source renamed, deleted or back on disk", out


def test_empty_body_deletion_recorded_with_empty_files_elsewhere(tmp_repo_vault):
    from test_detect_changes import empty_vault
    v = empty_vault(tmp_repo_vault)
    git(v, "rm", "-q", SOURCE_ID)
    commit(v, "delete empty-body source")
    out = ok(v, "--from-detect", "--auto", "--run", RUN)
    assert f"RECORDED  DELETED  {SOURCE_ID}" in out, out
    assert "NOT RECORDED" not in out
