"""A vault skill whose SKILL.md carries `moved_to: <plugin>` keeps only its lessons: not packaged, not checked."""
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def make_vault(tmp_path):
    v = tmp_path / "vault"
    (v / "augment_wiki").mkdir(parents=True)
    (v / "augment_wiki" / "config.yaml").write_text("skills:\n  root: augment_skills\n", encoding="utf-8")
    s = v / "augment_skills" / "x"
    s.mkdir(parents=True)
    (s / "SKILL.md").write_text("---\nname: x\nmoved_to: archicad\ndescription: Lessons store of the archicad plugin."
                                " Not a skill to run.\n---\n\nMoved to the archicad plugin.\n", encoding="utf-8")
    (s / "MEMORY.md").write_text("---\nskill: x\n---\nLESSON: one\n", encoding="utf-8")
    return v


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)


def test_all_skips_moved(tmp_path):
    v = make_vault(tmp_path)
    r = run(str(SCRIPTS / "package_skill.py"), str(v), "--all")
    assert r.returncode == 0, r.stderr
    assert not (v / "augment_skills" / "x" / "dist").exists()


def test_check_reports_nothing_for_moved(tmp_path):
    v = make_vault(tmp_path)
    r = run(str(SCRIPTS / "package_skill.py"), str(v), "--check")
    assert r.returncode == 0, r.stderr
    assert "augment_skills/x" not in r.stdout


def test_named_moved_skill_is_refused(tmp_path):
    v = make_vault(tmp_path)
    r = run(str(SCRIPTS / "package_skill.py"), str(v), "x")
    assert r.returncode != 0 and "moved to the archicad plugin" in (r.stderr + r.stdout)


def test_skill_memory_still_resolves(tmp_path):
    v = make_vault(tmp_path)
    r = run(str(SCRIPTS / "skill_memory.py"), str(v), "get", "x")
    assert r.returncode == 0, r.stderr
    assert "LESSON: one" in r.stdout
