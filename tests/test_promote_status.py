"""promote_status.py: merge state of proposed pairs, and drift of merged ones."""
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
from conftest import commit
from promote_aa import CARD_PATH, PROJECT_PATH, card, make_aa
from test_promote_plan import ENTITY, ENTITY_TEXT, MEM, MEM_TEXT

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "promote_status.py"
MR = "https://example.invalid/mr/7"


@pytest.fixture
def env(tmp_repo_vault, tmp_path):
    v = tmp_repo_vault
    (v / MEM).parent.mkdir(parents=True)
    (v / MEM).write_text(MEM_TEXT, encoding="utf-8")
    (v / ENTITY).parent.mkdir(parents=True)
    (v / ENTITY).write_text(ENTITY_TEXT, encoding="utf-8")
    commit(v, "items")
    return v, make_aa(tmp_path / "aa-root")


def h(v, rel):
    return ph.item_hash(str(v / rel), pp.hash_kind(rel))


def propose(v, item=MEM, aa_path=CARD_PATH, item_hash=None, iid=7, key=None):
    pr.record(str(v), "propose", item, aa_path, key=key, item_hash=item_hash or h(v, item),
              aa_blob="b" * 40, mr=MR, mr_iid=iid, date="2026-12-01")


def state_of(v, item=MEM, aa_path=CARD_PATH, key=None):
    return ledger.promotion_state(str(v))[pr.pair_id(aa_path, item, key)]["state"]


def never(iid):
    raise AssertionError("the API must not be called")


def down(iid):
    raise OSError("network is down")


def open_api(iid):
    return {"state": "opened"}


def closed_api(iid):
    return {"state": "closed"}


def merge_on_main(aa, v, item=MEM, hash_=None, path=CARD_PATH):
    aa.colleague_edit(path, card(origin=f"augment {item} @ {hash_ or h(v, item)}"))


def test_merged(env):
    v, aa = env
    propose(v)
    merge_on_main(aa, v)
    r = ps.status(str(v), str(aa.clone), api=never, fetch=True)
    assert [m["item"] for m in r["merged"]] == [MEM] and r["merged"][0]["aa_path"] == CARD_PATH
    assert r["closed"] == [] and r["still_open"] == [] and r["drift"] == [] and r["unreachable"] is None
    assert state_of(v) == "merged"


def test_merge_needs_the_recorded_hash(env):
    v, aa = env
    propose(v)
    merge_on_main(aa, v, hash_="0" * 8)
    r = ps.status(str(v), str(aa.clone), api=open_api, fetch=True)
    assert r["merged"] == [] and len(r["still_open"]) == 1 and state_of(v) == "proposed"


def test_merged_among_several_origin_items(env):
    v, aa = env
    propose(v)
    aa.colleague_edit(CARD_PATH, card(origin=f"augment augment_wiki/concept/x.md @ 12345678; augment {MEM} @ {h(v, MEM)}"))
    r = ps.status(str(v), str(aa.clone), api=never, fetch=True)
    assert len(r["merged"]) == 1


def test_closed(env):
    v, aa = env
    propose(v)
    r = ps.status(str(v), str(aa.clone), api=closed_api)
    assert [c["item"] for c in r["closed"]] == [MEM] and r["closed"][0]["mr_iid"] == 7
    assert state_of(v) == "closed"


def test_still_open(env):
    v, aa = env
    propose(v)
    seen = []
    r = ps.status(str(v), str(aa.clone), api=lambda i: seen.append(i) or {"state": "opened"})
    assert seen == [7] and len(r["still_open"]) == 1 and r["closed"] == [] and state_of(v) == "proposed"


def test_unreachable_writes_nothing(env):
    v, aa = env
    propose(v)
    r = ps.status(str(v), str(aa.clone), api=down)
    assert r["unreachable"] and "network is down" in r["unreachable"]
    assert len(r["still_open"]) == 1 and r["closed"] == [] and state_of(v) == "proposed"


def test_http_error_is_unreachable(env):
    v, aa = env
    propose(v)

    def api(iid):
        import urllib.error
        raise urllib.error.HTTPError("u", 404, "nope", None, None)
    r = ps.status(str(v), str(aa.clone), api=api)
    assert r["unreachable"] and state_of(v) == "proposed"


def test_no_clone_skips_merge_part_and_still_computes_drift(env):
    v, aa = env
    propose(v)
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-02")
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    r = ps.status(str(v), None, api=open_api)
    assert r["unreachable"] and "aa" in r["unreachable"].lower()
    assert [d["item"] for d in r["drift"]] == [MEM]


