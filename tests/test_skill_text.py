"""The skills and the reference name the commands; they never tell Claude to write vault state by hand.

Every ledger line, queue edit, status tag, rename and run marker has a command (the
ledger-reliability work, spec section 8). These tests read the text Claude follows and
fail on an imperative hand step left behind: a sentence telling it to append to the
ledger, edit the queue, mark a source's status or write a marker into history, with no
command named and no negation ("never by hand") around it. Explanatory mentions ("the
ledger is append-only") are not instructions and pass.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def texts():
    files = sorted(ROOT.glob("skills/*/SKILL.md")) + sorted((ROOT / "reference").glob("*.md")) \
        + sorted((ROOT / "rules").glob("*.md")) + [ROOT / "docs" / "architecture.md"]
    return {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in files}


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
    assert "never resolved by the cycle" not in t["skills/dream/SKILL.md"]
    assert "recording follows their answer and never precedes it" not in t["reference/statuses.md"]


def test_retired_names_gone():
    for name, text in texts().items():
        assert "LIKELY RENAME" not in text, name
        assert not re.search(r"(?<![a-z_])queue\.py", text), name
        assert "three files in `rules/`" not in text and "all three rules" not in text, name


def test_skills_name_the_commands():
    t = texts()
    dream, verify = t["skills/dream/SKILL.md"], t["skills/verify/SKILL.md"]
    for cmd in ("record_rename.py", "--from-detect --auto --run", "run_marker.py", "observe.py",
                "verify_queue.py", "sync_source_state.py", "undo_run.py", "note_record.py"):
        assert cmd in dream, f"dream lacks {cmd}"
    for cmd in ("record_rename.py", "--deleted", "apply_keywords.py", "--reason", "--run",
                "dismiss_pairs.py", "--keep", "verify_queue.py", "verify_close.py", "--accept-defect"):
        assert cmd in verify, f"verify lacks {cmd}"
    for skill in ("process", "mint"):
        assert "note_record.py" in t[f"skills/{skill}/SKILL.md"], f"{skill} lacks note_record.py"
    assert "record_rename.py" in t["reference/statuses.md"]
    assert "run_marker.py" in t["reference/scope-and-index.md"]
    assert "history.jsonl.merged" in dream and "history.jsonl.merged" in t["rules/surfaces.md"]


def test_fix_round_commands_are_named():
    """Task 11 fix round: the commands built for the skills are the ones the skills follow."""
    t = texts()
    dream, verify, surfaces = t["skills/dream/SKILL.md"], t["skills/verify/SKILL.md"], t["rules/surfaces.md"]
    assert "dream --next-id" in dream and "dream --id <run-id>" in dream and "log --text" in dream
    assert "--auto --run <run-id>" in dream and "--processed <date>" in dream
    assert "resolve --observation" in verify and "--restore PATH" in verify and "~~" not in verify
    assert "--no-commit" in surfaces and "Obsidian Git is the only thing that commits in Tier 2" in surfaces
    assert "--add-produced" in t["skills/mint/SKILL.md"]
    assert "is not recorded" in t["skills/process/SKILL.md"]
