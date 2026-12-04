"""The routing eval cases are well formed (the paid run is not made here): each case names
itself, its prompt carries the routing frontmatter, each grader is a valid Skill matcher that
names an existing skill, and the scaffold is executable."""
import os
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CASES = sorted(p for p in (ROOT / "evals" / "routing").iterdir() if p.is_dir())
SKILLS = {p.name for p in (ROOT / "skills").iterdir() if (p / "SKILL.md").exists()}


def front(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    assert m, path
    return yaml.safe_load(m.group(1)), m.group(2).strip()


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_case_is_well_formed(case):
    meta = yaml.safe_load((case / "case.yaml").read_text(encoding="utf-8"))
    assert meta["name"] == case.name and meta["context"]["scaffold_script"] == "scaffold.sh"
    assert os.access(case / "scaffold.sh", os.X_OK)
    fm, body = front(case / "prompt.md")
    assert fm["tags"][0] == "routing" and fm["allowed_tools"] == ["Skill"] and body
    graders = sorted((case / "graders").glob("*.md"))
    routes = [g for g in graders if g.name.startswith("routes-to-")]
    assert len(routes) == 1, case
    for g in graders:
        gm, _ = front(g)
        assert gm["type"] == "tool_used" and gm["tool"] == "Skill"
        pat = re.compile(gm["input_match"])
        names = re.search(r"augment:\(\?:([\w|-]+)\)", gm["input_match"]).group(1).split("|")
        assert set(names) <= SKILLS, (g, names)
        if g.name.startswith("not-"):
            assert gm["min"] == 0 and gm["max"] == 0
        else:
            assert pat.search('"skill": "augment:%s"' % names[0])


def test_promote_has_routing_cases_in_three_languages_and_a_negative():
    names = {c.name for c in CASES}
    assert {"promote-dutch", "promote-french", "promote-english", "write-not-promote"} <= names
    assert (ROOT / "evals/routing/write-not-promote/graders/not-promote.md").exists()


def test_readme_counts_the_cases():
    assert f"{len(CASES)} cases" in (ROOT / "evals" / "README.md").read_text(encoding="utf-8")
