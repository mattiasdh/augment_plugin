"""Conformance fails on a wiki note citing a retired (renamed or deleted) source."""
import json
import subprocess
import sys
from pathlib import Path

from conftest import NOTE_ID, SOURCE_ID, SCRIPTS, write_jsonl

CONF = str(SCRIPTS / "conformance.py")


def run(vault):
    r = subprocess.run([sys.executable, CONF, str(vault)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def retire(vault, status, keep=False, **extra):
    wiki = vault / "augment_wiki"
    rows = [json.loads(l) for l in (wiki / "index.jsonl").read_text().splitlines() if l.strip()]
    for r in rows:
        if r["id"] == SOURCE_ID:
            r["status"] = status
            r.update(extra)
        if r["id"] == NOTE_ID and keep:
            r["keep_citation"] = [SOURCE_ID]
    write_jsonl(wiki / "index.jsonl", rows)
    (vault / SOURCE_ID).unlink()


def test_clean_baseline(tmp_vault):
    code, out = run(tmp_vault)
    assert "retired" not in out


def test_renamed_citation_is_defect(tmp_vault):
    retire(tmp_vault, "renamed", renamed_to="notes/10-19 Practice/new-name.md")
    code, out = run(tmp_vault)
    assert code == 1
    line = [l for l in out.splitlines() if "renamed" in l and NOTE_ID in l]
    assert len(line) == 1 and SOURCE_ID in line[0] and "record_rename.py" in line[0]
    assert "not a source file" not in out


def test_deleted_without_keep_is_defect(tmp_vault):
    retire(tmp_vault, "deleted")
    code, out = run(tmp_vault)
    assert code == 1
    line = [l for l in out.splitlines() if "deleted" in l and NOTE_ID in l]
    assert len(line) == 1 and "--deleted" in line[0] and "--keep|--rebuild|--supersede" in line[0]
    assert "not a source file" not in out


def test_deleted_with_keep_is_clean(tmp_vault):
    retire(tmp_vault, "deleted", keep=True)
    code, out = run(tmp_vault)
    # the fixture's own unrelated dangling link is the only defect left
    assert "retired source" not in out and "not a source file" not in out and "diverges" not in out


def test_status_advisory_names_fix(tmp_vault):
    code, out = run(tmp_vault)
    adv = [l for l in out.splitlines() if "source's augment: does not" in l]
    assert adv and all(l.endswith("fix: sync_source_state.py") for l in adv)
