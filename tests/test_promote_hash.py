"""promote_hash.py: hashes of the promoted substance, unmoved by the night's own rewrites."""
import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

import promote_hash as ph

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "promote_hash.py"

CONCEPT = """---
augment: "#processed #linked"
created: 2026-11-01 10:00
updated: 2026-11-01 10:00
---
# Wall build-up holds at 2,5 m² per bay

The span table allows 1.000 mm centres for the sample panel.

## Links
- [[other-note]]
"""

ENTITY = """---
augment: "#processed"
---
# Sample project

A synthetic project of 1.000 m².

## Role in the archive
Holds the fixture.

## Links
- [[a]]

## Decisions
- 2026-11-24, design: Panels stay at 2,5 m² per bay. [[meeting-2026-11-24]]
- 2026-11-30, cost: Budget fixed at 1.000 EUR. [[mail-2026-11-30]]
"""

CARD = """---
type: tool
title: "Sample tool quirk"
summary: "One line that stands alone."
status: active
seen: 1
created: 2026-09-27 14:02
updated: 2026-09-27 14:02
by: augment/claude-code
---
The body states the mechanism.
"""


def w(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8", newline="")
    return str(p)


def test_concept_ignores_links_and_frontmatter(tmp_path):
    a = w(tmp_path, "a.md", CONCEPT)
    changed = CONCEPT.replace("- [[other-note]]", "- [[x]]\n- [[y]]").replace("2026-11-01 10:00", "2026-12-01 09:00")
    b = w(tmp_path, "b.md", changed)
    assert ph.item_hash(a, "concept") == ph.item_hash(b, "concept")
    c = w(tmp_path, "c.md", CONCEPT.replace("1.000 mm", "1.200 mm"))
    assert ph.item_hash(a, "concept") != ph.item_hash(c, "concept")


def test_concept_links_in_prose_still_count(tmp_path):
    a = w(tmp_path, "a.md", CONCEPT)
    b = w(tmp_path, "b.md", CONCEPT.replace("sample panel", "sample [[panel]]"))
    assert ph.item_hash(a, "concept") != ph.item_hash(b, "concept")


def test_identity_ignores_decisions_and_links(tmp_path):
    a = w(tmp_path, "a.md", ENTITY)
    more = ENTITY + "- 2026-12-02, design: A third line. [[x]]\n"
    more = more.replace("- [[a]]", "- [[a]]\n- [[b]]")
    b = w(tmp_path, "b.md", more)
    assert ph.item_hash(a, "identity") == ph.item_hash(b, "identity")
    c = w(tmp_path, "c.md", ENTITY.replace("Holds the fixture.", "Holds the other fixture."))
    assert ph.item_hash(a, "identity") != ph.item_hash(c, "identity")


def test_decisions_section_before_links_also_removed(tmp_path):
    swapped = ENTITY.split("## Links")[0] + "## Decisions\n- 2026-11-24, design: X. [[s]]\n\n## Links\n- [[a]]\n"
    a = w(tmp_path, "a.md", swapped)
    b = w(tmp_path, "b.md", ENTITY)
    assert ph.item_hash(a, "identity") == ph.item_hash(b, "identity")


def test_memory_covers_title_summary_body_not_counters(tmp_path):
    a = w(tmp_path, "a.md", CARD)
    bumped = CARD.replace("seen: 1", "seen: 7").replace("updated: 2026-09-27 14:02", "updated: 2026-12-01 08:00")
    assert ph.item_hash(a, "memory") == ph.item_hash(w(tmp_path, "b.md", bumped), "memory")
    for old, new in (("Sample tool quirk", "Other quirk"), ("One line that", "Another line that"),
                     ("the mechanism", "the other mechanism")):
        assert ph.item_hash(a, "memory") != ph.item_hash(w(tmp_path, "c.md", CARD.replace(old, new)), "memory")


def test_memory_title_summary_not_interchangeable(tmp_path):
    a = w(tmp_path, "a.md", CARD.replace('title: "Sample tool quirk"', 'title: "X"').replace('summary: "One line that stands alone."', 'summary: "Y"'))
    b = w(tmp_path, "b.md", CARD.replace('title: "Sample tool quirk"', 'title: "Y"').replace('summary: "One line that stands alone."', 'summary: "X"'))
    assert ph.item_hash(a, "memory") != ph.item_hash(b, "memory")


def test_normalisation_stable(tmp_path):
    a = w(tmp_path, "a.md", CONCEPT)
    crlf = w(tmp_path, "b.md", CONCEPT.replace("\n", "\r\n"))
    trailing = w(tmp_path, "c.md", CONCEPT.replace("# Wall", "\n\n# Wall").replace("per bay\n", "per bay   \n").rstrip("\n") + "\n\n\n")
    assert ph.item_hash(a, "concept") == ph.item_hash(crlf, "concept") == ph.item_hash(trailing, "concept")
    nfd = w(tmp_path, "d.md", unicodedata.normalize("NFD", CONCEPT.replace("Wall", "Café")))
    nfc = w(tmp_path, "e.md", unicodedata.normalize("NFC", CONCEPT.replace("Wall", "Café")))
    assert ph.item_hash(nfd, "concept") == ph.item_hash(nfc, "concept")


def test_hash_is_eight_hex_and_unknown_kind_rejected(tmp_path):
    a = w(tmp_path, "a.md", CONCEPT)
    h = ph.item_hash(a, "concept")
    assert len(h) == 8 and int(h, 16) >= 0
    with pytest.raises(ValueError):
        ph.item_hash(a, "decision")


def test_decision_lines_parse(tmp_path):
    p = w(tmp_path, "e.md", ENTITY)
    d = ph.decision_lines(p)
    assert [x["date"] for x in d] == ["2026-11-24", "2026-11-30"]
    assert d[0]["source"] == "meeting-2026-11-24"
    assert d[0]["area"] == "design"
    assert d[0]["text"] == "Panels stay at 2,5 m² per bay."
    assert d[0]["key"] == ph.decision_key(d[0]["date"], d[0]["source"], d[0]["text"])
    parts = d[0]["key"].split("|")
    assert parts[0] == "2026-11-24" and parts[1] == "meeting-2026-11-24" and len(parts[2]) == 8


def test_decision_lines_only_in_decisions_section(tmp_path):
    p = w(tmp_path, "e.md", ENTITY.replace("A synthetic project", "- 2026-01-01, x: y [[z]]\nA synthetic project"))
    assert len(ph.decision_lines(p)) == 2


def test_decision_source_basename_and_inner_links(tmp_path):
    txt = "# P\n\n## Decisions\n- 2026-11-24, design: Use [[panel]] at 1.000 mm. [[folder/meeting-1.md|alias]]\n"
    d = ph.decision_lines(w(tmp_path, "e.md", txt))
    assert d[0]["source"] == "meeting-1"
    assert d[0]["text"] == "Use [[panel]] at 1.000 mm."


def test_key_changes_with_text_not_with_other_lines(tmp_path):
    a = ph.decision_lines(w(tmp_path, "a.md", ENTITY))
    more = ENTITY + "- 2026-12-02, design: A third line. [[x]]\n"
    b = ph.decision_lines(w(tmp_path, "b.md", more))
    assert [x["key"] for x in a] == [x["key"] for x in b[:2]]
    edited = ph.decision_lines(w(tmp_path, "c.md", ENTITY.replace("Panels stay", "Panels remain")))
    assert edited[0]["key"] != a[0]["key"]
    assert edited[0]["key"].split("|")[:2] == a[0]["key"].split("|")[:2]
    assert edited[1]["key"] == a[1]["key"]


def test_key_text_normalisation():
    assert ph.decision_key("2026-11-24", "s", "A  b ") == ph.decision_key("2026-11-24", "s", "A b")


def test_cli(tmp_path):
    (tmp_path / "augment_wiki" / "concept").mkdir(parents=True)
    (tmp_path / "augment_wiki" / "entity").mkdir()
    (tmp_path / "augment_wiki" / "concept" / "c.md").write_text(CONCEPT)
    (tmp_path / "augment_wiki" / "entity" / "e.md").write_text(ENTITY)
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), str(tmp_path), *a], capture_output=True, text=True)
    r = run("augment_wiki/concept/c.md")
    assert r.returncode == 0 and r.stdout.strip() == ph.item_hash(str(tmp_path / "augment_wiki/concept/c.md"), "concept")
    r = run("augment_wiki/entity/e.md", "--kind", "identity")
    assert r.stdout.strip() == ph.item_hash(str(tmp_path / "augment_wiki/entity/e.md"), "identity")
    r = run("augment_wiki/entity/e.md", "--decisions")
    assert len(json.loads(r.stdout)) == 2
    assert run("nothing.md").returncode == 2
    assert "promoted substance" in subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True).stdout


