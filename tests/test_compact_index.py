"""compact_index.py: torn lines named, legacy refusals reported, pending merged once."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "compact_index.py"
LEGACY = ROOT / "tests" / "fixtures" / "ledger" / "legacy.jsonl"


def run(vault):
    return subprocess.run([sys.executable, str(SCRIPT), str(vault)], capture_output=True, text=True)


def hist(vault):
    return vault / "augment_wiki" / "history.jsonl"


def index_ids(vault):
    return [json.loads(l)["id"] for l in (vault / "augment_wiki" / "index.jsonl").read_text().splitlines() if l.strip()]


def test_legacy_fixture_compacts(tmp_vault):
    shutil.copy(LEGACY, hist(tmp_vault))
    r = run(tmp_vault)
    assert r.returncode == 0, r.stderr
    last = {}
    for l in LEGACY.read_text().splitlines():
        if l.strip():
            d = json.loads(l)
            last[d["id"]] = d
    expected = {i for i, d in last.items() if not str(d.get("kind", "")).endswith("_run") and d.get("retired") is not True}
    ids = index_ids(tmp_vault)
    assert set(ids) == expected and len(ids) == len(expected)
    assert "LEGACY-REFUSED" not in r.stdout


def test_torn_line_named(tmp_vault):
    with open(hist(tmp_vault), "a") as f:
        f.write('{"id": "x", ')
    r = run(tmp_vault)
    assert r.returncode != 0
    assert "history.jsonl:3" in r.stderr


def test_blank_lines_are_not_torn(tmp_vault):
    with open(hist(tmp_vault), "a") as f:
        f.write("\n\n")
    assert run(tmp_vault).returncode == 0


def test_legacy_refused_reported(tmp_vault):
    with open(hist(tmp_vault), "a") as f:
        f.write('{"kind": "note"}\n[1, 2]\n{"id": "", "kind": "note"}\n{"id": 7}\n')
    r = run(tmp_vault)
    assert r.returncode == 0, r.stderr
    out = r.stdout.splitlines()
    for n in (3, 4, 5, 6):
        assert any(l.startswith(f"LEGACY-REFUSED {n} ") for l in out), r.stdout
    assert len(index_ids(tmp_vault)) == 2


def test_object_with_id_compacted_even_if_odd(tmp_vault):
    with open(hist(tmp_vault), "a") as f:
        f.write('{"id": "odd-thing", "whatever": [1]}\n')
    assert run(tmp_vault).returncode == 0
    assert "odd-thing" in index_ids(tmp_vault)


def _park(vault, name, entry):
    p = vault / "augment_wiki" / "history.pending"
    p.mkdir(exist_ok=True)
    (p / name).write_text(json.dumps(entry) + "\n", encoding="utf-8")


def test_pending_merged_once(tmp_vault):
    entry = {"id": "notes/10-19 Practice/new.md", "kind": "note", "hash": "12345678", "status": "processed",
             "processed": "2026-12-01", "produced": []}
    _park(tmp_vault, "20261201T000000-a.jsonl", entry)
    assert run(tmp_vault).returncode == 0
    n = len(hist(tmp_vault).read_text().splitlines())
    assert not (tmp_vault / "augment_wiki" / "history.pending").exists()
    _park(tmp_vault, "20261201T000000-a.jsonl", entry)      # a sync restores the same file
    assert run(tmp_vault).returncode == 0
    assert len(hist(tmp_vault).read_text().splitlines()) == n
    assert not (tmp_vault / "augment_wiki" / "history.pending").exists()


def test_distinct_pending_file_still_merged(tmp_vault):
    _park(tmp_vault, "20261201T000000-a.jsonl", {"id": "p1", "kind": "note"})
    run(tmp_vault)
    n = len(hist(tmp_vault).read_text().splitlines())
    _park(tmp_vault, "20261201T000001-b.jsonl", {"id": "p2", "kind": "note"})
    run(tmp_vault)
    assert len(hist(tmp_vault).read_text().splitlines()) == n + 1


@pytest.mark.skipif(not os.environ.get("AUGMENT_TEST_LEDGER"), reason="AUGMENT_TEST_LEDGER not set")
def test_real_ledger_replay(tmp_vault):
    shutil.copy(os.environ["AUGMENT_TEST_LEDGER"], hist(tmp_vault))
    r = run(tmp_vault)
    assert r.returncode == 0, r.stderr


def test_promotion_lines_are_not_projected(tmp_vault):
    promo = {"id": "promotion:aa_memory/a.md#k", "kind": "promotion", "item": "augment_wiki/concept/a.md",
             "aa_path": "aa_memory/a.md", "item_hash": "0a1b2c3d", "state": "queued", "date": "2026-12-03"}
    with open(hist(tmp_vault), "a") as f:
        f.write(json.dumps(promo) + "\n")
    r = run(tmp_vault)
    assert r.returncode == 0, r.stderr
    assert promo["id"] not in index_ids(tmp_vault)
    assert "promotion" in r.stdout


def test_docstring_names_the_phase_the_conductor_runs_it_in():
    """Compact is dream phase 4c (skills/dream/references/phase-4c-compact.md), not phase 7 (regenerate)."""
    doc = SCRIPT.read_text(encoding="utf-8").split('"""')[1]
    assert "DREAM phase 4c" in doc and "phase 7" not in doc
    assert (ROOT / "skills" / "dream" / "references" / "phase-4c-compact.md").exists()