def test_failed_fetch_is_unreachable_and_drift_still_computed(env):
    v, aa = env
    propose(v)
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-02")
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    subprocess.run(["git", "-C", str(aa.clone), "remote", "set-url", "origin", str(aa.clone) + "-gone"], check=True)
    r = ps.status(str(v), str(aa.clone), api=open_api, fetch=True)
    assert r["unreachable"] and "fetch" in r["unreachable"]
    assert len(r["drift"]) == 1


def test_drift_found(env):
    v, aa = env
    propose(v)
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-02")
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    r = ps.status(str(v), str(aa.clone), api=never)
    d = r["drift"][0]
    assert d["item"] == MEM and d["aa_path"] == CARD_PATH and d["item_hash_now"] == h(v, MEM)
    assert d["item_hash"] != d["item_hash_now"]


def test_no_drift_when_hash_equal_or_seen_bump(env):
    v, aa = env
    propose(v)
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-02")
    (v / MEM).write_text(MEM_TEXT.replace("seen: 2", "seen: 9"), encoding="utf-8")
    assert ps.status(str(v), str(aa.clone), api=never)["drift"] == []


def test_held_at_this_hash_not_reoffered(env):
    v, aa = env
    propose(v)
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-02")
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    now = h(v, MEM)
    pr.record(str(v), "hold", MEM, CARD_PATH, item_hash=now, date="2026-12-03")
    pr.record(str(v), "queue", MEM, CARD_PATH, date="2026-12-03")
    pr.record(str(v), "propose", MEM, CARD_PATH, item_hash=now, mr_iid=8, mr=MR, date="2026-12-03")
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-04")
    # merged at `now` again: no drift; and a version held earlier is not drift either
    assert ps.status(str(v), None, api=never)["drift"] == []


def test_held_hash_exempts_a_merged_pair(env):
    v, aa = env
    propose(v)
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-02")
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    now = h(v, MEM)
    # mdh held this version, then the pair was merged at an older hash again (a re-merge of old text)
    pr.record(str(v), "hold", MEM, CARD_PATH, item_hash=now, date="2026-12-03")
    pr.record(str(v), "propose", MEM, CARD_PATH, item_hash="0" * 8, mr_iid=9, mr=MR, date="2026-12-03")
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-04")
    assert ps.status(str(v), None, api=never)["drift"] == []


def test_linked_is_never_drift(env):
    v, aa = env
    pr.record(str(v), "link", MEM, CARD_PATH, aa_blob=aa.blob(CARD_PATH), date="2026-12-01")
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")
    assert ps.status(str(v), str(aa.clone), api=never)["drift"] == []


def test_decision_pair_merged_and_drift(env):
    v, aa = env
    line = ph.decision_lines(str(v / ENTITY))[0]
    th = line["key"].split("|")[2]
    propose(v, item=ENTITY, aa_path=PROJECT_PATH, item_hash=th, key=line["key"])
    aa.colleague_edit(PROJECT_PATH, card(origin=f"augment {ENTITY} @ {th}"))
    r = ps.status(str(v), str(aa.clone), api=never, fetch=True)
    assert r["merged"][0]["key"] == line["key"]
    assert state_of(v, ENTITY, PROJECT_PATH, line["key"]) == "merged"
    assert r["drift"] == []
    (v / ENTITY).write_text(ENTITY_TEXT.replace("Timber frame chosen over steel", "Timber frame kept, steel dropped"), encoding="utf-8")
    # the line changed: plan reports decision-changed, status does not call it drift
    assert ps.status(str(v), str(aa.clone), api=never)["drift"] == []


def test_dry_run_writes_nothing(env):
    v, aa = env
    propose(v)
    merge_on_main(aa, v)
    before = (v / "augment_wiki" / "history.jsonl").read_text()
    r = ps.status(str(v), str(aa.clone), api=never, fetch=True, dry_run=True)
    assert len(r["merged"]) == 1
    assert (v / "augment_wiki" / "history.jsonl").read_text() == before


