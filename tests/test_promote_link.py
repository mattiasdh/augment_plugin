"""promote_link.py: proposals linking aa cards to vault items; writes nothing."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import promote_record
import promote_link as pl

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "promote_link.py"


def put(root, rel, fm, body="Body text.\n"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = ["---"] + [f"{k}: {v}" for k, v in fm.items()] + ["---", body]
    p.write_text("\n".join(lines), encoding="utf-8")


def snapshot(*roots):
    return {str(p): p.read_bytes() for r in roots for p in sorted(r.rglob("*")) if p.is_file()}


@pytest.fixture
def world(tmp_vault, tmp_path):
    v = tmp_vault
    put(v, "augment_wiki/concept/span-tables.md", {"keywords": "[span, timber, joist]", "aliases": "[Joist spans]"},
        "# Timber span tables\n\nText.\n")
    put(v, "augment_wiki/concept/fire-doors.md", {"keywords": "[fire, door, rating]"},
        "# Fire door ratings\n\nText.\n")
    put(v, "augment_memory/card/convention/numbers.md",
        {"type": "convention", "title": "Office number format", "summary": "Write 1.000 and 2,5",
         "keywords": "[number, format, decimal]", "status": "active"})
    aa = tmp_path / "aa"
    # basis names a vault note
    put(aa, "aa_memory/structure/spans.md",
        {"title": "Joist limits", "summary": "limits", "keywords": "[x]",
         "basis": '"aa+ vault note \\"Timber span tables\\", 2026-11-24"'})
    # basis names memory cards
    put(aa, "aa_memory/conventions/numbers.md",
        {"title": "Numbers", "summary": "s", "keywords": "[k]",
         "basis": "aa+ vault memory cards on number format, 2026-11-24"})
    # overlap only
    put(aa, "aa_memory/safety/doors.md",
        {"title": "Fire door rating", "summary": "rating of a fire door", "keywords": "[fire, door]",
         "basis": "office practice, 2026-01-02"})
    # prose, INDEX, document folder, origin
    put(aa, "aa_memory/writing/prose-style.md",
        {"title": "Fire door rating prose", "summary": "fire door rating", "keywords": "[fire, door]"})
    put(aa, "aa_memory/safety/INDEX.md", {"title": "Fire door rating index", "summary": "fire door"})
    put(aa, "aa_memory/docs/INDEX.md", {"title": "A document", "source": "x.pdf"})
    put(aa, "aa_memory/docs/part.md", {"title": "Fire door rating part", "summary": "fire door rating",
                                         "keywords": "[fire, door]"})
    put(aa, "aa_memory/safety/origin.md",
        {"title": "Fire door rating", "summary": "fire door rating", "keywords": "[fire, door]",
         "origin": "augment x @ 0a1b2c3d"})
    return tmp_vault, aa


def test_basis_matches_rank_first(world):
    v, aa = world
    out = pl.propose_links(str(v), str(aa))
    assert out[0]["aa_path"] == "aa_memory/structure/spans.md"
    assert out[0]["item"] == "augment_wiki/concept/span-tables.md"
    assert out[1]["aa_path"] == "aa_memory/conventions/numbers.md"
    assert out[1]["item"] == "augment_memory/card/convention/numbers.md"
    assert set(out[0]) == {"aa_path", "item", "reason", "score"}
    overlap = [o for o in out if o["aa_path"] == "aa_memory/safety/doors.md"]
    assert overlap and overlap[0]["item"] == "augment_wiki/concept/fire-doors.md"
    assert out.index(overlap[0]) > 1


def test_skips_prose_index_document_and_origin(world):
    v, aa = world
    paths = {o["aa_path"] for o in pl.propose_links(str(v), str(aa))}
    assert paths == {"aa_memory/structure/spans.md", "aa_memory/conventions/numbers.md",
                     "aa_memory/safety/doors.md"}


def test_card_with_promotion_record_skipped(world):
    v, aa = world
    promote_record.record(str(v), "decline", "augment_wiki/concept/fire-doors.md",
                          "aa_memory/safety/doors.md", item_hash="0a1b2c3d", date="2026-12-01")
    paths = {o["aa_path"] for o in pl.propose_links(str(v), str(aa))}
    assert "aa_memory/safety/doors.md" not in paths


def test_no_pair_twice_and_at_most_three_per_card(world):
    v, aa = world
    for i in range(5):
        put(v, f"augment_wiki/concept/door-{i}.md", {"keywords": "[fire, door, rating]"},
            f"# Fire door rating {i}\n\nText.\n")
    out = pl.propose_links(str(v), str(aa))
    pairs = [(o["aa_path"], o["item"]) for o in out]
    assert len(pairs) == len(set(pairs))
    per = {}
    for a, _ in pairs:
        per[a] = per.get(a, 0) + 1
    assert max(per.values()) <= 3


def test_writes_nothing(world):
    v, aa = world
    before = snapshot(v, aa)
    pl.propose_links(str(v), str(aa))
    assert snapshot(v, aa) == before


def test_cli_json_and_text(world):
    v, aa = world
    r = subprocess.run([sys.executable, str(SCRIPT), str(v), "--aa", str(aa), "--json"],
                       capture_output=True, text=True)
    assert r.returncode == 0
    data = json.loads(r.stdout)
    assert data[0]["aa_path"] == "aa_memory/structure/spans.md"
    r = subprocess.run([sys.executable, str(SCRIPT), str(v), "--aa", str(aa)], capture_output=True, text=True)
    assert r.returncode == 0 and "spans.md" in r.stdout
    r = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "promote_link" in r.stdout


def test_card_with_origin_but_no_record_is_paired_with_its_origin_only(world):
    v, aa = world
    put(aa, "aa_memory/safety/orphan.md",
        {"title": "Fire door rating", "summary": "fire door rating", "keywords": "[fire, door]",
         "origin": "augment augment_wiki/concept/fire-doors.md @ 0a1b2c3d"})
    out = [o for o in pl.propose_links(str(v), str(aa)) if o["aa_path"] == "aa_memory/safety/orphan.md"]
    assert [o["item"] for o in out] == ["augment_wiki/concept/fire-doors.md"]
    assert "origin" in out[0]["reason"]


def test_decision_card_origin_names_its_decision_key(world):
    v, aa = world
    put(v, "augment_wiki/entity/p1.md", {"type": '"[[entity]]"'},
        "# P1\n\n## Decisions\n- 2026-10-27, tooling: the export is limited to the envelope. [[2026-10-27 Meeting]]\n")
    import promote_hash
    key = promote_hash.decision_lines(str(v / "augment_wiki/entity/p1.md"))[0]["key"]
    put(aa, "aa_memory/10_projects/P1_X/decisions/2026-10-27_export.md",
        {"title": "P1 export", "summary": "s", "keywords": "[k]",
         "origin": f"augment augment_wiki/entity/p1.md @ {key.rsplit('|', 1)[1]}"})
    out = [o for o in pl.propose_links(str(v), str(aa)) if "/decisions/" in o["aa_path"]]
    assert out and out[0]["key"] == key
