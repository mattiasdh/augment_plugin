"""The skills and the reference name the commands; they never tell Claude to write vault state by hand.

Every ledger line, queue edit, status tag, rename and run marker has a command (the
ledger-reliability work, spec section 8). These tests read the text Claude follows and
fail on an imperative hand step left behind: a sentence telling it to append to the
ledger, edit the queue, mark a source's status or write a marker into history, with no
command named and no negation ("never by hand") around it. Explanatory mentions ("the
ledger is append-only") are not instructions and pass.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def texts():
    files = sorted(ROOT.glob("skills/*/SKILL.md")) + sorted(ROOT.glob("skills/*/references/*.md")) \
        + sorted((ROOT / "reference").glob("*.md")) \
        + sorted((ROOT / "rules").glob("*.md")) + [ROOT / "docs" / "architecture.md"]
    return {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in files}


DREAM = ROOT / "skills" / "dream"
DREAM_BASE = "f9961bc"      # the last commit with the whole cycle in skills/dream/SKILL.md


def dream_files():
    """The conductor and its on-demand references, as {relative path: text}."""
    files = [DREAM / "SKILL.md"] + sorted((DREAM / "references").glob("*.md"))
    return {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in files if p.is_file()}


def dream_text():
    return "\n".join(dream_files().values())


# An imperative hand step for one of the operations in scope.
HAND_STEPS = [
    re.compile(r"\bappend\b(?!-)[^.\n]*\b(history|ledger|entry|line|marker)\b", re.I),
    re.compile(r"\b(edit|patch|strike|striking|drop|dropping|reconcile)\b[^.\n]*\b(queue|tail|observations)\b", re.I),
    re.compile(r"\b(queue|tail|observations)\b[^.\n]*\b(edit|patch|strike|striking|drop|dropping|reconcile)\b", re.I),
    re.compile(r"\bmark\b[^.\n]*#processed", re.I),
    re.compile(r"\bmarker\b[^.\n]*\bin history\b", re.I),
    re.compile(r"\bupdate the index\b", re.I),
]
# A sentence that names a command, or forbids the step, is not a hand instruction.
COMMAND = re.compile(r"\b[a-z_][a-z0-9_]*\.py\b|`run_script\b|\b(append_history|source_set|source_callout)\b")
NEGATION = re.compile(r"\b(never|nothing|nor|refuse[sd]?|rather than|instead of|not by hand)\b", re.I)
# Explanatory mentions the patterns would otherwise catch: (file, substring of the sentence).
ALLOWED = [
    ("skills/wiki/SKILL.md", "Never rewrite the index without appending"),
    ("reference/scope-and-index.md", "Appending is cheap and survives an interrupted run"),
]


def sentences(text):
    """Sentences, with each list item under a line saying Never carrying that negation."""
    out, never_list = [], False
    for line in text.split("\n"):
        if not line.strip():
            continue
        item = line.lstrip().startswith(("- ", "* "))
        if not item:
            never_list = bool(re.search(r"\bnever\b", line, re.I))
        for s in re.split(r"(?<=[.!?])\s+", line):
            out.append((s, item and never_list))
    return out


def hand_steps(name, text):
    found = []
    for s, under_never in sentences(text):
        if not any(p.search(s) for p in HAND_STEPS):
            continue
        if under_never or COMMAND.search(s) or NEGATION.search(s):
            continue
        if any(f == name and sub in s for f, sub in ALLOWED):
            continue
        found.append(f"{name}: {s.strip()[:160]}")
    return found


def test_no_hand_ledger_instructions():
    found = [f for name, text in texts().items() for f in hand_steps(name, text)]
    assert not found, "hand steps left:\n" + "\n".join(found)


def test_named_scripts_exist():
    missing = []
    for name, text in texts().items():
        for m in sorted(set(re.findall(r"\b([a-z_][a-z0-9_]*)\.py\b", text))):
            if name.startswith("skills/promote/") and m in AA_SCRIPTS | PENDING_SCRIPTS:
                continue
            if not (SCRIPTS / f"{m}.py").is_file():
                missing.append(f"{name}: {m}.py")
    assert not missing, "named scripts that do not exist:\n" + "\n".join(missing)


def test_dream_missing_rule_replaced():
    t = texts()
    assert "never resolved by the cycle" not in dream_text()
    assert "recording follows their answer and never precedes it" not in t["reference/statuses.md"]


def test_retired_names_gone():
    for name, text in texts().items():
        assert "LIKELY RENAME" not in text, name
        assert not re.search(r"(?<![a-z_])queue\.py", text), name
        assert "three files in `rules/`" not in text and "all three rules" not in text, name


def test_skills_name_the_commands():
    t = texts()
    dream, verify = dream_text(), "\n".join(skill_files("sweep").values())
    for cmd in ("record_rename.py", "--from-detect --auto --run", "run_marker.py", "observe.py",
                "sweep_queue.py", "sync_source_state.py", "undo_run.py", "note_record.py"):
        assert cmd in dream, f"dream lacks {cmd}"
    for cmd in ("record_rename.py", "--deleted", "apply_keywords.py", "--reason", "--run",
                "dismiss_pairs.py", "--keep", "sweep_queue.py", "sweep_close.py", "--accept-defect"):
        assert cmd in verify, f"verify lacks {cmd}"
    for skill in ("process", "mint"):
        assert "note_record.py" in t[f"skills/{skill}/SKILL.md"], f"{skill} lacks note_record.py"
    assert "record_rename.py" in t["reference/statuses.md"]
    assert "run_marker.py" in t["reference/scope-and-index.md"]
    assert "history.jsonl.merged" in dream and "history.jsonl.merged" in t["rules/surfaces.md"]


def test_fix_round_commands_are_named():
    """Task 11 fix round: the commands built for the skills are the ones the skills follow."""
    t = texts()
    dream, verify, surfaces = dream_text(), "\n".join(skill_files("sweep").values()), t["rules/surfaces.md"]
    assert "dream --next-id" in dream and "dream --id <run-id>" in dream and "log --text" in dream
    assert "--auto --run <run-id>" in dream and "--processed <date>" in dream
    assert "resolve --observation" in verify and "--restore PATH" in verify and "~~" not in verify
    assert "--no-commit" in surfaces and "Obsidian Git is the only thing that commits in Tier 2" in surfaces
    assert "--add-produced" in t["skills/mint/SKILL.md"]
    assert "is not recorded" in t["skills/process/SKILL.md"]


# The promote skill (promotion to aa, Task 8). Its text names aa's own scripts, which live in
# the aa clone, not in this plugin's scripts/.
PROMOTE = ROOT / "skills" / "promote"
AA_SCRIPTS = {"build_digest", "build_index", "validate", "pack_addon"}
PENDING_SCRIPTS = set()


def promote_texts():
    return {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(PROMOTE.rglob("*.md"))}


def test_promote_named_scripts_exist():
    """Every script the promote skill and its references name exists, aa's own excepted."""
    missing = []
    for name, text in promote_texts().items():
        for m in sorted(set(re.findall(r"\b([a-z_][a-z0-9_]*)\.py\b", text))):
            if m in AA_SCRIPTS | PENDING_SCRIPTS:
                continue
            if not (SCRIPTS / f"{m}.py").is_file():
                missing.append(f"{name}: {m}.py")
    assert not missing, "named scripts that do not exist:\n" + "\n".join(missing)


