"""Conformance: a briefing's tick lines carry a middle dot by design and are not a typography defect."""
import subprocess
import sys

from conftest import SCRIPTS

CONF = str(SCRIPTS / "conformance.py")
TICK = "- [ ] Q-261204-1 r1 · hold a source · recommend approve: ruled out\n"


def run(vault):
    r = subprocess.run([sys.executable, CONF, str(vault)], capture_output=True, text=True)
    return r.stdout + r.stderr


def brief(vault, body):
    d = vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True, exist_ok=True)
    (d / "briefing-20200101.md").write_text("---\ntype: \"[[hub]]\"\nstatus: \"#current\"\n---\n# B\n\n" + body)


def test_tick_line_middle_dot_is_not_a_defect(tmp_vault):
    brief(tmp_vault, "## Your three\n" + TICK)
    assert "middle dot" not in run(tmp_vault)


def test_middle_dot_in_prose_still_is(tmp_vault):
    brief(tmp_vault, "Prose · with a dot.\n\n## Your three\n" + TICK)
    assert "middle dot" in run(tmp_vault)
