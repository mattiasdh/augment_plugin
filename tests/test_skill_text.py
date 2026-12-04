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
            if name.startswith("skills/promote/") and m in AA_SCRIPTS | PENDING_SCRIPTS:
                continue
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
    # language asked per promotion
    assert "Language, per promotion" in skill and "confirm or override" in skill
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
    assert "No argument" in skill and "`queued` records" in skill and "come later" in skill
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