def test_promote_files_and_size():
    skill = (PROMOTE / "SKILL.md").read_text(encoding="utf-8")
    assert len(skill.encode("utf-8")) < 7000
    for ref in ("procedure.md", "check.md", "mr-description.md", "link.md"):
        assert (PROMOTE / "references" / ref).is_file(), ref
        assert f"references/{ref}" in skill, f"SKILL.md does not name references/{ref}"


def test_promote_description():
    skill = (PROMOTE / "SKILL.md").read_text(encoding="utf-8")
    fm = skill.split("---")[1]
    assert re.search(r"^name: promote$", fm, re.M)
    desc = re.search(r"^description: (.+)$", fm, re.M).group(1)
    assert len(desc) <= 300, len(desc)
    assert desc.startswith("Promote to aa"), "triggers first"
    for trigger in ("naar aa", "promouvoir vers aa", "office memory", "kantoorgeheugen"):
        assert trigger in desc.split(".")[0], trigger
    assert "<" not in desc and ">" not in desc


def test_promote_no_hand_steps():
    found = [f for name, text in promote_texts().items() for f in hand_steps(name, text)]
    assert not found, "hand steps left:\n" + "\n".join(found)


def test_promote_never_pushes_an_unanswered_finding():
    """Review Focus 3: nothing is pushed while a check finding is unanswered."""
    t = promote_texts()
    assert "Never push while a check finding is unanswered" in t["skills/promote/SKILL.md"]
    check = t["skills/promote/references/check.md"]
    assert "Nothing is pushed while a finding is unanswered" in check
    assert "promote_check.py" in check and "access.md" in check and "What never goes in" in check
    assert "one finding list" in check
    for answer in ("**keep**", "**rewrite**", "**drop**"):
        assert answer in check, answer


