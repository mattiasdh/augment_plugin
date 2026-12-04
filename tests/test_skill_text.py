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
    dream, verify = dream_text(), t["skills/sweep/SKILL.md"]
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
    dream, verify, surfaces = dream_text(), t["skills/sweep/SKILL.md"], t["rules/surfaces.md"]
    assert "dream --next-id" in dream and "dream --id <run-id>" in dream and "log --text" in dream
    assert "--auto --run <run-id>" in dream and "--processed <date>" in dream
    assert "resolve --observation" in verify and "--restore PATH" in verify and "~~" not in verify
    assert "--no-commit" in surfaces and "Obsidian Git is the only thing that commits in Tier 2" in surfaces
    assert "--add-produced" in t["skills/mint/SKILL.md"]
    assert "is not recorded" in t["skills/process/SKILL.md"]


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
