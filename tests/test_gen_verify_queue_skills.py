"""The queue's generated Skills section flags lessons newer than the references, but not for a moved skill or a memory that only records what was promoted."""
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
FLAG = "lessons newer than the references"


def make_vault(tmp_path, skills):
    """`skills` maps a folder name to (SKILL.md frontmatter extra, MEMORY.md body)."""
    v = tmp_path / "vault"
    (v / "augment_wiki").mkdir(parents=True)
    (v / "augment_wiki" / "config.yaml").write_text("skills:\n  root: augment_skills\n", encoding="utf-8")
    (v / "augment_wiki" / "index.jsonl").write_text("", encoding="utf-8")
    for name, (extra, body) in skills.items():
        s = v / "augment_skills" / name
        s.mkdir(parents=True)
        (s / "SKILL.md").write_text(f"---\nname: {name}\n{extra}description: A skill.\n---\n\nBody.\n", encoding="utf-8")
        (s / "MEMORY.md").write_text(f"---\nskill: {name}\nupdated: 2026-12-01\n---\n{body}\n", encoding="utf-8")
        (s / "CHANGELOG.md").write_text("- 2026-11-01 first version\n", encoding="utf-8")
    return v


def skills_lines(v):
    r = subprocess.run([sys.executable, str(SCRIPTS / "gen_verify_queue.py"), str(v)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    text = (v / "augment_wiki" / "verify-queue.md").read_text(encoding="utf-8")
    sec = text.split("## Skills (generated)", 1)[1].split("\n## ", 1)[0]
    return {l.split("`")[1]: l for l in sec.splitlines() if l.startswith("- `")}


def test_live_skill_with_new_lesson_is_flagged(tmp_path):
    v = make_vault(tmp_path, {"live": ("", "LESSON: one")})
    assert FLAG in skills_lines(v)["live"]


def test_moved_skill_is_listed_without_flag(tmp_path):
    v = make_vault(tmp_path, {"x": ("moved_to: archicad\n", "LESSON: one")})
    line = skills_lines(v)["x"]
    assert "MEMORY.md 1 line(s)" in line and "updated 2026-12-01" in line
    assert FLAG not in line


def test_memory_with_only_promoted_lines_is_not_flagged(tmp_path):
    v = make_vault(tmp_path, {"p": ("", "PROMOTED (2026-11-20): moved into references/ifc.md")})
    line = skills_lines(v)["p"]
    assert "MEMORY.md 1 line(s)" in line
    assert FLAG not in line


def test_promoted_line_beside_a_new_lesson_still_flags(tmp_path):
    v = make_vault(tmp_path, {"q": ("", "PROMOTED (2026-11-20): done\nLESSON: fresh")})
    assert FLAG in skills_lines(v)["q"]


def test_missing_pyyaml_exits_with_one_actionable_line(tmp_path):
    """A python3 without PyYAML must stop with one line naming the interpreter, not a traceback."""
    (tmp_path / "yaml.py").write_text("raise ImportError('no yaml here')\n", encoding="utf-8")
    code = f"import sys; sys.path.insert(0, {str(tmp_path)!r}); sys.path.insert(1, {str(SCRIPTS)!r}); import _gen_util"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 1
    assert "Traceback" not in r.stderr
    assert r.stderr.strip() == (f"PyYAML missing for {sys.executable}: "
                                f"run '{sys.executable} -m pip install --user pyyaml'")