def test_promote_content_musts():
    t = promote_texts()
    skill, proc = t["skills/promote/SKILL.md"], t["skills/promote/references/procedure.md"]
    link, mr = t["skills/promote/references/link.md"], t["skills/promote/references/mr-description.md"]
    everything = "\n".join(t.values())
    # aa's format read from the clone on every run, never from a copy
    for f in ("write/SKILL.md", "references/cards.md", "references/project-folder.md"):
        assert f in skill, f
    assert "on every run" in skill and "Never from a copy" in skill
    # project code, phase and status asked at the first promotion
    assert "first promotion" in skill and "aa project code" in skill
    assert "`phase`" in skill and "`status`" in skill
    # language: the source's own, never asked
    assert "Language: the source's own" in skill and "never asked per promotion" in skill
    assert "confirm or override" not in everything
    # GitLab connector fallback in the cloud
    assert "get_merge_request" in proc and "save_merge_request" in proc
    assert "never passed as a push option" in proc
    # basis per decisions 3, 11, 13; asks who when unknown
    for d in ("decision 3", "decision 11", "decision 13"):
        assert d in skill, d
    assert "does not say who, ask mdh" in skill
    # stops on aa-changed and shows both diffs
    assert "Stop on aa-changed" in skill and "both diffs" in skill
    assert "aa_diff" in proc and "augment_diff" in proc
    # never build_digest.py
    assert "Never run `build_digest.py`" in skill and "Never `build_digest.py`" in proc
    # Python 3.10 check before aa's scripts, else CI
    assert "Python 3.10 or later" in skill and "rely on aa's CI" in skill
    assert "sys.version_info >= (3, 10)" in proc
    # MR via push options, IID kept, reported only from the push output
    for opt in ("-o merge_request.create", "-o merge_request.target=main", "-o merge_request.title="):
        assert opt in proc, opt
    assert "reported only from the push output" in skill and "Report the MR only from that output" in proc
    assert "--mr-iid" in proc
    # refresh-blob after every push
    assert "Refresh the blob after every push" in skill and "refresh-blob --aa-path" in proc
    # MR !6 checked and warned about while open
    assert "MR !6" in skill and "warn" in skill and "merge_requests/6" in proc
    assert "!6" in mr
    # prose cards excluded from linking
    assert "`prose-*` cards are excluded" in skill and "`prose-*` cards are excluded" in link
    assert "rewrite basis" in link.lower() and "decision 11" in link
    # no argument: start from queued records; the night's prepared decisions come later
    assert "No argument" in skill and "`queued` records" in skill and "`PR-` items" in skill and "come later" not in skill
    assert 'list --state queued' in proc
    # the scripts the skill drives
    for cmd in ("promote_status.py <vault> --aa", "promote_plan.py", "promote_record.py",
                "promote_check.py", "promote_hash.py", "promote_link.py", "gen_promotions_view.py"):
        assert cmd in everything, cmd
    # the merge request description, per §8
    assert "Drafted by Claude from mdh's augment vault and accepted" in mr and "discuss" in mr