def test_cli_json_and_text(env):
    v, aa = env
    propose(v)
    merge_on_main(aa, v)
    p = subprocess.run([sys.executable, str(SCRIPT), str(v), "--aa", str(aa.clone), "--fetch", "--dry-run", "--json"],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["merged"][0]["item"] == MEM
    p = subprocess.run([sys.executable, str(SCRIPT), str(v), "--aa", str(aa.clone), "--fetch", "--dry-run"],
                       capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.startswith("merged") and MEM in p.stdout
    assert subprocess.run([sys.executable, str(SCRIPT), "-h"], capture_output=True, text=True).returncode == 0


# ---- review fixes ----

def changed(v):
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate."), encoding="utf-8")


def test_held_pair_drifts_again_on_a_later_change(env):
    v, aa = env
    propose(v)
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-02")
    changed(v)
    pr.record(str(v), "hold", MEM, CARD_PATH, item_hash=h(v, MEM), date="2026-12-03")
    assert ps.status(str(v), None, api=never)["drift"] == []
    (v / MEM).write_text(MEM_TEXT.replace("quantity.", "quantity, rate, total."), encoding="utf-8")
    d = ps.status(str(v), None, api=never)["drift"]
    assert [x["item"] for x in d] == [MEM] and d[0]["state"] == "held"


def test_merged_on_main_sets_aa_blob_for_every_pair_and_clears_pending(env):
    v, aa = env
    pr.record(str(v), "propose", ENTITY, PROJECT_PATH, item_hash=h(v, ENTITY), aa_blob=aa.blob(PROJECT_PATH),
              mr_iid=1, mr=MR, date="2026-12-01")
    pr.record(str(v), "merged", ENTITY, PROJECT_PATH, date="2026-12-01")
    line = ph.decision_lines(str(v / ENTITY))[0]
    th = line["key"].split("|")[2]
    propose(v, item=ENTITY, aa_path=CARD_PATH, item_hash=th, key=line["key"], iid=7)
    pr.refresh_blob(str(v), PROJECT_PATH, "e" * 40, mr_iid=7, date="2026-12-01")
    aa.colleague_edit(CARD_PATH, card(origin=f"augment {ENTITY} @ {th}"))
    aa.colleague_edit(PROJECT_PATH, "---\ntitle: P\n---\n# P\n\n- 2026-11-02 Timber\n")
    ps.status(str(v), str(aa.clone), api=never, fetch=True)
    st = ledger.promotion_state(str(v))
    dec = st[pr.pair_id(CARD_PATH, ENTITY, line["key"])]
    ident = st[pr.pair_id(PROJECT_PATH, ENTITY)]
    assert dec["state"] == "merged" and dec["aa_blob"] == aa.blob(CARD_PATH)
    assert ident["aa_blob"] == aa.blob(PROJECT_PATH) and "pending_blob" not in ident
    assert pp.plan(str(v), [ENTITY], str(aa.clone))[0]["status"] == "unchanged"


def test_api_merged_state_is_merged_with_main_blob(env):
    v, aa = env
    propose(v, item_hash="0" * 8)     # mdh adapted the card: main carries no matching origin
    aa.colleague_edit(CARD_PATH, card(body="Adapted in review."))
    r = ps.status(str(v), str(aa.clone), api=lambda i: {"state": "merged"}, fetch=True)
    assert [m["item"] for m in r["merged"]] == [MEM]
    e = ledger.promotion_state(str(v))[pr.pair_id(CARD_PATH, MEM)]
    assert e["state"] == "merged" and e["aa_blob"] == aa.blob(CARD_PATH)


def test_closed_clears_pending_of_that_mr(env):
    v, aa = env
    pr.record(str(v), "link", ENTITY, PROJECT_PATH, aa_blob=aa.blob(PROJECT_PATH), date="2026-12-01")
    propose(v, iid=7)
    pr.refresh_blob(str(v), PROJECT_PATH, "e" * 40, mr_iid=7, date="2026-12-01")
    ps.status(str(v), str(aa.clone), api=closed_api)
    ident = ledger.promotion_state(str(v))[pr.pair_id(PROJECT_PATH, ENTITY)]
    assert "pending_blob" not in ident and ident["aa_blob"] == aa.blob(PROJECT_PATH)


def test_needs_attention_lists_missing_moved_and_changed_decisions(env, capsys):
    v, aa = env
    gone = "augment_wiki/concept/gone.md"
    pr.record(str(v), "propose", gone, CARD_PATH, item_hash="0" * 8, date="2026-12-01")
    pr.record(str(v), "merged", gone, CARD_PATH, date="2026-12-01")
    propose(v)
    pr.record(str(v), "merged", MEM, CARD_PATH, date="2026-12-02")
    new = "augment_memory/card/procedure/sample-layout.md"
    (v / new).parent.mkdir(parents=True)
    (v / MEM).rename(v / new)
    line = ph.decision_lines(str(v / ENTITY))[0]
    th = line["key"].split("|")[2]
    dec = "aa_memory/10_projects/P-2026-01_Sample-Pavilion/decisions/2026-11-02_timber.md"
    propose(v, item=ENTITY, aa_path=dec, item_hash=th, key=line["key"])
    pr.record(str(v), "merged", ENTITY, dec, key=line["key"], date="2026-12-02")
    (v / ENTITY).write_text(ENTITY_TEXT.replace("Timber frame chosen over steel", "Timber frame kept"), encoding="utf-8")
    r = ps.status(str(v), None, api=never)
    att = {(a["item"], a["status"]) for a in r["needs_attention"]}
    assert att == {(gone, "item-missing"), (MEM, "moved"), (ENTITY, "decision-changed")}
    assert all(a["reason"] for a in r["needs_attention"])
    assert [a for a in r["needs_attention"] if a["status"] == "moved"][0]["to"] == new
    assert r["drift"] == []
    assert ps.main([str(v), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert out.count("attention\t") == 3 and "moved" in out


def test_renamed_source_is_not_attention_nor_drift(env):
    v, aa = env
    line = ph.decision_lines(str(v / ENTITY))[0]
    th = line["key"].split("|")[2]
    dec = "aa_memory/10_projects/P-2026-01_Sample-Pavilion/decisions/2026-11-02_timber.md"
    propose(v, item=ENTITY, aa_path=dec, item_hash=th, key=line["key"])
    pr.record(str(v), "merged", ENTITY, dec, key=line["key"], date="2026-12-02")
    (v / ENTITY).write_text(ENTITY_TEXT.replace("over steel [[site-meeting-02]]", "over steel [[sm-02]]"),
                            encoding="utf-8")
    r = ps.status(str(v), None, api=never)
    assert r["drift"] == [] and r["needs_attention"] == []


def test_default_fetcher_uses_glab_when_on_path(tmp_path, monkeypatch):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "args"
    glab = bin_ / "glab"
    glab.write_text(f'#!/bin/sh\necho "$@" > "{log}"\necho \'{{"iid": 7, "state": "merged"}}\'\n')
    glab.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    assert ps.gitlab_api(7) == {"iid": 7, "state": "merged"}
    assert log.read_text().split() == ["api", "projects/architectesassoc%2Faa/merge_requests/7"]


def test_default_fetcher_glab_failure_raises(tmp_path, monkeypatch):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    glab = bin_ / "glab"
    glab.write_text("#!/bin/sh\necho 'HTTP 401' >&2\nexit 1\n")
    glab.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    with pytest.raises(Exception):
        ps.gitlab_api(7)


def test_default_fetcher_without_glab_uses_urllib(monkeypatch):
    monkeypatch.setattr(ps.shutil, "which", lambda name: None)
    seen = []

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"state": "closed"}'
    monkeypatch.setattr(ps.urllib.request, "urlopen", lambda req, timeout=20: seen.append(req.full_url) or R())
    assert ps.gitlab_api(9) == {"state": "closed"}
    assert seen == ["https://gitlab.com/api/v4/projects/architectesassoc%2Faa/merge_requests/9"]


def test_decision_changed_situation_ignores_other_days_and_follows_same_day_lines(env):
    v, aa = env
    line = ph.decision_lines(str(v / ENTITY))[0]
    dec = "aa_memory/10_projects/P-2026-01_Sample-Pavilion/decisions/2026-11-02_timber.md"
    propose(v, item=ENTITY, aa_path=dec, item_hash=line["key"].split("|")[2], key=line["key"])
    pr.record(str(v), "merged", ENTITY, dec, key=line["key"], date="2026-12-02")
    changed = ENTITY_TEXT.replace("Timber frame chosen over steel", "Timber frame kept")
    (v / ENTITY).write_text(changed, encoding="utf-8")

    def situation():
        [a] = ps.status(str(v), None, api=never)["needs_attention"]
        return a["situation"], a["held"]

    s0, held = situation()
    assert not held and len(s0) == 8
    pr.record(str(v), "hold", ENTITY, dec, key=line["key"], item_hash=s0, date="2026-12-03")
    assert situation() == (s0, True)
    other_day = changed.replace("## Links", "- 2026-12-01, site: Fence moved [[site-meeting-04]]\n\n## Links")
    (v / ENTITY).write_text(other_day, encoding="utf-8")
    assert situation() == (s0, True)                       # a decision of another day: same situation
    (v / ENTITY).write_text(other_day.replace("Timber frame kept", "Timber frame kept, larch"), encoding="utf-8")
    s1, held = situation()
    assert s1 != s0 and not held                           # the same-day line changed again: offered again
