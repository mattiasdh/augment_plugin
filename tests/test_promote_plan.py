"""promote_plan.py: what a promotion run would do per (augment item, aa file), read-only."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import promote_hash as ph
import promote_plan as pp
import promote_record as pr
from conftest import NOTE_ID, commit, git
from promote_aa import CARD_PATH, PROJECT_PATH, card, make_aa, project

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "promote_plan.py"

MEM = "augment_memory/card/preference/sample-layout.md"
MEM_TEXT = """---
title: Sample sheet layout
summary: Column order for an invented cost sheet.
type: preference
seen: 2
---
Columns run code, description, unit, quantity.
"""

ENTITY = "augment_wiki/entity/sample-pavilion.md"
ENTITY_TEXT = """---
augment: "#processed"
---
# Sample pavilion

An invented pavilion of 1.000 m².

## Decisions
- 2026-11-02, structure: Timber frame chosen over steel [[site-meeting-02]]
- 2026-11-02, envelope: Envelope kept at 2,5 m² per bay [[site-meeting-02]]
- 2026-11-09, roof: Green roof dropped [[site-meeting-03]]

## Links
- [[another-concept]]
"""


@pytest.fixture
def env(tmp_repo_vault, tmp_path):
    v = tmp_repo_vault
    (v / MEM).parent.mkdir(parents=True)
    (v / MEM).write_text(MEM_TEXT, encoding="utf-8")
    (v / ENTITY).parent.mkdir(parents=True)
    (v / ENTITY).write_text(ENTITY_TEXT, encoding="utf-8")
    commit(v, "items")
    aa = make_aa(tmp_path / "aa-root")
    return v, aa


def head(v):
    return git(v, "rev-parse", "HEAD").strip()


def h(v, rel, kind=None):
    return ph.item_hash(str(v / rel), kind or pp.hash_kind(rel))


def merged(v, item, aa_path, item_hash, blob, key=None, commit_id=None):
    pr.record(str(v), "propose", item, aa_path, key=key, item_hash=item_hash, aa_blob=blob,
              vault_commit=commit_id, mr="https://example.invalid/mr/1", mr_iid=1, date="2026-12-01")
    pr.record(str(v), "merged", item, aa_path, key=key, date="2026-12-02")


def one(rows):
    assert len(rows) == 1, rows
    return rows[0]


# ---- one test per status ----

def test_new(env):
    v, aa = env
    r = one(pp.plan(str(v), [NOTE_ID], str(aa.clone)))
    assert r["status"] == "new" and r["record"] is None and r["aa_path"] is None
    assert r["item_hash_now"] == h(v, NOTE_ID)


def test_unchanged(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH), commit_id=head(v))
    r = one(pp.plan(str(v), [MEM], str(aa.clone)))
    assert r["status"] == "unchanged" and r["aa_path"] == CARD_PATH
    assert r["record"]["state"] == "merged"


def test_update_with_augment_diff(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH), commit_id=head(v))
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    r = one(pp.plan(str(v), [MEM], str(aa.clone)))
    assert r["status"] == "update" and r["item_hash_now"] == h(v, MEM)
    assert "+Columns run code, description, unit, quantity, rate." in r["augment_diff"]
    assert r["aa_diff"] is None


def test_seen_bump_is_not_an_update(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH), commit_id=head(v))
    (v / MEM).write_text(MEM_TEXT.replace("seen: 2", "seen: 3"), encoding="utf-8")
    assert one(pp.plan(str(v), [MEM], str(aa.clone)))["status"] == "unchanged"


def test_aa_changed_only_after_fetch(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH), commit_id=head(v))
    aa.colleague_edit(CARD_PATH, card(body="Columns run code, unit, description, quantity."))
    # read-only: without --fetch the clone's origin/main is what it was
    assert one(pp.plan(str(v), [MEM], str(aa.clone)))["status"] == "unchanged"
    r = one(pp.plan(str(v), [MEM], str(aa.clone), fetch=True))
    assert r["status"] == "aa-changed"
    assert "+Columns run code, unit, description, quantity." in r["aa_diff"]


def test_aa_superseded(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH))
    aa.colleague_edit(CARD_PATH, card(state="superseded", superseded_by="other-card"))
    r = one(pp.plan(str(v), [MEM], str(aa.clone), fetch=True))
    assert r["status"] == "aa-superseded" and r["aa_state"] == "superseded"


def test_aa_missing(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH))
    aa.remove(CARD_PATH)
    assert one(pp.plan(str(v), [MEM], str(aa.clone)))["status"] == "aa-missing"


def test_mr_open(env):
    v, aa = env
    new_card = "aa_memory/30_assets/35_software-tools/sample-sheet.md"
    blob = aa.open_mr_branch("promote/20261203-sample-sheet", new_card, card(title="Sample sheet"))
    pr.record(str(v), "propose", MEM, new_card, item_hash=h(v, MEM), aa_blob=blob,
              mr="https://example.invalid/mr/2", mr_iid=2, date="2026-12-03")
    r = one(pp.plan(str(v), [MEM], str(aa.clone)))
    assert r["status"] == "mr-open" and r["record"]["mr_iid"] == 2


def test_item_missing_is_reported_not_guessed(env):
    v, aa = env
    before = (v / "augment_wiki" / "history.jsonl").read_bytes()
    r = one(pp.plan(str(v), ["augment_wiki/concept/no-such-note.md"], str(aa.clone)))
    assert r["status"] == "item-missing" and r["record"] is None and r["candidates"] == []
    assert "move" not in r
    assert (v / "augment_wiki" / "history.jsonl").read_bytes() == before


def test_decision_changed_lists_same_date_candidates(env):
    v, aa = env
    lines = ph.decision_lines(str(v / ENTITY))
    timber = lines[0]
    dec_path = "aa_memory/10_projects/P-2026-01_Sample-Pavilion/decisions/2026-11-02_timber-frame.md"
    aa.write(dec_path, card(title="Timber frame"))
    aa.commit_push("decision")
    merged(v, ENTITY, dec_path, timber["key"].split("|")[2], aa.blob(dec_path), key=timber["key"])
    (v / ENTITY).write_text(ENTITY_TEXT.replace("Timber frame chosen over steel",
                                                "Timber frame chosen over steel and concrete"),
                            encoding="utf-8")
    rows = pp.plan(str(v), [ENTITY + "#decisions"], str(aa.clone))
    changed = [r for r in rows if r["status"] == "decision-changed"]
    r = one(changed)
    assert r["key"] == timber["key"] and r["aa_path"] == dec_path
    cands = {c["text"] for c in r["candidates"]}
    assert cands == {"Timber frame chosen over steel and concrete", "Envelope kept at 2,5 m² per bay"}
    # the candidates are not also offered as new; the other date's line is
    new = [x for x in rows if x["status"] == "new"]
    assert [x["decision"]["text"] for x in new] == ["Green roof dropped"]


def test_decision_confirmed_match_then_unchanged(env):
    """After mdh confirms the changed line, the record carries its text hash; it matches by date and source."""
    v, aa = env
    timber = ph.decision_lines(str(v / ENTITY))[0]
    dec_path = "aa_memory/10_projects/P-2026-01_Sample-Pavilion/decisions/2026-11-02_timber-frame.md"
    aa.write(dec_path, card(title="Timber frame"))
    aa.commit_push("decision")
    (v / ENTITY).write_text(ENTITY_TEXT.replace("over steel", "over steel and concrete"), encoding="utf-8")
    now = ph.decision_lines(str(v / ENTITY))[0]
    merged(v, ENTITY, dec_path, now["key"].split("|")[2], aa.blob(dec_path), key=timber["key"])
    rows = pp.plan(str(v), [ENTITY + "#decisions"], str(aa.clone))
    r = [x for x in rows if x.get("key") == timber["key"]][0]
    assert r["status"] == "unchanged" and r["decision"]["text"] == now["text"]


def test_decisions_new_one_row_per_line(env):
    v, aa = env
    rows = pp.plan(str(v), [ENTITY + "#decisions"], str(aa.clone))
    assert [r["status"] for r in rows] == ["new"] * 3
    assert all(r["item"] == ENTITY and r["key"] for r in rows)
    assert rows[0]["item_hash_now"] == rows[0]["key"].split("|")[2]


# ---- Review Focus 2: promotion's own aa edits are not "aa changed" ----

def test_decision_promotion_touching_project_then_identity_unchanged(env):
    v, aa = env
    merged(v, ENTITY, PROJECT_PATH, h(v, ENTITY), aa.blob(PROJECT_PATH))
    # a decision promotion updates PROJECT.md (three most recent decisions), merged in aa
    aa.write(PROJECT_PATH, project(["2026-11-02 Timber frame chosen over steel"]))
    aa.commit_push("decision promotion updates PROJECT.md")
    assert one(pp.plan(str(v), [ENTITY], str(aa.clone)))["status"] == "aa-changed"
    pr.refresh_blob(str(v), PROJECT_PATH, aa.blob(PROJECT_PATH), date="2026-12-03")
    assert one(pp.plan(str(v), [ENTITY], str(aa.clone)))["status"] == "unchanged"


def test_identity_ignores_decision_harvest(env):
    v, aa = env
    merged(v, ENTITY, PROJECT_PATH, h(v, ENTITY), aa.blob(PROJECT_PATH))
    (v / ENTITY).write_text(ENTITY_TEXT.replace("## Links", "- 2026-11-20, site: Fence moved [[site-meeting-04]]\n\n## Links"),
                            encoding="utf-8")
    assert one(pp.plan(str(v), [ENTITY], str(aa.clone)))["status"] == "unchanged"


# ---- Review Focus 4: moves followed, not lost, not guessed ----

def test_renamed_wiki_note_is_followed(env):
    v, aa = env
    base = head(v)
    merged(v, NOTE_ID, CARD_PATH, h(v, NOTE_ID), aa.blob(CARD_PATH), commit_id=base)
    new = "augment_wiki/concept/sample-concept-renamed.md"
    git(v, "mv", NOTE_ID, new)
    commit(v, "rename in Obsidian")
    r = one(pp.plan(str(v), [NOTE_ID], str(aa.clone)))
    assert r["move"] == {"item": NOTE_ID, "to": new, "aa_path": CARD_PATH}
    assert r["item_now"] == new and r["status"] == "unchanged"
    assert r["augment_diff"] is not None


def test_retyped_memory_card_is_followed(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH))
    new = "augment_memory/card/procedure/sample-layout.md"
    (v / new).parent.mkdir(parents=True)
    (v / MEM).rename(v / new)
    (v / new).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    r = one(pp.plan(str(v), [MEM], str(aa.clone)))
    assert r["move"] == {"item": MEM, "to": new, "aa_path": CARD_PATH}
    assert r["status"] == "update" and r["item_hash_now"] == h(v, new)


def test_recorded_move_is_followed(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH))
    new = "augment_memory/card/procedure/sample-layout.md"
    (v / new).parent.mkdir(parents=True)
    (v / MEM).rename(v / new)
    pr.record(str(v), "move", MEM, CARD_PATH, to=new, date="2026-12-03")
    r = one(pp.plan(str(v), [MEM], str(aa.clone)))
    assert r["item_now"] == new and r["status"] == "unchanged" and "move" not in r


def test_ambiguous_memory_slug_is_not_guessed(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH))
    for t in ("procedure", "tool"):
        p = v / f"augment_memory/card/{t}/sample-layout.md"
        p.parent.mkdir(parents=True)
        p.write_text(MEM_TEXT, encoding="utf-8")
    (v / MEM).unlink()
    r = one(pp.plan(str(v), [MEM], str(aa.clone)))
    assert r["status"] == "item-missing" and "move" not in r
    assert sorted(r["candidates"]) == ["augment_memory/card/procedure/sample-layout.md",
                                       "augment_memory/card/tool/sample-layout.md"]


# ---- read-only, diffs, CLI ----

def test_plan_never_writes(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH))
    ledger_before = (v / "augment_wiki" / "history.jsonl").read_bytes()
    status_before = git(v, "status", "--porcelain")
    aa_before = git(aa.clone, "status", "--porcelain") + git(aa.clone, "rev-parse", "HEAD")
    pp.plan(str(v), [MEM, NOTE_ID, ENTITY + "#decisions", "augment_wiki/concept/gone.md"], str(aa.clone))
    assert (v / "augment_wiki" / "history.jsonl").read_bytes() == ledger_before
    assert git(v, "status", "--porcelain") == status_before
    assert git(aa.clone, "status", "--porcelain") + git(aa.clone, "rev-parse", "HEAD") == aa_before


def test_augment_diff_none_outside_git(tmp_vault, tmp_path):
    aa = make_aa(tmp_path / "aa-root")
    pr.record(str(tmp_vault), "propose", NOTE_ID, CARD_PATH, item_hash="00000000",
              aa_blob=aa.blob(CARD_PATH), vault_commit="abc1234", date="2026-12-01")
    pr.record(str(tmp_vault), "merged", NOTE_ID, CARD_PATH, date="2026-12-02")
    r = one(pp.plan(str(tmp_vault), [NOTE_ID], str(aa.clone)))
    assert r["status"] == "update" and r["augment_diff"] is None


def test_cli_json(env):
    v, aa = env
    out = subprocess.run([sys.executable, str(SCRIPT), str(v), NOTE_ID, ENTITY + "#decisions",
                          "--aa", str(aa.clone), "--json"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    rows = json.loads(out.stdout)
    assert [r["status"] for r in rows] == ["new"] * 4


def test_cli_text_and_help(env):
    v, aa = env
    out = subprocess.run([sys.executable, str(SCRIPT), str(v), NOTE_ID, "--aa", str(aa.clone)],
                         capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout.startswith("new")
    hl = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True)
    assert hl.returncode == 0 and "promote_plan.py" in hl.stdout
    bad = subprocess.run([sys.executable, str(SCRIPT), str(v), NOTE_ID, "--aa", str(v / "nope")],
                         capture_output=True, text=True)
    assert bad.returncode == 2


# ---- review fixes ----

def test_closed_update_of_a_merged_pair_still_sees_aa_changes(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH), commit_id=head(v))
    pr.record(str(v), "propose", MEM, CARD_PATH, item_hash="0" * 8, aa_blob="c" * 40, mr_iid=3, date="2026-12-03")
    pr.record(str(v), "closed", MEM, CARD_PATH, date="2026-12-04")
    assert one(pp.plan(str(v), [MEM], str(aa.clone)))["status"] == "unchanged"
    aa.colleague_edit(CARD_PATH, card(body="Columns run code, unit, description, quantity."))
    r = one(pp.plan(str(v), [MEM], str(aa.clone), fetch=True))
    assert r["status"] == "aa-changed" and "+Columns run code, unit" in r["aa_diff"]


def test_closed_never_merged_ignores_main(env):
    v, aa = env
    pr.record(str(v), "propose", MEM, CARD_PATH, item_hash=h(v, MEM), aa_blob="c" * 40, mr_iid=3, date="2026-12-03")
    pr.record(str(v), "closed", MEM, CARD_PATH, date="2026-12-04")
    assert one(pp.plan(str(v), [MEM], str(aa.clone)))["status"] == "unchanged"


def test_pending_blob_and_open_mr_branch_are_not_a_colleague(env):
    v, aa = env
    merged(v, ENTITY, PROJECT_PATH, h(v, ENTITY), aa.blob(PROJECT_PATH))
    timber = ph.decision_lines(str(v / ENTITY))[0]
    dec = "aa_memory/10_projects/P-2026-01_Sample-Pavilion/decisions/2026-11-02_timber-frame.md"
    br = "promote/20261204-timber"
    blob = aa.open_mr_branch(br, PROJECT_PATH, project(["2026-11-02 Timber frame chosen over steel"]))
    git(aa.clone, "push", "-q", "origin", f"origin/{br}:refs/merge-requests/5/head")
    pr.record(str(v), "propose", ENTITY, dec, key=timber["key"], item_hash=timber["key"].split("|")[2],
              aa_blob="c" * 40, mr_iid=5, mr="https://example.invalid/mr/5", date="2026-12-04")
    pr.refresh_blob(str(v), PROJECT_PATH, blob, mr_iid=5, date="2026-12-04")
    assert one(pp.plan(str(v), [ENTITY], str(aa.clone)))["status"] == "unchanged"
    # a reviewer adds a commit to the MR branch, and it merges before the night records it
    reviewed = project(["2026-11-02 Timber frame chosen over steel (reviewed)"])
    aa.colleague_edit(PROJECT_PATH, reviewed)
    aa_other = aa.clone.parent / "aa-colleague"
    git(aa_other, "push", "-q", "-f", "origin", "HEAD:refs/merge-requests/5/head")
    r = one(pp.plan(str(v), [ENTITY], str(aa.clone), fetch=True))
    assert r["status"] == "unchanged", r
    # once the MR is no longer open, a main blob that is neither aa_blob nor pending is someone's edit
    pr.record(str(v), "closed", ENTITY, dec, key=timber["key"], date="2026-12-05")
    assert one(pp.plan(str(v), [ENTITY], str(aa.clone)))["status"] == "aa-changed"


def test_whitespace_item_is_reported(env):
    v, aa = env
    (v / "augment_wiki/concept/a b.md").write_text("# A b\n\nText.\n", encoding="utf-8")
    r = one(pp.plan(str(v), ["augment_wiki/concept/a b.md"], str(aa.clone)))
    assert r["status"] == "item-missing" and "whitespace" in r["reason"]


def test_held_pair_unchanged_at_held_version_update_after(env):
    v, aa = env
    merged(v, MEM, CARD_PATH, h(v, MEM), aa.blob(CARD_PATH))
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    pr.record(str(v), "hold", MEM, CARD_PATH, item_hash=h(v, MEM), date="2026-12-03")
    assert one(pp.plan(str(v), [MEM], str(aa.clone)))["status"] == "unchanged"
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate, total."), encoding="utf-8")
    assert one(pp.plan(str(v), [MEM], str(aa.clone)))["status"] == "update"


def _dec_merged(v, aa):
    timber = ph.decision_lines(str(v / ENTITY))[0]
    dec_path = "aa_memory/10_projects/P-2026-01_Sample-Pavilion/decisions/2026-11-02_timber-frame.md"
    aa.write(dec_path, card(title="Timber frame"))
    aa.commit_push("decision")
    merged(v, ENTITY, dec_path, timber["key"].split("|")[2], aa.blob(dec_path), key=timber["key"])
    return timber


def test_renamed_source_is_not_a_changed_decision(env):
    v, aa = env
    timber = _dec_merged(v, aa)
    (v / ENTITY).write_text(ENTITY_TEXT.replace("over steel [[site-meeting-02]]", "over steel [[site-meeting-02-minutes]]"),
                            encoding="utf-8")
    rows = pp.plan(str(v), [ENTITY + "#decisions"], str(aa.clone))
    r = [x for x in rows if x.get("key") == timber["key"]][0]
    assert r["status"] == "unchanged" and r["decision"]["source"] == "site-meeting-02-minutes"
    assert [x["status"] for x in rows].count("decision-changed") == 0


def test_renamed_source_followed_through_the_ledger(env):
    v, aa = env
    timber = _dec_merged(v, aa)
    # the same text twice on that date, under two sources: only the ledger's rename tells which
    text = ENTITY_TEXT.replace("over steel [[site-meeting-02]]", "over steel [[site-meeting-02b]]").replace(
        "## Decisions\n", "## Decisions\n- 2026-11-02, structure: Timber frame chosen over steel [[other-note]]\n")
    (v / ENTITY).write_text(text, encoding="utf-8")
    hist = v / "augment_wiki" / "history.jsonl"
    hist.write_text(hist.read_text() + json.dumps({"id": "notes/10-19 Practice/site-meeting-02.md", "kind": "note",
                    "renamed_to": "notes/10-19 Practice/site-meeting-02b.md"}) + "\n")
    rows = pp.plan(str(v), [ENTITY + "#decisions"], str(aa.clone))
    r = [x for x in rows if x.get("key") == timber["key"]][0]
    assert r["status"] == "unchanged" and r["decision"]["source"] == "site-meeting-02b"