def test_promote_is_routed_and_configured():
    import json
    assert "`promote`" in (ROOT / "skills" / "wiki" / "SKILL.md").read_text(encoding="utf-8")
    assert "/augment:promote" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "skills/promote" in (ROOT / "reference" / "skills.md").read_text(encoding="utf-8")
    cfg = json.loads((ROOT / "schema" / "config.json").read_text(encoding="utf-8"))["properties"]["promote"]
    assert {"aa_clone", "projects"} <= set(cfg["properties"])
    assert cfg["properties"]["projects"]["additionalProperties"]["required"] == ["code", "phase", "status"]


def test_promote_keys_quoted():
    """A decision key holds `|`: every `--key` value in the references is quoted for the shell."""
    bad = [f"{name}: {m.group(0)}" for name, text in promote_texts().items()
           for m in re.finditer(r"--key\s+(?!['\"])\S+", text)]
    assert not bad, bad


def test_promote_full_check_right_before_every_push():
    """Review Focus 3: the check runs on the final staged files and the MR description, after
    aa's validate/build_index fixes, immediately before each `git push`, the mr-open path too."""
    t = promote_texts()
    skill, proc, check = (t["skills/promote/SKILL.md"], t["skills/promote/references/procedure.md"],
                          t["skills/promote/references/check.md"])
    assert "immediately before every `git push`" in skill
    assert "final staged files" in check and "MR description" in check and "immediately before" in check
    pushes = [m.start() for m in re.finditer(r"git -C \"\$AA\" push", proc)]
    assert len(pushes) >= 2, "the new-MR push and the mr-open push"
    for at in pushes:
        before = proc[:at]
        last_check = before.rfind("promote_check.py")
        assert last_check > before.rfind("validate.py"), "check after aa's validate fixes"
        assert last_check > before.rfind("git -C \"$AA\" add"), "check on the final, staged files"
        assert "--cached" in before[before.rfind("promote_check.py") - 400:], "the staged files"
    assert "mr-description" in proc and "promote_check.py" in proc
    assert "### mr-open" in proc or "## mr-open" in proc


def test_promote_item_committed_before_recording():
    proc = promote_texts()["skills/promote/references/procedure.md"]
    assert "git -C <vault> status --porcelain -- <item>" in proc
    at = proc.index("status --porcelain -- <item>")
    assert at < proc.index("--commit \"$(git -C <vault> rev-parse HEAD)\"")


def test_promote_refresh_blob_names_the_mr_and_status_attention():
    t = promote_texts()
    proc = t["skills/promote/references/procedure.md"]
    assert re.search(r"refresh-blob --aa-path [^\n]*--mr-iid", proc)
    assert "needs_attention" in proc and "held_hash" not in t["skills/promote/SKILL.md"]


# --- dream as a conductor (cost-and-speed Task 8) ---------------------------------------

def old_dream():
    """skills/dream/SKILL.md as it stood before the split: the rules the split must keep."""
    r = subprocess.run(["git", "show", f"{DREAM_BASE}:skills/dream/SKILL.md"], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"base commit {DREAM_BASE} not available here")
    return r.stdout


# Bolded rules worded differently on purpose, old -> new.
DREAM_RENAMED = {
    "the slice, a fixed twenty items": "the slice, `convergence.slice` items (default 7)",
}


def test_dream_under_6000_bytes():
    size = len((DREAM / "SKILL.md").read_bytes())
    assert size < 6000, f"skills/dream/SKILL.md is {size} bytes"


def test_every_phase_has_a_reference():
    old = old_dream()
    phases = re.findall(r"^\*\*(\d+[a-c]?)\. ([^*]+?)\*\*", old, re.M)
    assert len(phases) == 13, phases
    refs = {k: v for k, v in dream_files().items() if "/references/" in k}
    for num, title in phases:
        files = sorted((DREAM / "references").glob(f"phase-{num}-*.md"))
        assert len(files) == 1, f"phase {num}: {files}"
        heading = f"**{num}. {title}**"
        holders = [k for k, v in refs.items() if heading in v]
        assert holders == [files[0].relative_to(ROOT).as_posix()], f"{heading} in {holders}"


