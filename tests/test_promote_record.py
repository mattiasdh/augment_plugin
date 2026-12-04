import json
import pytest

import ledger
import promote_record as pr

AA = "aa_memory/conventions/office-numbers.md"
ITEM = "augment_wiki/concept/office-numbers.md"
ID = f"promotion:{AA}#{ITEM}"
H1, H2 = "0a1b2c3d", "1b2c3d4e"


def run(vault, *args):
    return pr.main([str(vault), *args])


def lines(vault):
    p = vault / "augment_wiki" / "history.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def n_lines(vault):
    return len(lines(vault))


def state(vault, id=ID):
    return ledger.promotion_state(str(vault)).get(id, {}).get("state")


def base(vault, cmd, *extra, item=ITEM, aa=AA, h=H1):
    return run(vault, cmd, "--item", item, "--aa-path", aa, "--hash", h, "--date", "2026-12-03", *extra)


@pytest.mark.parametrize("cmd,st", [("queue", "queued"), ("hold", "held"), ("decline", "declined"),
                                    ("propose", "proposed")])
def test_each_first_command_writes_one_valid_line(tmp_vault, cmd, st):
    before = n_lines(tmp_vault)
    assert base(tmp_vault, cmd) == 0
    assert n_lines(tmp_vault) == before + 1
    e = lines(tmp_vault)[-1]
    assert ledger.validate(e) == []
    assert e["id"] == ID and e["state"] == st and e["aa_path"] == AA
    assert (e["held_hash"] if st == "held" else e["item_hash"]) == H1


def test_link_has_no_hash(tmp_vault):
    assert run(tmp_vault, "link", "--item", ITEM, "--aa-path", AA, "--date", "2026-12-03") == 0
    e = lines(tmp_vault)[-1]
    assert e["state"] == "linked" and e["item_hash"] == ""


def test_propose_merged_closed_fields_carried(tmp_vault):
    assert base(tmp_vault, "propose", "--commit", "abc1234", "--blob", "b" * 40, "--mr", "https://x/mr/7",
                "--mr-iid", "7", "--lang", "fr", "--check", '{"email": 1}') == 0
    assert run(tmp_vault, "merged", "--item", ITEM, "--aa-path", AA, "--date", "2026-12-04") == 0
    e = lines(tmp_vault)[-1]
    assert e["state"] == "merged" and e["item_hash"] == H1 and e["mr_iid"] == 7 and e["lang"] == "fr"
    assert e["check"] == {"email": 1} and e["aa_blob"] == "b" * 40 and e["date"] == "2026-12-04"


def test_hold_stores_the_held_hash(tmp_vault):
    base(tmp_vault, "propose")
    run(tmp_vault, "merged", "--item", ITEM, "--aa-path", AA)
    assert base(tmp_vault, "hold", h=H2) == 0
    e = ledger.promotion_state(str(tmp_vault))[ID]
    assert e["state"] == "held" and e["held_hash"] == H2 and e["item_hash"] == H1


def test_decision_key_in_id(tmp_vault):
    key = "2026-11-24|meeting.md|0a1b2c3d"
    ent = "augment_wiki/entity/project/235-name.md"
    assert base(tmp_vault, "queue", "--key", key, item=ent) == 0
    e = lines(tmp_vault)[-1]
    assert e["id"] == f"promotion:{AA}#{key}" and e["item"] == ent and e["key"] == key


@pytest.mark.parametrize("path,cmd", [
    (["propose", "merged"], "queue"),            # merged -> queued ok; used below as legal
])
def test_legal_chain(tmp_vault, path, cmd):
    for c in path:
        assert base(tmp_vault, c) == 0
    assert base(tmp_vault, cmd) == 0


ILLEGAL = [
    ([], "merged"), ([], "closed"),
    (["decline"], "merged"), (["decline"], "propose"), (["decline"], "hold"),
    (["queue"], "merged"), (["queue"], "link"), (["queue"], "queue"),
    (["propose"], "queue"), (["propose"], "hold"), (["propose"], "decline"),
    (["propose", "merged"], "decline"),
    (["propose", "closed"], "hold"), (["propose", "closed"], "merged"),
    (["hold"], "merged"), (["hold"], "decline"),
    (["link"], "merged"),
]


