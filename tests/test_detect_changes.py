"""detect_changes: old-first text layout, --json objects, reappeared paths, the shallow notice."""
import json
import os
import subprocess
import sys
import unicodedata

from conftest import (NOTE_ID, REPO_SOURCE_TEXT, SCRIPTS, SOURCE_ID, commit, git,
                      write_jsonl)
from hash_source import content_hash

NEW_ID = "notes/10-19 Practice/renamed-source.md"


def detect(vault, *args):
    out = subprocess.run([sys.executable, str(SCRIPTS / "detect_changes.py"), str(vault), *args],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout


def objects(vault):
    return [json.loads(l) for l in detect(vault, "--json").splitlines() if l.strip()]


def append_index(vault, *entries):
    for name in ("history.jsonl", "index.jsonl"):
        p = vault / "augment_wiki" / name
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        ids = {e["id"] for e in entries}
        write_jsonl(p, [r for r in rows if r["id"] not in ids] + list(entries))


def source(vault, sid):
    rows = [json.loads(l) for l in (vault / "augment_wiki" / "index.jsonl").read_text(
        encoding="utf-8").splitlines() if l.strip()]
    return next(r for r in rows if r["id"] == sid)


def test_detect_text_old_first(tmp_repo_vault):
    git(tmp_repo_vault, "mv", SOURCE_ID, NEW_ID)
    commit(tmp_repo_vault, "rename")
    out = detect(tmp_repo_vault)
    assert f"RENAME  {SOURCE_ID} => {NEW_ID}" in out.splitlines()
    assert "LIKELY" not in out and "MISSING" not in out


def test_detect_json_fields(tmp_repo_vault):
    git(tmp_repo_vault, "mv", SOURCE_ID, NEW_ID)
    commit(tmp_repo_vault, "rename")
    objs = objects(tmp_repo_vault)
    assert objs == [{"type": "rename", "old": SOURCE_ID, "new": NEW_ID, "edited": False,
                     "git": True, "candidates": [NEW_ID], "cross": False, "in_scope": True}]


def test_detect_rename_uncommitted_has_no_git_evidence(tmp_repo_vault):
    os.rename(tmp_repo_vault / SOURCE_ID, tmp_repo_vault / NEW_ID)
    (o,) = objects(tmp_repo_vault)
    assert (o["type"], o["edited"], o["git"]) == ("rename", False, False)


def test_detect_drift_text_and_json(tmp_repo_vault):
    p = tmp_repo_vault / SOURCE_ID
    old = content_hash(str(p))
    p.write_text(REPO_SOURCE_TEXT + "A new invented line.\n", encoding="utf-8")
    new = content_hash(str(p))
    assert f"DRIFT  {SOURCE_ID}  {old} => {new}" in detect(tmp_repo_vault).splitlines()
    assert objects(tmp_repo_vault) == [{"type": "drift", "id": SOURCE_ID, "old": old, "new": new,
                                        "produced": [NOTE_ID]}]


def test_detect_edited_rename(tmp_repo_vault):
    text = REPO_SOURCE_TEXT.replace("line 3 ", "line three ").replace("line 7 ", "line seven ")
    git(tmp_repo_vault, "mv", SOURCE_ID, NEW_ID)
    (tmp_repo_vault / NEW_ID).write_text(text, encoding="utf-8")
    commit(tmp_repo_vault, "rename and edit")
    assert f"RENAME (edited)  {SOURCE_ID} => {NEW_ID}" in detect(tmp_repo_vault).splitlines()
    (o,) = objects(tmp_repo_vault)
    assert (o["type"], o["edited"], o["git"], o["candidates"]) == ("rename", True, True, [NEW_ID])


def test_detect_ambiguous_lists_all_candidates(tmp_repo_vault):
    a, b = "notes/10-19 Practice/copy-a.md", "notes/10-19 Practice/copy-b.md"
    for p in (a, b):
        (tmp_repo_vault / p).write_text(REPO_SOURCE_TEXT, encoding="utf-8")
    (tmp_repo_vault / SOURCE_ID).unlink()
    commit(tmp_repo_vault, "split")
    assert f"MISSING  {SOURCE_ID}  candidates=2" in detect(tmp_repo_vault).splitlines()
    (o,) = objects(tmp_repo_vault)
    assert o["type"] == "missing" and o["candidates"] == [a, b] and o["new"] is None


def test_detect_deleted_has_no_candidate(tmp_repo_vault):
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    assert f"MISSING  {SOURCE_ID}  candidates=0" in detect(tmp_repo_vault).splitlines()
    (o,) = objects(tmp_repo_vault)
    assert o == {"type": "missing", "old": SOURCE_ID, "new": None, "edited": False, "git": False,
                 "candidates": [], "checked": True, "cross": False}


def test_detect_reappeared(tmp_repo_vault):
    e = dict(source(tmp_repo_vault, SOURCE_ID), status="deleted", deleted="2026-12-01")
    append_index(tmp_repo_vault, e)
    out = detect(tmp_repo_vault)
    assert f"REAPPEARED  {SOURCE_ID}" in out.splitlines()
    (o,) = [o for o in objects(tmp_repo_vault) if o["type"] == "reappeared"]
    assert (o["old"], o["status"], o["new"], o["candidates"]) == (SOURCE_ID, "deleted", None, [])


def test_detect_shallow_notice(tmp_repo_vault, tmp_path):
    text = REPO_SOURCE_TEXT.replace("line 3 ", "line three ").replace("line 7 ", "line seven ")
    git(tmp_repo_vault, "mv", SOURCE_ID, NEW_ID)
    (tmp_repo_vault / NEW_ID).write_text(text, encoding="utf-8")
    commit(tmp_repo_vault, "rename and edit")
    clone = tmp_path / "shallow"
    git(tmp_path, "clone", "-q", "--depth", "1", f"file://{tmp_repo_vault}", str(clone))
    out = detect(clone).splitlines()
    assert any(l.startswith("NOTICE  ") and "edited-rename check is unavailable" in l for l in out), out
    (missing,) = [o for o in objects(clone) if o["type"] == "missing"]
    assert missing["checked"] is False


def test_nfd_same_path_is_not_missing(tmp_repo_vault):
    nfc = "notes/10-19 Practice/Métré.md"
    os.rename(tmp_repo_vault / SOURCE_ID, tmp_repo_vault / unicodedata.normalize("NFD", nfc))
    e = dict(source(tmp_repo_vault, SOURCE_ID), id=nfc)
    append_index(tmp_repo_vault, e)
    rows = [json.loads(l) for l in (tmp_repo_vault / "augment_wiki" / "index.jsonl").read_text(
        encoding="utf-8").splitlines()]
    write_jsonl(tmp_repo_vault / "augment_wiki" / "index.jsonl", [r for r in rows if r["id"] != SOURCE_ID])
    out = detect(tmp_repo_vault)
    assert "MISSING" not in out and "RENAME" not in out and "DRIFT" not in out, out


def test_likely_rename_returns_all_candidates(tmp_repo_vault):
    import detect_changes
    a, b = "notes/10-19 Practice/copy-a.md", "notes/10-19 Practice/copy-b.md"
    for p in (a, b):
        (tmp_repo_vault / p).write_text(REPO_SOURCE_TEXT, encoding="utf-8")
    (tmp_repo_vault / SOURCE_ID).unlink()
    h = source(tmp_repo_vault, SOURCE_ID)["hash"]
    cfg = {"scope": {"rules": [{"path": "notes/10-19 Practice"}]}}
    assert detect_changes.likely_rename(SOURCE_ID, h, str(tmp_repo_vault), cfg, {SOURCE_ID}) == [a, b]
    (tmp_repo_vault / b).unlink()
    assert detect_changes.likely_rename(SOURCE_ID, h, str(tmp_repo_vault), cfg, {SOURCE_ID}) == [a]


def test_json_cross_scope_candidate(tmp_repo_vault):
    from test_record_rename import ASSETS, cross_vault
    v = cross_vault(tmp_repo_vault)
    new = f"{ASSETS}/sample-source.md"
    git(v, "mv", SOURCE_ID, new)
    commit(v, "move across scope folders")
    objs = [json.loads(l) for l in detect(v, "--json").splitlines()]
    r = [o for o in objs if o.get("old") == SOURCE_ID][0]
    assert (r["type"], r["new"], r["cross"], r["git"], r["in_scope"]) == ("rename", new, True, True, True)
    assert f"RENAME (moved out of its scope path)  {SOURCE_ID} => {new}" in detect(v).splitlines()


EMPTY_BODY = "---\ntitle: Placeholder\n---\n"
SKILLS = "augment_skills/_plugins/demo/evals/graders"


def empty_vault(v):
    """The repo vault whose one source has an empty body, with empty-body files elsewhere:
    in the scope folder, in another folder, and under a declared skills root."""
    from hash_source import content_hash_bytes
    h = content_hash_bytes(b"")
    cfg = v / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "skills:\n  root: augment_skills\n",
                   encoding="utf-8")
    (v / SOURCE_ID).write_text(EMPTY_BODY, encoding="utf-8")
    append_index(v, dict(source(v, SOURCE_ID), hash=h))
    for d in ("notes/10-19 Practice/other-a.md", "notes/20-29 Else/other-b.md",
              f"{SKILLS}/g1.md", f"{SKILLS}/g2.md"):
        (v / d).parent.mkdir(parents=True, exist_ok=True)
        (v / d).write_text(EMPTY_BODY, encoding="utf-8")
    commit(v, "empty-body layout")
    return v