def test_no_rule_lost():
    old = old_dream()
    files = dream_files()
    missing, doubled = [], []
    for span in dict.fromkeys(re.findall(r"\*\*(.+?)\*\*", old)):
        new = DREAM_RENAMED.get(span, span)
        holders = [k for k, v in files.items() if f"**{new}**" in v]
        if not holders:
            missing.append(new)
        elif len(new.split()) >= 4 and len(holders) > 1:
            doubled.append(f"{new}: {holders}")
    assert not missing, "bolded rules lost:\n" + "\n".join(missing)
    assert not doubled, "bolded rules in more than one file:\n" + "\n".join(doubled)
    assert "fixed twenty" not in dream_text()


def test_conductor_names_models_and_plan():
    body = (DREAM / "SKILL.md").read_text(encoding="utf-8")
    for word in ("night_plan.py", "run_marker.py", "--next-id", "apply_ticks.py", "gen_briefing.py",
                 "--calendar", "error:wrong-account", "Agent tool", "model:", "Sonnet", "main model",
                 "20 lines", "report_inputs", "phases_run", "phases_skipped", "models", "duration",
                 "loaded_chars", "inline"):
        assert word in body, f"conductor lacks {word}"
    assert body.count("night_plan.py") >= 2, "the plan runs again just before ranking"
    present = {p.name for p in (DREAM / "references").glob("*.md")}
    missing = set(re.findall(r"references/([a-z0-9-]+\.md)", body)) - present
    unnamed = {n for n in present if n not in body}
    assert not missing and not unnamed, f"named but missing {missing}; present but unnamed {unnamed}"


def test_rank_reference_contract():
    rank = (DREAM / "references" / "rank.md").read_text(encoding="utf-8")
    for word in ("ranking-YYYYMMDD.json", '"top"', '"reasons"', '"tickable"', '"rev"', "idempotent",
                 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/', 'source_write.py" <vault> set <path> augment "#held"',
                 'sweep_queue.py" <vault> ranked', "queue for rebuild:"):
        assert word in rank, f"rank.md lacks {word}"
    for line in rank.splitlines():
        if "--on-approve" in line or "--on-reject" in line:
            assert "scripts/sweep_queue.py\"" not in line.split("--on-", 1)[1], line
    phase6 = next((DREAM / "references").glob("phase-6-*.md")).read_text(encoding="utf-8")
    assert "convergence.slice" in phase6 and "default 7" in phase6


def test_conductor_order_and_always_run():
    """Fix round 1: census and regenerate always run; the marker precedes the briefing; mints on the main model."""
    body = (DREAM / "SKILL.md").read_text(encoding="utf-8")
    assert "Phases 2 and 7 are not in the plan and always run" in body
    assert body.index("Close the run with its marker") < body.index("The briefing subagent")
    assert "critical error" in body and "MINT" in body and "`mint` skill" in body
    refs = DREAM / "references"
    assert "always runs" in (refs / "phase-7-regenerate.md").read_text(encoding="utf-8")
    phase6 = (refs / "phase-6-convergence.md").read_text(encoding="utf-8")
    assert "--anchor-list" in phase6 and "--priority-list" in phase6 and "view/relations.md" in phase6
    assert "calendar=skipped" in (refs / "phase-9-brief.md").read_text(encoding="utf-8")


# --- lean skills, query reads, rules by section, short descriptions (cost-and-speed Task 9) --

