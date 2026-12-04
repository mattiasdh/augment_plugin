"""Conformance: a briefing's tick lines carry a middle dot by design (only that separator is exempt); the owner's notes in Your three are not judged."""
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


def test_a_tick_line_with_an_em_dash_is_still_flagged(tmp_vault):
    brief(tmp_vault, "## Your three\n- [ ] Q-261204-1 r1 · hold a source — now · recommend approve: ruled out\n")
    out = run(tmp_vault)
    assert "em dash" in out and "middle dot" not in out


def test_a_tick_line_with_an_unpaired_en_dash_is_still_flagged(tmp_vault):
    brief(tmp_vault, "## Your three\n- [ ] Q-261204-1 r1 · hold a source – now · recommend approve: ruled out\n")
    assert "unpaired en dash" in run(tmp_vault)


def test_the_owners_note_under_a_tick_is_not_judged(tmp_vault):
    brief(tmp_vault, "## Your three\n" + TICK + "  - fine · but later — or not\n\nA free note · of mine.\n")
    out = run(tmp_vault)
    assert "middle dot" not in out and "em dash" not in out


def test_prose_after_the_section_is_still_judged(tmp_vault):
    brief(tmp_vault, "## Your three\n" + TICK + "\n## Next\nProse · here.\n")
    assert "middle dot" in run(tmp_vault)
