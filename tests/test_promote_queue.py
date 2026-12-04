"""Promotion in the queue: PR items from drift and attention, the weekly cap, candidates,
approve writing `queued`, the night's promote-status phase (design §7)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import ledger
import promote_hash as ph
import promote_plan as pp
import promote_record as pr
import promote_status as ps
import sweep_queue as sq
from conftest import SCRIPTS, commit, git
from promote_aa import CARD_PATH, make_aa
from test_promote_plan import MEM, MEM_TEXT

DAY = "2026-12-02"          # a Wednesday, ISO week 49
DATE = ps.datetime.date(2026, 12, 2)
BIG = MEM_TEXT.replace("Columns run code, description, unit, quantity.",
                       "Columns run code, description, unit, quantity, rate, and a totals row per lot.")


def card_path(n):
    return f"augment_memory/card/preference/card-{n}.md"


def aa_path(n):
    return f"aa_memory/30_assets/35_software-tools/card-{n}.md"


@pytest.fixture
def vault(tmp_repo_vault):
    return tmp_repo_vault


def head(v):
    return git(v, "rev-parse", "HEAD").strip()


def make_card(v, n, text=MEM_TEXT):
    p = v / card_path(n)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    commit(v, f"card {n}")


def merged_pair(v, n, state="merged"):
    """A card promoted (as of the current head) and merged; `held` when asked."""
    item = card_path(n)
    pr.record(str(v), "propose", item, aa_path(n), item_hash=ph.item_hash(str(v / item), "memory"),
              vault_commit=head(v), aa_blob="b" * 40, mr="https://example.invalid/mr/1", mr_iid=1, date="2026-11-20")
    pr.record(str(v), "merged", item, aa_path(n), date="2026-11-21")
    if state == "held":
        pr.record(str(v), "hold", item, aa_path(n), item_hash=ph.item_hash(str(v / item), "memory"), date="2026-11-22")


def edit(v, n, text):
    (v / card_path(n)).write_text(text, encoding="utf-8")


def status(v, **kw):
    return ps.status(str(v), None, **kw)


def queue_now(v, day=DATE):
    return ps.queue_items(str(v), status(v), day)


def pr_items(v):
    return [i for i in sq.live_entries(str(v)) if i.first.startswith("- PR-")]


def cli(v, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / "promote_status.py"), str(v), *args],
                          capture_output=True, text=True)


def test_pr_is_a_queue_type_and_not_a_gate():
    assert "PR" in ledger.QUEUE_TYPES and "PR" not in ledger.GATE_TYPES
    assert ledger.QUEUE_ID_RE.fullmatch("PR-261202-1") and not ledger.GATE_ID_RE.fullmatch("PR-261202-1")
    assert "promote_record" in __import__("_queue_items").ALLOWED_SCRIPTS


def test_drift_becomes_a_prepared_pr_item(vault):
    make_card(vault, 1)
    merged_pair(vault, 1)
    edit(vault, 1, BIG)
    r = queue_now(vault)
    assert len(r["added"]) == 1 and r["added"][0][0].startswith("PR-261202-")
    [it] = pr_items(vault)
    d = it.as_dict()
    assert d["recommendation"] == "approve" and "changed" in d["reason"]
    assert d["signals"]["age"] == 11 and d["signals"]["blocks"] == "no"
    assert d["approve"] != "none"
    body = "\n".join(it.render())
    assert f"promote_record.py\" . queue --item {card_path(1)} --aa-path {aa_path(1)}" in body
    assert f"promote_record.py\" . hold --item {card_path(1)} --aa-path {aa_path(1)} --hash " in body


@pytest.mark.parametrize("new,rec", [
    (lambda t: t.replace("description", "descripton"), "hold"),           # typo-scale
    (lambda t: BIG, "approve"),                                           # substance
])
def test_recommendation_by_size_of_change(vault, new, rec):
    make_card(vault, 1)
    merged_pair(vault, 1)
    edit(vault, 1, new(MEM_TEXT))
    queue_now(vault)
    [it] = pr_items(vault)
    assert it.as_dict()["recommendation"] == rec


def test_size_heuristic():
    assert ps.size_of_change("a  b", "a b")[0] == "same"
    assert ps.size_of_change("one two", "one tw0")[0] == "typo"
    assert ps.size_of_change("x" * 10, "y" * 40)[0] == "substance"
    assert ps.size_of_change(None, "x")[0] == "substance"


def test_not_queued_twice_and_linked_never(vault):
    make_card(vault, 1)
    make_card(vault, 2)
    merged_pair(vault, 1)
    pr.record(str(vault), "link", card_path(2), aa_path(2), aa_blob="c" * 40, date="2026-11-20")
    edit(vault, 1, BIG)
    edit(vault, 2, BIG)
    assert len(queue_now(vault)["added"]) == 1
    again = queue_now(vault)
    assert again["added"] == [] and again["already"] == 1
    assert len(pr_items(vault)) == 1


def test_cap_of_three_per_iso_week_drift_first_then_attention(vault):
    for n in range(1, 5):
        make_card(vault, n)
        merged_pair(vault, n)
        edit(vault, n, BIG)
    # one more pair whose item is gone: attention, queued after the drift
    make_card(vault, 5)
    merged_pair(vault, 5)
    (vault / card_path(5)).unlink()
    r = queue_now(vault)
    assert len(r["added"]) == 3 and r["deferred"] == 2
    labels = " ".join(l for _, l in r["added"])
    assert "card-5" not in labels and len(pr_items(vault)) == 3
    # the same week: nothing more, the cap counts the live queue
    assert queue_now(vault)["added"] == [] and ps.week_room(str(vault), DATE) == 0
    # the archive counts too
    first = pr_items(vault)[0].first.split()[1]
    sq.resolve_item(str(vault), first, "done", day=DATE)
    assert ps.week_room(str(vault), DATE) == 0
    assert queue_now(vault)["added"] == []
    # next ISO week: room again, the rest come in (drift first)
    nxt = ps.datetime.date(2026, 12, 8)
    assert ps.week_room(str(vault), nxt) == 3
    more = ps.queue_items(str(vault), status(vault), nxt)
    assert len(more["added"]) == 3


def test_attention_items(vault):
    make_card(vault, 1)
    make_card(vault, 2)
    merged_pair(vault, 1)
    merged_pair(vault, 2)
    (vault / card_path(1)).unlink()                      # missing
    (vault / "augment_memory/card/procedure").mkdir(parents=True)
    (vault / card_path(2)).rename(vault / "augment_memory/card/procedure/card-2.md")
    commit(vault, "moves")
    queue_now(vault)
    items = {("moved" if "procedure" in i.first else "missing"): i.as_dict() for i in pr_items(vault)}
    assert len(pr_items(vault)) == 2
    assert items["missing"]["approve"] == "none" and items["missing"]["recommendation"] == "hold"
    assert items["moved"]["recommendation"] == "approve" and items["moved"]["approve"] != "none"


def test_approve_writes_queued_and_reject_holds_this_version(vault):
    make_card(vault, 1)
    make_card(vault, 2)
    merged_pair(vault, 1)
    merged_pair(vault, 2)
    edit(vault, 1, BIG)
    edit(vault, 2, BIG)
    queue_now(vault)
    a, b = [i.first.split()[1] for i in pr_items(vault)]
    ids = {("card-1" if "card-1" in i.first else "card-2"): i.first.split()[1] for i in pr_items(vault)}
    out = sq.answer_item(str(vault), ids["card-1"], "approve", "sweep", day=DATE)
    st = ledger.promotion_state(str(vault))
    assert st[pr.pair_id(aa_path(1), card_path(1))]["state"] == "queued"
    sq.answer_item(str(vault), ids["card-2"], "reject", "sweep", day=DATE)
    e = ledger.promotion_state(str(vault))[pr.pair_id(aa_path(2), card_path(2))]
    assert e["state"] == "held" and e["held_hash"] == ph.item_hash(str(vault / card_path(2)), "memory")
    # the same version is not drift again; a later change is
    assert status(vault)["drift"] == [] or all(d["item"] != card_path(2) for d in status(vault)["drift"])
    edit(vault, 2, BIG + "\nMore.\n")
    assert [d["item"] for d in status(vault)["drift"]] == [card_path(2)]


def test_candidate_cap_shared_with_drift(vault):
    make_card(vault, 1)
    merged_pair(vault, 1)
    edit(vault, 1, BIG)
    assert queue_now(vault)["added"]
    assert ps.week_room(str(vault), DATE) == 2
    for n in (11, 12):
        make_card(vault, n)
        ps.add_candidate(str(vault), card_path(n), aa_path(n), "a global procedure card", day=DATE)
    make_card(vault, 13)
    with pytest.raises(ps.CandidateRefused, match="cap"):
        ps.add_candidate(str(vault), card_path(13), aa_path(13), "why", day=DATE)
    assert len(pr_items(vault)) == 3


def test_candidate_item_and_a_declined_pair_never_offered_again(vault):
    make_card(vault, 1)
    iid = ps.add_candidate(str(vault), card_path(1), aa_path(1), "global procedure, matches 30_assets", day=DATE)
    [it] = pr_items(vault)
    body = "\n".join(it.render())
    assert "promote_record.py\" . queue --item" in body and "promote_record.py\" . decline --item" in body
    with pytest.raises(ps.CandidateRefused, match="live PR"):
        ps.add_candidate(str(vault), card_path(1), aa_path(1), "again", day=DATE)
    sq.answer_item(str(vault), iid, "reject", "sweep", day=DATE)
    assert ledger.promotion_state(str(vault))[pr.pair_id(aa_path(1), card_path(1))]["state"] == "declined"
    nxt = ps.datetime.date(2026, 12, 15)
    with pytest.raises(ps.CandidateRefused, match="declined"):
        ps.add_candidate(str(vault), card_path(1), aa_path(1), "again", day=nxt)
    assert status(vault)["drift"] == [] and queue_now(vault)["added"] == []


def test_decision_candidate_key_is_quoted_and_accepted(vault):
    key = "2026-11-02|site-meeting-02|abcd1234"
    ent = "augment_wiki/entity/sample-pavilion.md"
    iid = ps.add_candidate(str(vault), ent, "aa_memory/10_projects/P-2026-01_Sample-Pavilion/PROJECT.md",
                           "new decision of a mapped project", key=key, day=DATE)
    sq.answer_item(str(vault), iid, "approve", "sweep", day=DATE)
    st = ledger.promotion_state(str(vault))
    [e] = [x for x in st.values() if x.get("key") == key]
    assert e["state"] == "queued"


def test_cli_queue_and_room_and_candidate(vault):
    make_card(vault, 1)
    merged_pair(vault, 1)
    edit(vault, 1, BIG)
    r = cli(vault, "--queue", "--date", DAY)
    assert r.returncode == 0, r.stderr
    assert "queued\tPR-261202-1" in r.stdout and "unreachable" in r.stdout      # no clone configured
    assert cli(vault, "--room", "--date", DAY).stdout.strip() == "2"
    make_card(vault, 2)
    r = cli(vault, "--candidate", card_path(2), "--aa-path", aa_path(2), "--why", "global card", "--date", DAY)
    assert r.returncode == 0 and r.stdout.startswith("PR-261202-")
    r = cli(vault, "--candidate", card_path(2), "--aa-path", aa_path(2), "--why", "again", "--date", DAY)
    assert r.returncode == 3 and "live PR" in r.stderr


def test_queue_dry_run_writes_nothing(vault):
    make_card(vault, 1)
    merged_pair(vault, 1)
    edit(vault, 1, BIG)
    before = (vault / "augment_wiki/verify-queue.md").read_text(encoding="utf-8") if (vault / "augment_wiki/verify-queue.md").exists() else ""
    r = cli(vault, "--queue", "--dry-run", "--date", DAY)
    assert r.returncode == 0 and "(dry run)" in r.stdout
    assert pr_items(vault) == []


def test_conformance_accepts_pr_ids():
    import re
    src = (SCRIPTS / "conformance.py").read_text(encoding="utf-8")
    assert "CV|MB|SL|RM|PR" in src


# ---- the night ----

def plan(v, date="2026-12-02", *args):
    r = subprocess.run([sys.executable, str(SCRIPTS / "night_plan.py"), str(v), "--json", "--date", date, *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def configure(v, clone):
    cfg = v / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + f"promote:\n  aa_clone: {clone}\n", encoding="utf-8")


def test_night_skips_promote_status_when_not_configured(vault):
    for args in ((), ("--force-full",)):
        p = plan(vault, "2026-12-02", *args)["phases"]["promote-status"]
        assert p["run"] is False and "not configured" in p["why"]


def test_night_runs_promote_status_when_configured(vault, tmp_path):
    aa = make_aa(tmp_path / "aa-root")
    configure(vault, aa.clone)
    p = plan(vault)["phases"]["promote-status"]
    assert p["run"] is True and "merge state with --fetch" in p["why"]
    assert list(plan(vault)["phases"]).index("promote-status") < list(plan(vault)["phases"]).index("rank")


def test_night_without_a_clone_says_merge_state_is_skipped(vault, tmp_path):
    configure(vault, tmp_path / "nowhere")
    p = plan(vault)["phases"]["promote-status"]
    assert p["run"] is True and "merge state skipped" in p["why"] and "no clone" in p["why"]


def test_promote_status_without_clone_or_credentials_is_one_line_and_exit_0(vault):
    make_card(vault, 1)
    merged_pair(vault, 1)
    make_card(vault, 2)
    pr.record(str(vault), "propose", card_path(2), aa_path(2), item_hash=ph.item_hash(str(vault / card_path(2)), "memory"),
              aa_blob="b" * 40, mr="https://example.invalid/mr/2", mr_iid=2, date="2026-11-23")
    r = cli(vault, "--queue", "--date", DAY)
    assert r.returncode == 0 and len([l for l in r.stdout.splitlines() if l.startswith("unreachable")]) == 1


# ---- skill text ----

ROOT = Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_dream_conducts_promote_status_and_candidates_stay_in_the_cap():
    dream = read("skills/dream/SKILL.md")
    assert "7c promote-status" in dream and "phase-7c-promote.md" in dream
    ref = read("skills/dream/references/phase-7c-promote.md")
    assert "--queue" in ref and "never fails the night" in ref and "--fetch" in ref and "phases_run" in ref
    rank = read("skills/dream/references/rank.md")
    for word in ("--room", "--candidate", "preference or procedure", "procedure or standard", "promote.projects",
                 "declined", "never offered again", "promote_record.py . decline"):
        assert word in rank, word


def test_sweep_health_reports_promotion_pairs():
    health = read("skills/sweep/references/health.md")
    for word in ("more than 14 days", "`proposed`", "`queued`", "held", "superseded"):
        assert word in health, word


def test_rejected_attention_is_held_and_not_offered_again_until_it_changes(vault):
    make_card(vault, 1)
    merged_pair(vault, 1)
    (vault / card_path(1)).unlink()
    commit(vault, "rm")
    queue_now(vault)
    [it] = pr_items(vault)
    assert "promote_record.py\" . hold --item" in "\n".join(it.render())
    sq.answer_item(str(vault), it.first.split()[1], "reject", "sweep", day=DATE)
    e = ledger.promotion_state(str(vault))[pr.pair_id(aa_path(1), card_path(1))]
    assert e["state"] == "held" and e["item_hash"]                # the promoted version kept
    nxt = ps.datetime.date(2026, 12, 9)                            # next week: the cap is not eaten
    r = queue_now(vault, nxt)
    assert r["added"] == [] and r["held"] == 1
    assert ps.week_room(str(vault), nxt) == 3
    assert "(held)" in cli(vault, "--date", "2026-12-09").stdout
    # the situation changes: two places now fit, so it is offered again
    for t in ("procedure", "reference"):
        (vault / f"augment_memory/card/{t}").mkdir(parents=True, exist_ok=True)
        (vault / f"augment_memory/card/{t}/card-1.md").write_text(MEM_TEXT, encoding="utf-8")
    commit(vault, "two copies")
    assert len(queue_now(vault, nxt)["added"]) == 1


def test_rejected_move_is_held_and_attention_waits_while_proposed(vault):
    make_card(vault, 1)
    merged_pair(vault, 1)
    (vault / "augment_memory/card/procedure").mkdir(parents=True)
    (vault / card_path(1)).rename(vault / "augment_memory/card/procedure/card-1.md")
    make_card(vault, 2)
    pr.record(str(vault), "propose", card_path(2), aa_path(2), item_hash=ph.item_hash(str(vault / card_path(2)), "memory"),
              aa_blob="b" * 40, mr="https://example.invalid/mr/2", date="2026-11-23")
    (vault / card_path(2)).unlink()
    commit(vault, "move one, remove the proposed one")
    r = queue_now(vault)
    assert len(r["added"]) == 1 and r["held"] == 1                 # the proposed pair waits for its MR
    [it] = pr_items(vault)
    sq.answer_item(str(vault), it.first.split()[1], "reject", "sweep", day=DATE)
    assert queue_now(vault, ps.datetime.date(2026, 12, 9))["added"] == []


def test_a_configured_promotion_leaves_a_quiet_night_quiet(vault, tmp_path):
    configure(vault, tmp_path / "nowhere")
    r = subprocess.run([sys.executable, str(SCRIPTS / "night_plan.py"), str(vault), "--date", DAY],
                       capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.splitlines()[0].endswith("quiet night")
    assert any(l.startswith("RUN   promote-status") for l in r.stdout.splitlines())


def test_candidate_that_approving_could_not_record_is_refused(vault):
    make_card(vault, 1)
    with pytest.raises(ps.CandidateRefused, match="ledger"):
        ps.add_candidate(str(vault), card_path(1), "notes/x.md", "why", day=DATE)
    with pytest.raises(ps.CandidateRefused):
        ps.add_candidate(str(vault), "augment_wiki/entity/e.md", aa_path(1), "why", key="2026-11-02|src|xyz", day=DATE)
    assert pr_items(vault) == []


def test_promote_session_settles_the_pr_item_of_a_pair_it_proposed():
    proc = read("skills/promote/references/procedure.md")
    assert "sweep_queue.py\" <vault> resolve <PR id>" in proc and "PR-" in proc