LEAN_BASE = "9977514"       # the last commit before the lean-skills split
SIZE_TARGETS = {"dream": 6000, "sweep": 8000, "brief": 7000, "process": 7000, "write": 7000}
LEAN = ("sweep", "brief", "process", "write")
# Bolded rules worded differently on purpose in the lean skills, old -> new.
LEAN_RENAMED = {
    "2b. Work the memory lane": "Work the memory lane",
    "1b. Settle the renames and deletions the cycle left.": "Renames and deletions the cycle left.",
    "1. Answer the folders, then declare the sources inside them.": "Answer the folders, then declare the sources inside them.",
    "3. Read the queue, conformance findings first. Then audit what the cycle wrote.":
        "2. Read the queue, conformance findings first. Then audit what the cycle wrote.",
    "4. What is left is the judgement the cycle is barred from": "What is left is the judgement the cycle is barred from",
    "5. Confirm everything else in batch": "1. Answer the prepared decisions, every open item, in rank order.",
    "2. Triage the inbox.": "4. Triage the inbox.",
    "7. Close with one command": "8. Close with one command",
}
# Bolded spans of the old bodies dropped on purpose: (skill, span) -> why.
LEAN_DROPPED = {}


def skill_files(skill):
    """A skill's body and its on-demand references, as {relative path: text}."""
    d = ROOT / "skills" / skill
    files = [d / "SKILL.md"] + sorted((d / "references").glob("*.md"))
    return {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in files if p.is_file()}


def all_skill_files():
    out = {}
    for d in sorted((ROOT / "skills").iterdir()):
        if (d / "SKILL.md").is_file():
            out.update(skill_files(d.name))
    return out


def description(path):
    import yaml
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), path
    fm = yaml.safe_load(text.split("---\n", 2)[1])     # the frontmatter must parse as YAML
    assert isinstance(fm.get("description"), str), path
    return fm["description"]


def test_size_targets():
    over = []
    for skill, limit in SIZE_TARGETS.items():
        size = len((ROOT / "skills" / skill / "SKILL.md").read_bytes())
        if size >= limit:
            over.append(f"skills/{skill}/SKILL.md is {size} bytes, target < {limit}")
    assert not over, "\n".join(over)


def test_description_lengths():
    descs = {p.parent.name: description(p) for p in sorted((ROOT / "skills").glob("*/SKILL.md"))}
    long = [f"{k}: {len(v)}" for k, v in descs.items() if len(v) > 300]
    assert not long, "descriptions over 300 characters:\n" + "\n".join(long)
    total = sum(len(v) for v in descs.values())
    assert total <= 4200, f"descriptions total {total} characters"


def test_no_skill_reads_whole_index():
    found = []
    for name, text in all_skill_files().items():
        for s, _ in sentences(text):
            if "index.jsonl" in s and not NEGATION.search(s):
                found.append(f"{name}: {s.strip()[:160]}")
    assert not found, "a skill still reads index.jsonl:\n" + "\n".join(found)
    t = all_skill_files()
    for skill in ("answer", "discuss"):
        body = t[f"skills/{skill}/SKILL.md"]
        assert 'vault_query.py" <vault>' in body, f"{skill} does not read through vault_query.py"
        assert "vault_search" in body, f"{skill} does not name the connector's search"


CITATION = re.compile(r"`rules/([a-z-]+)\.md §([^`]+)`")


def headings(path):
    return {m.group(1).strip() for m in re.finditer(r"^#{1,4} (.+)$", path.read_text(encoding="utf-8"), re.M)}


def test_rule_citations_resolve():
    bad, bare = [], []
    for name, text in all_skill_files().items():
        for m in CITATION.finditer(text):
            f = ROOT / "rules" / f"{m.group(1)}.md"
            if not f.is_file() or m.group(2).strip() not in headings(f):
                bad.append(f"{name}: {m.group(0)}")
        rest = CITATION.sub("", text)
        for m in re.finditer(r"rules/[a-z-]+\.md", rest):
            bare.append(f"{name}: {rest[max(0, m.start() - 30):m.end() + 30]!r}")
    assert not bad, "citations naming no heading:\n" + "\n".join(bad)
    assert not bare, "rules cited without a section:\n" + "\n".join(bare)
    surfaces = headings(ROOT / "rules" / "surfaces.md")
    for h in ("The gate", "Tier 1, the filesystem", "Tier 2, Obsidian", "The connector"):
        assert h in surfaces, f"rules/surfaces.md lacks the section {h}"


