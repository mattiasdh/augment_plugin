"""night_plan: which phases a night needs, decided read-only from what the vault holds.

Synthetic vaults (the public repository carries no vault content). A night on Wednesday
2026-12-02 is a quiet-capable night; Sunday 2026-12-06 is the default full day.
"""
import json
import os
import shlex
import subprocess
import sys

from conftest import NOTE_ENTRY, NOTE_ID, SCRIPTS, SOURCE_ID, commit, git, write_jsonl
from _gen_util import slice_size

WED, SUN = "2026-12-02", "2026-12-06"
# apply_ticks first: the conductor applies the ticks before the vault phases (an approved rebuild is tonight's work)
PHASE_KEYS = ["apply_ticks", "fold", "record", "consolidate", "rebuild", "restyle", "compact", "conformance", "convergence",
              "memory", "promote-status", "rank", "report", "brief", "marker"]
ALWAYS = {"compact", "conformance", "convergence", "report", "brief", "marker"}
NEW_ID = "notes/10-19 Practice/renamed-source.md"
BACKLOG = "notes/10-19 Practice/unread-source.md"
CMD = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/note_record.py" --approved'


def plan(vault, *args, date=WED):
    r = subprocess.run([sys.executable, str(SCRIPTS / "night_plan.py"), str(vault), "--json", "--date", date, *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)


def running(result):
    return {k for k, v in result["phases"].items() if v["run"]}


def queue(vault, *args):
    r = subprocess.run([sys.executable, str(SCRIPTS / "sweep_queue.py"), str(vault), *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout.strip()


def add_item(vault, day, text="a-note with b-note", prepared=False):
    args = ["add", "--type", "CV", "--text", text, "--ask", "Tag or dismiss.", "--date", day]
    if prepared:
        args += ["--recommendation", "approve", "--reason", "same mechanism", "--on-approve", CMD,
                 "--on-reject", "none", "--signals", "age=1 blocks=no settles=0"]
    return queue(vault, *args)


def ranking(vault, day, top=()):
    d = vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"ranking-{day.replace('-', '')}.json").write_text(
        json.dumps({"top": list(top), "reasons": {}}), encoding="utf-8")


def index_add(vault, *entries):
    for name in ("history.jsonl", "index.jsonl"):
        p = vault / "augment_wiki" / name
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        ids = {e["id"] for e in entries}
        write_jsonl(p, [r for r in rows if r["id"] not in ids] + list(entries))


def source_entry(vault, sid=SOURCE_ID):
    rows = [json.loads(l) for l in (vault / "augment_wiki" / "index.jsonl").read_text(encoding="utf-8").splitlines()]
    return next(r for r in rows if r["id"] == sid)


def snapshot(vault):
    out = {}
    for base, dirs, files in os.walk(vault):
        dirs[:] = [d for d in dirs if d != ".git"]
        for f in files:
            p = os.path.join(base, f)
            with open(p, "rb") as h:
                out[os.path.relpath(p, vault)] = h.read()
    return out


# ---- the quiet night, the full night ----

def test_quiet_night_runs_only_always_phases(tmp_repo_vault):
    result = plan(tmp_repo_vault)
    assert result["full"] is False
    assert running(result) == ALWAYS
    assert result["phases"]["convergence"]["why"] == "always, slice 7"


def test_output_keys_are_exact(tmp_repo_vault):
    result = plan(tmp_repo_vault)
    assert list(result) == ["full", "phases", "report_inputs"]
    assert list(result["phases"]) == PHASE_KEYS
    assert all(list(v) == ["run", "why"] and isinstance(v["why"], str) and v["why"]
               for v in result["phases"].values())


def test_full_day_runs_everything(tmp_repo_vault):
    result = plan(tmp_repo_vault, date=SUN)
    assert result["full"] is True
    assert running(result) == set(PHASE_KEYS) - {"promote-status"}
    assert "full night (sun)" in result["phases"]["consolidate"]["why"]


def test_full_day_is_a_config_value(tmp_repo_vault):
    cfg = tmp_repo_vault / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "night:\n  full_day: wed\n", encoding="utf-8")
    assert plan(tmp_repo_vault, date=WED)["full"] is True
    assert plan(tmp_repo_vault, date=SUN)["full"] is False


def test_force_full(tmp_repo_vault):
    result = plan(tmp_repo_vault, "--force-full")
    assert result["full"] is True
    assert running(result) == set(PHASE_KEYS) - {"promote-status"}
    assert result["phases"]["fold"]["why"].startswith("--force-full")


def test_plan_writes_nothing(tmp_repo_vault):
    (tmp_repo_vault / BACKLOG).write_text("# Unread\n\nInvented.\n", encoding="utf-8")
    index_add(tmp_repo_vault, {"id": "restyle", "kind": "restyle", "pending": ["a"], "done": [], "batch": 40})
    add_item(tmp_repo_vault, "2026-12-01")
    before = snapshot(tmp_repo_vault)
    plan(tmp_repo_vault)
    plan(tmp_repo_vault, "--force-full", date=SUN)
    assert snapshot(tmp_repo_vault) == before


# ---- each input wakes its phase ----

def test_drift_wakes_record_and_rebuild(tmp_repo_vault):
    p = tmp_repo_vault / SOURCE_ID
    p.write_text(p.read_text(encoding="utf-8") + "A new line that changes the content.\n", encoding="utf-8")
    result = plan(tmp_repo_vault)
    assert result["phases"]["record"] == {"run": True, "why": "1 drift"}
    assert result["phases"]["rebuild"]["run"] is True      # the record phase marks its note #stale tonight


def test_missing_wakes_record(tmp_repo_vault):
    git(tmp_repo_vault, "rm", "-q", SOURCE_ID)
    commit(tmp_repo_vault, "delete")
    result = plan(tmp_repo_vault)
    assert result["phases"]["record"] == {"run": True, "why": "1 missing"}


def test_rename_wakes_record_and_not_consolidate(tmp_repo_vault):
    git(tmp_repo_vault, "mv", SOURCE_ID, NEW_ID)
    commit(tmp_repo_vault, "rename")
    result = plan(tmp_repo_vault)
    assert result["phases"]["record"] == {"run": True, "why": "1 rename"}
    assert result["phases"]["consolidate"]["run"] is False     # the new half of a rename is not new material
    assert result["phases"]["rebuild"]["run"] is False         # an exact rename marks nothing stale


def test_reappeared_wakes_record(tmp_repo_vault):
    index_add(tmp_repo_vault, dict(source_entry(tmp_repo_vault), status="deleted", deleted="2026-12-01"))
    result = plan(tmp_repo_vault)
    assert result["phases"]["record"] == {"run": True, "why": "1 reappeared"}


def test_why_names_the_counts(tmp_repo_vault):
    p = tmp_repo_vault / SOURCE_ID
    p.write_text(p.read_text(encoding="utf-8") + "Changed.\n", encoding="utf-8")
    (tmp_repo_vault / "notes/10-19 Practice/second.md").write_text("# Second\n\nText.\n", encoding="utf-8")
    index_add(tmp_repo_vault, {"id": "notes/10-19 Practice/second.md", "kind": "note", "hash": "00000000",
                               "status": "processed", "processed": "2026-11-20", "produced": []})
    why = plan(tmp_repo_vault)["phases"]["record"]["why"]
    assert why == "2 drift"


def test_pending_files_wake_fold(tmp_repo_vault):
    d = tmp_repo_vault / "augment_wiki" / "history.pending"
    d.mkdir()
    (d / "phone.jsonl").write_text(json.dumps({"id": "x", "kind": "comment"}) + "\n", encoding="utf-8")
    u = tmp_repo_vault / "augment_wiki" / "usage.pending"
    u.mkdir()
    (u / "session.jsonl").write_text(json.dumps({"id": "y", "kind": "open"}) + "\n", encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["fold"] == {
        "run": True, "why": "1 history file pending, 1 usage file pending"}


def test_a_merged_pending_file_does_not_wake_fold(tmp_repo_vault):
    import hashlib
    d = tmp_repo_vault / "augment_wiki" / "history.pending"
    d.mkdir()
    f = d / "phone.jsonl"
    f.write_text(json.dumps({"id": "x", "kind": "comment"}) + "\n", encoding="utf-8")
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    (tmp_repo_vault / "augment_wiki" / "history.jsonl.merged").write_text(f"phone.jsonl {sha}\n", encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["fold"]["run"] is False


def test_unheld_backlog_wakes_consolidate(tmp_repo_vault):
    (tmp_repo_vault / BACKLOG).write_text("# Unread\n\nInvented.\n", encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"] == {"run": True, "why": "1 unprocessed #to-process"}


def test_held_backlog_does_not_wake_consolidate(tmp_repo_vault):
    (tmp_repo_vault / BACKLOG).write_text("# Unread\n\nInvented.\n", encoding="utf-8")
    held = tmp_repo_vault / "notes/10-19 Practice/tagged-held.md"
    held.write_text('---\naugment: "#held"\n---\n# Held\n\nInvented.\n', encoding="utf-8")
    add_item(tmp_repo_vault, "2026-12-01", text=f"decide whether `{BACKLOG}` is ever read")
    result = plan(tmp_repo_vault)
    assert result["phases"]["consolidate"]["run"] is False
    assert result["phases"]["consolidate"]["why"] == "nothing unruled in the backlog (2 held)"


def test_a_resolved_item_no_longer_holds_its_source(tmp_repo_vault):
    (tmp_repo_vault / BACKLOG).write_text("# Unread\n\nInvented.\n", encoding="utf-8")
    item = add_item(tmp_repo_vault, "2026-12-01", text=f"decide whether `{BACKLOG}` is ever read")
    queue(tmp_repo_vault, "resolve", item, "--note", "done")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is True


def test_a_declared_excluded_source_is_a_ruling(tmp_repo_vault):
    (tmp_repo_vault / BACKLOG).write_text('---\naugment: "#excluded"\n---\n# X\n\nInvented.\n', encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False


def test_stale_wakes_rebuild(tmp_repo_vault):
    index_add(tmp_repo_vault, dict(NOTE_ENTRY, status="#stale"))
    assert plan(tmp_repo_vault)["phases"]["rebuild"] == {"run": True, "why": "1 stale"}


def test_restyle_pending_wakes_restyle(tmp_repo_vault):
    index_add(tmp_repo_vault, {"id": "restyle", "kind": "restyle", "pending": ["a", "b"], "done": [], "batch": 40})
    assert plan(tmp_repo_vault)["phases"]["restyle"] == {"run": True, "why": "2 notes pending"}


CARD = """---
type: tool
title: Invented tool card
summary: One invented line.
status: active
keywords: [invented]
seen: {seen}
created: 2020-01-01
updated: {updated}
by: tester
---
A lesson.
"""


def card(vault, name="c-1", seen=2, updated="2026-12-01", text=None):
    p = vault / "augment_memory" / "card" / f"{name}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text or CARD.format(seen=seen, updated=updated), encoding="utf-8")


def write_memory_index(vault):
    r = subprocess.run([sys.executable, str(SCRIPTS / "gen_memory_index.py"), str(vault)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_memory_defect_wakes_memory(tmp_repo_vault):
    card(tmp_repo_vault, text="---\ntitle: invented\n---\nA lesson.\n")
    result = plan(tmp_repo_vault)
    assert result["phases"]["memory"]["run"] is True and "DEFECT" in result["phases"]["memory"]["why"]


def test_a_memory_index_change_wakes_memory(tmp_repo_vault):
    card(tmp_repo_vault)                                    # a card and no index file yet
    assert plan(tmp_repo_vault)["phases"]["memory"] == {"run": True, "why": "index would change"}


def test_standing_memory_findings_go_to_the_report_not_the_phase(tmp_repo_vault):
    card(tmp_repo_vault, seen=1, updated="2020-01-01")      # a DECAY proposal for the sweep
    offers = tmp_repo_vault / "augment_memory" / "offers"
    offers.mkdir(parents=True)
    (offers / "waiting.md").write_text("Content waiting for the sweep.\n", encoding="utf-8")
    write_memory_index(tmp_repo_vault)
    result = plan(tmp_repo_vault)
    assert result["phases"]["memory"]["run"] is False
    assert result["phases"]["memory"]["why"].startswith("no DEFECT, LIKELY SAME or index change")
    kinds = [l.split()[0] for l in result["report_inputs"]["memory"]]
    assert sorted(kinds) == ["DECAY", "OFFER"]
    assert plan(tmp_repo_vault, "--force-full")["report_inputs"]["memory"] == result["report_inputs"]["memory"]


def test_a_quiet_vault_has_no_report_inputs(tmp_repo_vault):
    assert plan(tmp_repo_vault)["report_inputs"] == {}


def test_ticks_wake_apply_ticks_and_rank(tmp_repo_vault):
    item = add_item(tmp_repo_vault, "2026-12-01", prepared=True)
    ranking(tmp_repo_vault, "2026-12-01", [{"id": item, "rev": 1, "line": "x", "tickable": True}])
    d = tmp_repo_vault / "augment_wiki" / "view" / "briefings"
    (d / "briefing-20261201.md").write_text(
        f"# Briefing\n\n## Your three\n- [x] {item} r1 · a-note gets Keyword b-note · recommend approve: same\n\n"
        "Tick: [x] approve, [-] reject, [>] hold. Unticked lines stay open.\n", encoding="utf-8")
    result = plan(tmp_repo_vault)
    assert result["phases"]["apply_ticks"] == {"run": True, "why": "1 tick(s) to apply"}
    assert result["phases"]["rank"]["run"] is True


# ---- rank: the queue changed since the last ranking ----

def test_rank_skips_when_there_is_nothing_to_rank(tmp_repo_vault):
    assert plan(tmp_repo_vault)["phases"]["rank"] == {"run": False, "why": "no open items and no ranking file"}


def test_rank_runs_for_open_items_with_no_ranking_yet(tmp_repo_vault):
    add_item(tmp_repo_vault, "2026-12-01")
    assert plan(tmp_repo_vault)["phases"]["rank"] == {"run": True, "why": "no ranking file yet, 1 open"}


def test_rank_skips_when_the_queue_is_unchanged_since_the_ranking(tmp_repo_vault):
    item = add_item(tmp_repo_vault, "2026-12-01", prepared=True)
    ranking(tmp_repo_vault, "2026-12-02", [{"id": item, "rev": 1, "line": "x", "tickable": True}])
    assert plan(tmp_repo_vault)["phases"]["rank"] == {"run": False, "why": "queue unchanged since ranking-20261202"}


def test_rank_runs_when_an_item_was_added_since(tmp_repo_vault):
    old = add_item(tmp_repo_vault, "2026-12-01", prepared=True)
    ranking(tmp_repo_vault, "2026-12-02", [{"id": old, "rev": 1, "line": "x", "tickable": True}])
    add_item(tmp_repo_vault, "2026-12-03", text="c-note with d-note")
    assert plan(tmp_repo_vault)["phases"]["rank"] == {"run": True, "why": "1 added since ranking-20261202"}


def test_rank_runs_for_an_item_added_the_day_the_ranking_is_dated(tmp_repo_vault):
    old = add_item(tmp_repo_vault, "2026-12-01", prepared=True)
    ranking(tmp_repo_vault, "2026-12-02", [{"id": old, "rev": 1, "line": "x", "tickable": True}])
    add_item(tmp_repo_vault, "2026-12-02", text="c-note with d-note")
    assert plan(tmp_repo_vault)["phases"]["rank"] == {"run": True, "why": "1 added since ranking-20261202"}


def test_rank_runs_when_a_ranked_item_changed_revision(tmp_repo_vault):
    item = add_item(tmp_repo_vault, "2026-12-01", prepared=True)
    ranking(tmp_repo_vault, "2026-12-02", [{"id": item, "rev": 1, "line": "x", "tickable": True}])
    queue(tmp_repo_vault, "update", item, "--recommendation", "hold", "--reason", "needs a conversation",
          "--date", "2026-12-01")
    assert plan(tmp_repo_vault)["phases"]["rank"] == {"run": True, "why": "1 ranked item(s) changed since ranking-20261202"}


def test_rank_runs_when_a_ranked_item_left_the_open_state(tmp_repo_vault):
    item = add_item(tmp_repo_vault, "2026-12-01", prepared=True)
    ranking(tmp_repo_vault, "2026-12-02", [{"id": item, "rev": 1, "line": "x", "tickable": True}])
    queue(tmp_repo_vault, "hold", item, "--note", "later")
    assert plan(tmp_repo_vault)["phases"]["rank"]["run"] is True


def test_rank_runs_when_an_item_was_updated_since(tmp_repo_vault):
    item = add_item(tmp_repo_vault, "2026-12-01")
    ranking(tmp_repo_vault, "2026-12-02")
    q = tmp_repo_vault / "augment_wiki" / "verify-queue.md"
    q.write_text(q.read_text(encoding="utf-8").replace(
        f"- {item} | a-note with b-note | Tag or dismiss.",
        f"- {item} | a-note with b-note | Tag or dismiss.\n  - **2026-12-03 (sweep_queue): reopened** signals changed"),
        encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["rank"] == {"run": True, "why": "1 updated since ranking-20261202"}


def test_rank_always_runs_on_the_full_day(tmp_repo_vault):
    item = add_item(tmp_repo_vault, "2026-12-01", prepared=True)
    ranking(tmp_repo_vault, "2026-12-05", [{"id": item, "rev": 1, "line": "x", "tickable": True}])
    assert plan(tmp_repo_vault, date=WED)["phases"]["rank"]["run"] is False
    assert plan(tmp_repo_vault, date=SUN)["phases"]["rank"]["run"] is True


def test_the_newest_ranking_file_decides(tmp_repo_vault):
    ranking(tmp_repo_vault, "2026-11-20")
    old = add_item(tmp_repo_vault, "2026-12-01", prepared=True)
    ranking(tmp_repo_vault, "2026-12-02", [{"id": old, "rev": 1, "line": "x", "tickable": True}])
    assert plan(tmp_repo_vault)["phases"]["rank"]["run"] is False


# ---- text output, options, config ----

def test_text_output_and_exit(tmp_repo_vault):
    r = subprocess.run([sys.executable, str(SCRIPTS / "night_plan.py"), str(tmp_repo_vault), "--date", WED],
                       capture_output=True, text=True)
    assert r.returncode == 0
    lines = r.stdout.splitlines()
    assert lines[0] == "night plan 2026-12-02 (wed): quiet night"
    assert lines[1].startswith("skip  apply_ticks") and any(l.startswith("RUN   convergence") for l in lines)


def test_not_a_vault_exits_1(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPTS / "night_plan.py"), str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 1


def test_convergence_slice_reads_config_with_a_default_of_seven():
    assert slice_size({}) == 7
    assert slice_size({"convergence": {"slice": 12}}) == 12
    assert slice_size({"convergence": {"slice": "x"}}) == 7
    assert slice_size({"convergence": {"slice": 0}}) == 7
    assert slice_size({"convergence": None}) == 7


def test_the_plan_names_the_configured_slice(tmp_repo_vault):
    cfg = tmp_repo_vault / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "convergence:\n  slice: 9\n", encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["convergence"]["why"] == "always, slice 9"


def test_gen_relations_draws_the_configured_slice():
    text = (SCRIPTS / "gen_relations.py").read_text(encoding="utf-8")
    assert "SLICE = 20" not in text and "slice_size(load_config(ROOT))" in text


# ---- the backlog: rulings on the source, split-path items, harvest logs, explicit tags ----

def test_a_held_or_excluded_source_is_reported_separately(tmp_repo_vault):
    folder = tmp_repo_vault / "notes/10-19 Practice"
    (folder / "work.md").write_text("# Work\n\nInvented.\n", encoding="utf-8")
    (folder / "held.md").write_text('---\naugment: "#held"\n---\n# H\n', encoding="utf-8")
    (folder / "excluded-a.md").write_text('---\naugment: "#excluded"\n---\n# E\n', encoding="utf-8")
    (folder / "excluded-b.md").write_text('---\naugment: "#excluded"\n---\n# E\n', encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"] == {
        "run": True, "why": "1 unprocessed #to-process, 1 held, 2 excluded"}
    (folder / "work.md").unlink()
    assert plan(tmp_repo_vault)["phases"]["consolidate"] == {
        "run": False, "why": "nothing unruled in the backlog (1 held, 2 excluded)"}


def test_removing_the_hold_releases_the_source(tmp_repo_vault):
    held = tmp_repo_vault / "notes/10-19 Practice/held.md"
    held.write_text('---\naugment: "#held"\n---\n# H\n', encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False
    held.write_text('---\naugment: "#to-process"\n---\n# H\n', encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is True


def test_an_item_naming_the_path_in_split_spans_holds_the_source(tmp_repo_vault):
    sub = tmp_repo_vault / "notes/10-19 Practice/Fire"
    sub.mkdir()
    (sub / "Structure guide sample.md").write_text("# AR\n\nInvented.\n", encoding="utf-8")
    add_item(tmp_repo_vault, "2026-12-01", text="the folder `notes/10-19 Practice/Fire/` and the file `Structure guide sample.md`: read or leave")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False


def test_an_ambiguous_basename_does_not_hold_either_source(tmp_repo_vault):
    for sub in ("a", "b"):
        (tmp_repo_vault / "notes/10-19 Practice" / sub).mkdir()
        (tmp_repo_vault / "notes/10-19 Practice" / sub / "notes.md").write_text("# N\n\nInvented.\n", encoding="utf-8")
    add_item(tmp_repo_vault, "2026-12-01", text="decide about `notes.md`")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["why"] == "2 unprocessed #to-process"


def project_entity(vault, title="Harbour", slug="harbour"):
    index_add(vault, {"id": f"augment_wiki/entity/{slug}.md", "type": "entity", "kind": "project", "title": title,
                      "status": "#current", "compiled": "2026-11-20", "compiled_from": [], "flags": 0})


def test_a_harvest_only_folder_wakes_consolidate(tmp_repo_vault):
    project_entity(tmp_repo_vault)
    log = tmp_repo_vault / "notes/20-29 Clients/245 Harbour/log"
    log.mkdir(parents=True)
    (log / "2026-12-01 site log.md").write_text("# Log\n\nInvented decision.\n", encoding="utf-8")
    cfg = tmp_repo_vault / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + 'harvest:\n  mode: decision-harvest\n'
                   '  paths: ["notes/20-29 Clients >=200 project logs"]\n', encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"] == {"run": True, "why": "1 harvest log(s)"}


def test_a_processed_harvest_log_does_not_wake_consolidate(tmp_repo_vault):
    log = tmp_repo_vault / "notes/20-29 Clients/245 Harbour"
    log.mkdir(parents=True)
    (log / "log.md").write_text("# Log\n\nInvented decision.\n", encoding="utf-8")
    cfg = tmp_repo_vault / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + 'harvest:\n  paths: ["notes/20-29 Clients/245 Harbour"]\n', encoding="utf-8")
    project_entity(tmp_repo_vault)
    index_add(tmp_repo_vault, {"id": "notes/20-29 Clients/245 Harbour/log.md", "kind": "note", "hash": "00000000",
                               "status": "processed", "processed": "2026-12-01", "produced": []})
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False


def harvest_vault(vault, folder="245 Harbour"):
    log = vault / "notes/20-29 Clients" / folder
    log.mkdir(parents=True)
    (log / "log.md").write_text("# Log\n\nInvented decision.\n", encoding="utf-8")
    cfg = vault / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + 'harvest:\n  paths: ["notes/20-29 Clients >=200 project logs"]\n', encoding="utf-8")


def test_a_harvest_log_without_a_project_entity_does_not_wake_consolidate(tmp_repo_vault):
    harvest_vault(tmp_repo_vault)
    got = plan(tmp_repo_vault)["phases"]["consolidate"]
    assert got["run"] is False and "1 harvest logs awaiting a project entity" in got["why"]
    # an entity that is not a project does not count; neither does one for another project
    index_add(tmp_repo_vault, {"id": "augment_wiki/entity/harbour-board.md", "type": "entity", "kind": "organisation",
                               "title": "Harbour", "status": "#current", "compiled": "2026-11-20", "compiled_from": [], "flags": 0})
    project_entity(tmp_repo_vault, "Quarry", "quarry")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False
    # ... the project entity does, matched on the title or on the file basename, folder number ignored
    project_entity(tmp_repo_vault, "Harbour redevelopment", "harbour-redevelopment")
    assert plan(tmp_repo_vault)["phases"]["consolidate"] == {"run": True, "why": "1 harvest log(s)"}


def test_a_project_entity_is_matched_by_basename_and_case(tmp_repo_vault):
    harvest_vault(tmp_repo_vault, "245 HARBOUR Quay")
    project_entity(tmp_repo_vault, "The quay works", "245-harbour-quay")
    assert plan(tmp_repo_vault)["phases"]["consolidate"] == {"run": True, "why": "1 harvest log(s)"}


def test_the_awaiting_count_is_reported_beside_work_and_on_a_full_night(tmp_repo_vault):
    harvest_vault(tmp_repo_vault)
    (tmp_repo_vault / BACKLOG).write_text("# Unread\n\nInvented.\n", encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"] == {
        "run": True, "why": "1 unprocessed #to-process, 1 harvest logs awaiting a project entity"}
    (tmp_repo_vault / BACKLOG).unlink()
    full = plan(tmp_repo_vault, "--force-full")["phases"]["consolidate"]
    assert full["run"] is True and "1 harvest logs awaiting a project entity" in full["why"]


def test_a_basename_matches_on_a_word_boundary_only(tmp_repo_vault):
    folder = tmp_repo_vault / "notes/10-19 Practice"
    (folder / "log.md").write_text("# L\n\nInvented.\n", encoding="utf-8")
    add_item(tmp_repo_vault, "2026-12-01", text="read `backlog.md` or leave it")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["why"] == "1 unprocessed #to-process"       # log.md is not in backlog.md
    add_item(tmp_repo_vault, "2026-12-01", text="then x-log.md and my.log.md")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is True
    add_item(tmp_repo_vault, "2026-12-01", text="decide about `log.md`")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False
    sub = folder / "Fire"
    sub.mkdir()
    (sub / "memo.md").write_text("# M\n\nInvented.\n", encoding="utf-8")
    add_item(tmp_repo_vault, "2026-12-01", text="the file notes/10-19 Practice/Fire/memo.md.")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False       # the path in full, ending a sentence, holds it
    add_item(tmp_repo_vault, "2026-12-01", text="the file memo.md, when due")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False


def test_an_explicit_to_process_tag_outside_a_default_folder_wakes_consolidate(tmp_repo_vault):
    other = tmp_repo_vault / "notes/30-39 Misc"
    other.mkdir()
    (other / "tagged.md").write_text('---\naugment: "#to-process"\n---\n# T\n\nInvented.\n', encoding="utf-8")
    (other / "untagged.md").write_text("# U\n\nInvented.\n", encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"] == {"run": True, "why": "1 tagged #to-process"}


def test_an_explicit_tag_in_an_out_of_scope_folder_is_not_work(tmp_repo_vault):
    cfg = tmp_repo_vault / "augment_wiki" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + '    - path: "notes/30-39 Misc"\n      in_scope: false\n', encoding="utf-8")
    other = tmp_repo_vault / "notes/30-39 Misc"
    other.mkdir()
    (other / "tagged.md").write_text('---\naugment: "#to-process"\n---\n# T\n', encoding="utf-8")
    assert plan(tmp_repo_vault)["phases"]["consolidate"]["run"] is False
