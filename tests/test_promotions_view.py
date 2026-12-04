"""gen_promotions_view.py: the promotions view, one line per promotion pair (design §3)."""
import subprocess
import sys
from pathlib import Path

import promote_hash as ph
import promote_record as pr

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
VIEW = "augment_wiki/view/promotions.md"
AA = "aa_memory/conventions/office-numbers.md"
CONCEPT = "augment_wiki/concept/sample-concept.md"
OTHER = "augment_wiki/concept/second.md"
ENTITY = "augment_wiki/entity/project/p.md"
DECISION_LINE = "- 2026-11-24, design: timber structure chosen for its lower embodied carbon. [[sample-source]]"


def gen(vault):
    r = subprocess.run([sys.executable, str(SCRIPTS / "gen_promotions_view.py"), str(vault)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return (vault / VIEW).read_text(encoding="utf-8")


def rows(text):
    return [l for l in text.splitlines() if l.startswith("- ")]


FLAG = {"item_hash": "hash"}


def rec(vault, cmd, item=CONCEPT, aa=AA, **extra):
    args = [str(vault), cmd, "--item", item, "--aa-path", aa, "--date", "2026-12-03"]
    for k, v in extra.items():
        args += ["--" + FLAG.get(k, k.replace("_", "-")), str(v)]
    assert pr.main(args) == 0


def merged(vault, **extra):
    """A pair taken to merged the way the cycle does it: proposed, then merged."""
    rec(vault, "propose", **extra)
    rec(vault, "merged", **extra)


def concept_hash(vault, rel=CONCEPT):
    return ph.item_hash(str(vault / rel), "concept")


def test_empty_vault_still_writes_the_view_with_the_hub_type(tmp_vault):
    text = gen(tmp_vault)
    assert 'type: "[[hub]]"' in text
    assert "# promotions" in text
    assert rows(text) == []
    assert "No promotions recorded yet." in text


def test_one_line_per_pair_with_item_aa_path_state_date_and_drift(tmp_vault):
    rec(tmp_vault, "propose", item_hash=concept_hash(tmp_vault))
    [row] = rows(gen(tmp_vault))
    assert "[[sample-concept]]" in row
    assert AA in row
    assert "proposed" in row
    assert "2026-12-03" in row
    assert row.rstrip().endswith("drift no")


def test_last_state_per_id_wins_and_moved_pairs_are_skipped(tmp_vault):
    rec(tmp_vault, "queue", item_hash="0a1b2c3d")
    rec(tmp_vault, "propose", item_hash="0a1b2c3d")
    [row] = rows(gen(tmp_vault))
    assert "proposed" in row and "queued" not in row

    new = "augment_wiki/concept/renamed.md"
    assert pr.main([str(tmp_vault), "move", "--item", CONCEPT, "--aa-path", AA, "--to", new,
                    "--date", "2026-12-03"]) == 0
    text = gen(tmp_vault)
    [row] = rows(text)
    assert "[[renamed]]" in row and "[[sample-concept]]" not in row


def test_drift_is_yes_only_for_merged_pairs_whose_item_changed(tmp_vault):
    h = concept_hash(tmp_vault)
    merged(tmp_vault, item_hash=h)
    assert rows(gen(tmp_vault))[0].endswith("drift no")

    note = tmp_vault / CONCEPT
    note.write_text(note.read_text(encoding="utf-8").replace("A body paragraph",
                                                              "A reworded body paragraph"), encoding="utf-8")
    assert rows(gen(tmp_vault))[0].endswith("drift yes")


def test_a_changed_link_section_is_not_drift(tmp_vault):
    h = concept_hash(tmp_vault)
    merged(tmp_vault, item_hash=h)
    note = tmp_vault / CONCEPT
    note.write_text(note.read_text(encoding="utf-8").replace("the fixture needs one link.",
                                                              "the fixture needs two links."), encoding="utf-8")
    assert rows(gen(tmp_vault))[0].endswith("drift no")


def test_a_merged_item_that_is_gone_needs_attention(tmp_vault):
    merged(tmp_vault, item=OTHER, item_hash="0a1b2c3d")
    assert rows(gen(tmp_vault))[0].endswith("needs attention: item-missing")


def test_decision_pairs_show_the_entity_and_drift_when_the_line_is_gone(tmp_vault):
    entity = tmp_vault / ENTITY
    entity.parent.mkdir(parents=True)
    entity.write_text("---\ntype: \"[[entity]]\"\nkind: \"[[project]]\"\n---\n# P\n\n## Decisions\n"
                      + DECISION_LINE + "\n", encoding="utf-8")
    key = ph.decision_lines(str(entity))[0]["key"]
    merged(tmp_vault, item=ENTITY, key=key, item_hash=key.rsplit("|", 1)[1])
    [row] = rows(gen(tmp_vault))
    assert "[[p]]" in row and key in row and row.rstrip().endswith("drift no")

    entity.write_text(entity.read_text(encoding="utf-8").replace("timber structure", "concrete frame"),
                      encoding="utf-8")
    assert rows(gen(tmp_vault))[0].rstrip().endswith("needs attention: decision-changed")


def test_regeneration_is_stable(tmp_vault):
    rec(tmp_vault, "propose", item_hash="0a1b2c3d")
    first = gen(tmp_vault)
    assert gen(tmp_vault) == first


def test_hub_index_lists_the_promotions_view(tmp_vault):
    (tmp_vault / "augment_wiki" / "hub").mkdir()
    gen(tmp_vault)
    r = subprocess.run([sys.executable, str(SCRIPTS / "gen_hubs.py"), str(tmp_vault)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    hub = (tmp_vault / "augment_wiki/hub/hub.md").read_text(encoding="utf-8")
    assert "- [[promotions]]" in hub


def test_a_held_pair_drifts_again_and_no_middle_dot(tmp_vault):
    h = concept_hash(tmp_vault)
    merged(tmp_vault, item_hash=h)
    note = tmp_vault / CONCEPT
    note.write_text(note.read_text(encoding="utf-8").replace("A body paragraph", "A reworded body paragraph"),
                    encoding="utf-8")
    rec(tmp_vault, "hold", item_hash=concept_hash(tmp_vault))
    [row] = rows(gen(tmp_vault))
    assert "held" in row and row.endswith("drift no") and "\u00b7" not in row and " | " in row
    note.write_text(note.read_text(encoding="utf-8").replace("A reworded", "A twice reworded"), encoding="utf-8")
    assert rows(gen(tmp_vault))[0].endswith("drift yes")


def test_view_uses_promote_status_drift_logic():
    src = (SCRIPTS / "gen_promotions_view.py").read_text(encoding="utf-8")
    assert "import promote_status" in src and "item_hash(" not in src and "\u00b7" not in src