def test_empty_body_deletion_is_a_deletion_not_ambiguous(tmp_repo_vault):
    v = empty_vault(tmp_repo_vault)
    git(v, "rm", "-q", SOURCE_ID)
    commit(v, "delete empty-body source")
    (o,) = objects(v)
    assert (o["type"], o["candidates"], o["cross"]) == ("missing", [], False)
    assert f"MISSING  {SOURCE_ID}  candidates=0" in detect(v).splitlines()


def test_empty_body_new_file_in_same_commit_is_not_a_rename(tmp_repo_vault):
    v = empty_vault(tmp_repo_vault)
    git(v, "rm", "-q", SOURCE_ID)
    (v / "notes/10-19 Practice/tiny-new.md").write_text(EMPTY_BODY, encoding="utf-8")
    commit(v, "delete and add a frontmatter-only file")
    (o,) = objects(v)
    assert o["type"] == "missing" and o["candidates"] == []


def test_skills_root_exact_match_is_never_a_candidate(tmp_repo_vault):
    v = tmp_repo_vault
    cfg = v / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "skills:\n  root: augment_skills\n",
                   encoding="utf-8")
    twin = v / "augment_skills" / "demo" / "twin.md"
    twin.parent.mkdir(parents=True)
    twin.write_text(REPO_SOURCE_TEXT, encoding="utf-8")
    git(v, "rm", "-q", SOURCE_ID)
    commit(v, "delete, with a same-body file under the skills root")
    (o,) = objects(v)
    assert o["type"] == "missing" and o["candidates"] == []


def test_vault_candidates_without_a_skills_root_still_searches_everywhere(tmp_repo_vault):
    v = tmp_repo_vault
    twin = v / "augment_skills" / "demo" / "twin.md"
    twin.parent.mkdir(parents=True)
    twin.write_text(REPO_SOURCE_TEXT, encoding="utf-8")
    git(v, "rm", "-q", SOURCE_ID)
    commit(v, "no skills root declared")
    (o,) = objects(v)
    assert o["candidates"] == ["augment_skills/demo/twin.md"]