def _theme(n, members, title="Timber construction"):
    body = "\n".join(f"- [[m{i}]]: Member {i}" for i in range(members)) or "(none yet)"
    return (f"---\ngenerated:\n  by: augment/gen_themes.py\n  at: 2026-12-0{n} 03:00\ntype: \"[[theme]]\"\n---\n"
            f"# {title}\n\nTopical anchor (CONTRACT §3). The {members} note(s) below point here "
            "through their `keywords:` list; this list is generated, do not edit by hand.\n\n"
            f"## Notes\n\n{body}\n")


def test_theme_ignores_generated_notes_and_count(tmp_path):
    p = tmp_path / "augment_wiki" / "theme" / "timber.md"
    p.parent.mkdir(parents=True)
    p.write_text(_theme(1, 2), encoding="utf-8")
    first = ph.item_hash(str(p), "theme")
    p.write_text(_theme(2, 5), encoding="utf-8")
    assert ph.item_hash(str(p), "theme") == first
    p.write_text(_theme(2, 0), encoding="utf-8")
    assert ph.item_hash(str(p), "theme") == first
    p.write_text(_theme(2, 5, title="Timber and steel construction"), encoding="utf-8")
    assert ph.item_hash(str(p), "theme") != first
    assert ph._infer_kind("augment_wiki/theme/timber.md") == "theme"
    out = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path), "augment_wiki/theme/timber.md"],
                         capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout.strip() == ph.item_hash(str(p), "theme")


def test_theme_matches_what_gen_themes_writes(tmp_vault):
    """The sentence dropped is the one gen_themes.py writes, member count and all."""
    theme = tmp_vault / "augment_wiki" / "theme" / "fixture-theme.md"
    theme.parent.mkdir(parents=True)
    theme.write_text("---\ntype: \"[[theme]]\"\n---\n# Fixture theme\n", encoding="utf-8")
    gen = Path(__file__).resolve().parents[1] / "scripts" / "gen_themes.py"
    assert subprocess.run([sys.executable, str(gen), str(tmp_vault)], capture_output=True).returncode == 0
    h0 = ph.item_hash(str(theme), "theme")
    note = tmp_vault / "augment_wiki" / "concept" / "sample-concept.md"
    note.write_text(note.read_text(encoding="utf-8").replace("sources:", 'keywords: ["[[fixture-theme]]"]\nsources:'),
                    encoding="utf-8")
    assert subprocess.run([sys.executable, str(gen), str(tmp_vault)], capture_output=True).returncode == 0
    assert "sample-concept" in theme.read_text(encoding="utf-8")
    assert ph.item_hash(str(theme), "theme") == h0