@pytest.mark.parametrize("pre,cmd", ILLEGAL)
def test_illegal_transition_exits_3_and_writes_nothing(tmp_vault, pre, cmd):
    for c in pre:
        assert (run(tmp_vault, c, "--item", ITEM, "--aa-path", AA, *([] if c == "link" else ["--hash", H1])) == 0)
    before = (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes()
    assert base(tmp_vault, cmd) == 3
    assert (tmp_vault / "augment_wiki" / "history.jsonl").read_bytes() == before


LEGAL = [
    ([], "queue"), ([], "propose"), ([], "link"), ([], "decline"), ([], "hold"),
    (["queue"], "propose"), (["queue"], "hold"), (["queue"], "decline"),
    (["propose"], "propose"), (["propose"], "merged"), (["propose"], "closed"),
    (["propose", "merged"], "queue"), (["propose", "merged"], "propose"), (["propose", "merged"], "hold"),
    (["hold"], "queue"), (["hold"], "propose"), (["hold"], "hold"),
    (["link"], "propose"), (["link"], "queue"), (["link"], "hold"), (["link"], "decline"),
    (["propose", "closed"], "queue"), (["propose", "closed"], "propose"),
    (["decline"], "queue"),
]


@pytest.mark.parametrize("pre,cmd", LEGAL)
def test_legal_transitions(tmp_vault, pre, cmd):
    for c in pre:
        assert base(tmp_vault, c) == 0
    assert base(tmp_vault, cmd) == 0


def test_validation_failure_exits_2_and_writes_nothing(tmp_vault):
    before = n_lines(tmp_vault)
    assert base(tmp_vault, "queue", h="nothex") == 2
    assert run(tmp_vault, "queue", "--item", ITEM, "--aa-path", AA) == 2          # no hash
    assert base(tmp_vault, "queue", aa="notes/other.md") == 2                     # not an aa_memory path
    assert base(tmp_vault, "queue", "--check", "not json") == 2
    assert n_lines(tmp_vault) == before


def test_move_keeps_history(tmp_vault):
    base(tmp_vault, "propose", "--mr-iid", "4", "--mr", "https://x/4")
    base(tmp_vault, "propose", "--commit", "c0ffee1")
    new = "augment_wiki/concept/office-numbering.md"
    assert run(tmp_vault, "move", "--item", ITEM, "--aa-path", AA, "--to", new, "--date", "2026-12-05") == 0
    ls = lines(tmp_vault)[-2:]
    assert ls[0]["id"] == ID and ls[0]["state"] == "moved" and ls[0]["to"] == new
    assert ls[1]["id"] == f"promotion:{AA}#{new}" and ls[1]["state"] == "proposed"
    assert ls[1]["item"] == new and ls[1]["item_hash"] == H1 and ls[1]["vault_commit"] == "c0ffee1"
    assert ls[1]["mr_iid"] == 4 and "to" not in ls[1]
    assert state(tmp_vault) == "moved"
    assert base(tmp_vault, "merged", item=new) == 0                               # new id continues
    assert base(tmp_vault, "queue") == 3                                          # old id is retired


def test_move_of_a_linked_pair_and_unknown_pair(tmp_vault):
    run(tmp_vault, "link", "--item", ITEM, "--aa-path", AA)
    new = "augment_wiki/concept/b.md"
    assert run(tmp_vault, "move", "--item", ITEM, "--aa-path", AA, "--to", new) == 0
    assert lines(tmp_vault)[-1]["state"] == "linked" and lines(tmp_vault)[-1]["item_hash"] == ""
    before = n_lines(tmp_vault)
    assert run(tmp_vault, "move", "--item", "augment_wiki/concept/zz.md", "--aa-path", AA, "--to", new) == 3
    assert n_lines(tmp_vault) == before


def test_move_of_a_decision_keeps_the_key(tmp_vault):
    key = "2026-11-24|m.md|0a1b2c3d"
    base(tmp_vault, "propose", "--key", key, item="augment_wiki/entity/project/a.md")
    assert run(tmp_vault, "move", "--item", "augment_wiki/entity/project/a.md", "--aa-path", AA, "--key", key,
               "--to", "augment_wiki/entity/project/b.md") == 0
    e = lines(tmp_vault)[-1]
    assert e["id"] == f"promotion:{AA}#{key}" and e["item"] == "augment_wiki/entity/project/b.md"
    assert e["state"] == "proposed" and state(tmp_vault, e["id"]) == "proposed"


def test_refresh_blob_covers_every_pair_on_the_aa_path(tmp_vault):
    other = "augment_wiki/concept/second.md"
    key = "2026-11-24|m.md|0a1b2c3d"
    base(tmp_vault, "propose", "--blob", "a" * 40)
    base(tmp_vault, "propose", item=other)
    base(tmp_vault, "queue", item="augment_wiki/entity/project/p.md", aa="aa_memory/elsewhere.md")
    base(tmp_vault, "propose", "--key", key, item="augment_wiki/entity/project/p.md")
    run(tmp_vault, "merged", "--item", "augment_wiki/entity/project/p.md", "--aa-path", AA, "--key", key)
    before = n_lines(tmp_vault)
    assert run(tmp_vault, "refresh-blob", "--aa-path", AA, "--blob", "f" * 40, "--date", "2026-12-06") == 0
    assert n_lines(tmp_vault) == before + 3
    st = ledger.promotion_state(str(tmp_vault))
    mine = [e for e in st.values() if e["aa_path"] == AA]
    assert len(mine) == 3 and all(e["pending_blob"] == "f" * 40 for e in mine)
    assert sorted(e["state"] for e in mine) == ["merged", "proposed", "proposed"]
    assert "pending_blob" not in st["promotion:aa_memory/elsewhere.md#augment_wiki/entity/project/p.md"]


def test_refresh_blob_skips_moved_ids_and_needs_a_pair(tmp_vault):
    base(tmp_vault, "propose")
    run(tmp_vault, "move", "--item", ITEM, "--aa-path", AA, "--to", "augment_wiki/concept/n.md")
    before = n_lines(tmp_vault)
    assert run(tmp_vault, "refresh-blob", "--aa-path", AA, "--blob", "e" * 40) == 0
    assert n_lines(tmp_vault) == before + 1
    assert run(tmp_vault, "refresh-blob", "--aa-path", "aa_memory/none.md", "--blob", "e" * 40) == 3


def test_python_interface(tmp_vault):
    out = pr.record(str(tmp_vault), "queue", ITEM, AA, item_hash=H1, date="2026-12-03")
    assert out[0]["state"] == "queued"
    with pytest.raises(pr.PromotionError) as ex:
        pr.record(str(tmp_vault), "merged", ITEM, AA, item_hash=H1)
    assert ex.value.code == 3


def test_help_prints_docstring(tmp_vault, capsys):
    import subprocess, sys, os
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(pr.__file__), "promote_record.py"), "-h"],
                         capture_output=True, text=True)
    assert out.returncode == 0 and "one writer" in out.stdout