def old_skill(skill):
    r = subprocess.run(["git", "show", f"{LEAN_BASE}:skills/{skill}/SKILL.md"], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"base commit {LEAN_BASE} not available here")
    return r.stdout


@pytest.mark.parametrize("skill", LEAN)
def test_no_rule_lost_in_lean_skills(skill):
    files = skill_files(skill)
    missing = []
    for span in dict.fromkeys(re.findall(r"\*\*(.+?)\*\*", old_skill(skill))):
        if (skill, span) in LEAN_DROPPED:
            continue
        new = LEAN_RENAMED.get(span, span)
        if not any(f"**{new}**" in v for v in files.values()):
            missing.append(new)
    assert not missing, f"{skill}: bolded rules lost:\n" + "\n".join(missing)


@pytest.mark.parametrize("skill", LEAN)
def test_lean_skill_names_each_reference(skill):
    files = skill_files(skill)
    body = files[f"skills/{skill}/SKILL.md"]
    present = {k.rsplit("/", 1)[1] for k in files if "/references/" in k}
    assert present, f"{skill} has no references/"
    named = set(re.findall(r"references/([a-z0-9-]+\.md)", body))
    assert not named - present and not present - named, f"named {named}, present {present}"


def test_carried_rulings_in_the_lean_skills():
    t = all_skill_files()
    sweep = "\n".join(skill_files("sweep").values())
    desc = description(ROOT / "skills" / "sweep" / "SKILL.md")
    assert "clear the queue of decisions" in desc and "with the person present" in desc and "backlog" not in desc
    for word in ('sweep_queue.py" <vault> answer', "approve|reject|hold", "--channel sweep", "--rev",
                 "pull --rebase", "conflict", 'source_write.py" <vault> set <path> augment "#held"',
                 "sweep_close.py", "in rank order", "ranked"):
        assert word in sweep, f"sweep lacks {word}"
    brief = "\n".join(skill_files("brief").values())
    assert "error:wrong-account" in brief and "weekday" not in description(ROOT / "skills" / "brief" / "SKILL.md")
    assert "Seven days of `expired`" not in brief and "--field calendar" in brief
    assert "writes no file" in t["skills/brief/SKILL.md"] and "render_briefing.py" in t["skills/brief/SKILL.md"]
    assert "references/calendar.md" in t["skills/brief/SKILL.md"]
    phase9 = t["skills/dream/references/phase-9-brief.md"]
    assert "| head" not in phase9 and phase9.count("**9. Brief**") == 1
    assert "connect the Microsoft 365 connector, and add it" not in (ROOT / "docs" / "scheduling.md").read_text(encoding="utf-8")


def test_rank_names_its_file_through_the_script_and_never_says_tomorrow():
    """The ranking file is named by `gen_briefing.py --ranking-path`, never by hand: a hand-named file once took the
    next day's date, and the morning's Your three fell back to the day before's ranking."""
    rank = (DREAM / "references" / "rank.md").read_text(encoding="utf-8")
    assert "--ranking-path" in rank
    assert "tomorrow" not in rank.lower()


def test_publishing_loads_deferred_artifact_tools_before_giving_up():
    """In a scheduled session the Artifact tools are deferred: the run must load them before it may call publishing
    unavailable, and an unattended run that still cannot publish reports it as a failure, not a passing line."""
    for rel in ("skills/brief/SKILL.md", "skills/dream/references/phase-9-brief.md", "docs/scheduling.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "ToolSearch" in text, rel
    phase = (DREAM / "references" / "phase-9-brief.md").read_text(encoding="utf-8")
    assert "failure" in phase.lower()


def test_brief_declares_the_interactive_page():
    """The interactive briefing page declares the connector tools it calls, and the connector surface names the tick tool."""
    brief = (ROOT / "skills" / "brief" / "SKILL.md").read_text(encoding="utf-8")
    for word in ("briefing_tick", "capture_note", "dictation", "declare_capabilities", "read_declaration"):
        assert word in brief, word
    assert "briefing_tick" in (ROOT / "rules" / "surfaces.md").read_text(encoding="utf-8")
    assert len(brief.encode("utf-8")) < 7000