def test_merged_and_linked_pairs_can_close(tmp_vault):
    v = str(tmp_vault)
    pr.record(v, "propose", ITEM, AA, item_hash=H1, date="2026-12-03")
    pr.record(v, "merged", ITEM, AA, item_hash=H1, date="2026-12-03")
    assert pr.record(v, "closed", ITEM, AA, date="2026-12-04")[0]["state"] == "closed"


def test_list_filters_by_state(tmp_vault, capsys):
    v = str(tmp_vault)
    pr.record(v, "queue", ITEM, AA, item_hash=H1, date="2026-12-03")
    pr.record(v, "decline", "augment_wiki/concept/other.md", AA, item_hash=H1, date="2026-12-03")
    capsys.readouterr()
    assert pr.main([v, "list", "--state", "queued"]) == 0
    out = [json.loads(l) for l in capsys.readouterr().out.splitlines()]
    assert [e["state"] for e in out] == ["queued"]
    assert pr.main([v, "list"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 2


# ---- review fixes ----

def test_hold_keeps_the_promoted_hash_and_stores_held_hash(tmp_vault):
    base(tmp_vault, "propose")
    run(tmp_vault, "merged", "--item", ITEM, "--aa-path", AA)
    assert base(tmp_vault, "hold", h=H2) == 0
    e = lines(tmp_vault)[-1]
    assert ledger.validate(e) == []
    assert e["state"] == "held" and e["item_hash"] == H1 and e["held_hash"] == H2


def test_first_hold_has_no_promoted_hash(tmp_vault):
    assert base(tmp_vault, "hold") == 0
    e = lines(tmp_vault)[-1]
    assert e["item_hash"] == "" and e["held_hash"] == H1 and ledger.validate(e) == []


def test_propose_clears_held_hash(tmp_vault):
    base(tmp_vault, "propose")
    run(tmp_vault, "merged", "--item", ITEM, "--aa-path", AA)
    base(tmp_vault, "hold", h=H2)
    assert base(tmp_vault, "propose", h=H2) == 0
    assert "held_hash" not in lines(tmp_vault)[-1]


def test_closed_restores_the_last_merged_version(tmp_vault):
    v = str(tmp_vault)
    pr.record(v, "propose", ITEM, AA, item_hash=H1, aa_blob="a" * 40, date="2026-12-01")
    pr.record(v, "merged", ITEM, AA, aa_blob="b" * 40, date="2026-12-02")
    pr.record(v, "propose", ITEM, AA, item_hash=H2, aa_blob="c" * 40, mr_iid=9, date="2026-12-03")
    e = pr.record(v, "closed", ITEM, AA, date="2026-12-04")[0]
    assert e["state"] == "closed" and e["item_hash"] == H1 and e["aa_blob"] == "b" * 40


def test_closed_never_merged_keeps_its_fields(tmp_vault):
    v = str(tmp_vault)
    pr.record(v, "propose", ITEM, AA, item_hash=H2, aa_blob="c" * 40, date="2026-12-03")
    e = pr.record(v, "closed", ITEM, AA, date="2026-12-04")[0]
    assert e["item_hash"] == H2 and e["aa_blob"] == "c" * 40


def test_refresh_blob_writes_pending_blob_not_aa_blob(tmp_vault):
    base(tmp_vault, "propose", "--blob", "a" * 40)
    assert run(tmp_vault, "refresh-blob", "--aa-path", AA, "--blob", "f" * 40, "--mr-iid", "12") == 0
    e = lines(tmp_vault)[-1]
    assert e["aa_blob"] == "a" * 40 and e["pending_blob"] == "f" * 40 and e["pending_mr_iid"] == 12
    assert ledger.validate(e) == []


def test_settle_blob_sets_aa_blob_and_clears_pending(tmp_vault):
    v = str(tmp_vault)
    base(tmp_vault, "propose", "--blob", "a" * 40)
    pr.refresh_blob(v, AA, "f" * 40, mr_iid=12)
    out = pr.settle_blob(v, AA, "d" * 40, date="2026-12-07")
    assert len(out) == 1 and out[0]["aa_blob"] == "d" * 40
    assert "pending_blob" not in out[0] and "pending_mr_iid" not in out[0]


def test_merged_with_blob_clears_pending(tmp_vault):
    v = str(tmp_vault)
    base(tmp_vault, "propose", "--blob", "a" * 40)
    pr.refresh_blob(v, AA, "f" * 40, mr_iid=12)
    e = pr.record(v, "merged", ITEM, AA, aa_blob="d" * 40, clear_pending=True)[0]
    assert e["aa_blob"] == "d" * 40 and "pending_blob" not in e


@pytest.mark.parametrize("key", ["2026-11-24|m.md", "nodate|m.md|0a1b2c3d", "2026-11-24|m|0A1B2C3D",
                                 "2026-11-24|a|b|0a1b2c3d"])
def test_bad_decision_key_refused(tmp_vault, key):
    before = n_lines(tmp_vault)
    assert base(tmp_vault, "queue", "--key", key, item="augment_wiki/entity/p.md") == 2
    assert n_lines(tmp_vault) == before


@pytest.mark.parametrize("item,aa", [("augment_wiki/concept/a b.md", AA),
                                     (ITEM, "aa_memory/conventions/office numbers.md"),
                                     ("augment_wiki/concept/a\tb.md", AA)])
def test_whitespace_in_item_or_aa_path_refused(tmp_vault, item, aa):
    before = n_lines(tmp_vault)
    assert base(tmp_vault, "queue", item=item, aa=aa) == 2
    assert n_lines(tmp_vault) == before


def test_item_normalised_and_absolute_refused(tmp_vault):
    assert base(tmp_vault, "queue", item="./" + ITEM) == 0
    assert lines(tmp_vault)[-1]["item"] == ITEM and lines(tmp_vault)[-1]["id"] == ID
    before = n_lines(tmp_vault)
    assert base(tmp_vault, "queue", item="/" + ITEM) == 2
    assert n_lines(tmp_vault) == before


@pytest.mark.parametrize("pre", [["queue"], ["hold"]])
def test_queued_and_held_can_close(tmp_vault, pre):
    for c in pre:
        assert base(tmp_vault, c) == 0
    assert base(tmp_vault, "closed") == 0


def test_docstring_table_matches_transitions():
    import re
    doc = pr.__doc__
    for cur, nxt in pr.TRANSITIONS.items():
        m = re.search(r"^\s+%s\s+->\s+(.*)$" % (cur or "none"), doc, re.M)
        assert m, cur
        named = set(re.findall(r"\b(queued|proposed|merged|closed|held|linked|declined)\b", m.group(1)))
        assert named == nxt, (cur, named, nxt)
