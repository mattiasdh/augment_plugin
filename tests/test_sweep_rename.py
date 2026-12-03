"""`verify` became `sweep`: names, commands, markers and routing. Old command names and the old marker kind keep working for one release."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import ledger
from conftest import commit, git, write_jsonl
from test_close_and_markers import close, closable, markers  # noqa: F401  (closable is a fixture)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def run_script(name, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)], capture_output=True, text=True)


def history_with(v, entries):
    p = v / "augment_wiki" / "history.jsonl"
    lines = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    write_jsonl(p, lines + entries)


def auto_write(run, slug):
    return {"id": f"augment_wiki/concept/{slug}.md", "kind": "keyword", "auto": True, "run": run,
            "note": "Keyword [[x]] gained"}


def test_old_names_still_work_with_deprecation(tmp_vault):
    r = run_script("verify_queue.py", tmp_vault, "add", "--type", "Q", "--text", "a question", "--ask", "decide")
    assert r.returncode == 0, r.stderr
    assert r.stderr.strip().count("\n") == 0 and "sweep_queue.py" in r.stderr and "verify_queue.py" in r.stderr
    new = run_script("sweep_queue.py", tmp_vault, "list")
    assert new.returncode == 0 and new.stderr == ""
    assert "a question" in new.stdout
    r = run_script("verify_close.py", tmp_vault)          # no --summary: the same refusal as the new name
    assert r.returncode == run_script("sweep_close.py", tmp_vault).returncode == 2
    assert r.stderr.count("sweep_close.py") >= 1 and "verify_close.py" in r.stderr
    assert "deprecat" in (SCRIPTS / "verify_queue.py").read_text().lower() or "next release" in (SCRIPTS / "verify_queue.py").read_text()
    assert "next release" in (SCRIPTS / "verify_close.py").read_text()


def test_close_writes_sweep_run(closable):  # noqa: F811
    r = close(closable, "--no-push")
    assert r.returncode == 0, r.stdout + r.stderr
    (m,) = markers(closable)                                  # kind sweep_run
    assert m["kind"] == "sweep_run" and m["id"].startswith("sweep-run-")
    assert markers(closable, "verify_run") == []
    msg = git(closable, "log", "-1", "--format=%s").strip()
    assert re.fullmatch(r"SWEEP \d{4}-\d{2}-\d{2}: weekly sweep", msg)


def test_sweep_kinds_names_both():
    assert ledger.SWEEP_KINDS == ("verify_run", "sweep_run")


@pytest.mark.parametrize("kind", ledger.SWEEP_KINDS)
def test_last_sweep_reads_both_kinds(tmp_vault, kind):
    op = kind[:-4]
    history_with(tmp_vault, [auto_write("dream-run-2026-12-01", "before"),
                             {"id": f"{op}-run-2026-12-02", "kind": kind, "ran": "2026-12-02"},
                             auto_write("dream-run-2026-12-03", "after")])
    # the queue generator lists only what came after the marker
    r = run_script("gen_verify_queue.py", tmp_vault)
    assert r.returncode == 0, r.stderr
    text = (tmp_vault / "augment_wiki" / "verify-queue.md").read_text(encoding="utf-8")
    assert "after" in text.split("Every write DREAM made", 1)[1] and "`before`" not in text
    # conformance's advisory counts one write since the last recorded sweep, and names it
    r = run_script("conformance.py", tmp_vault)
    out = r.stdout + r.stderr
    assert "1 autonomous write(s) across 1 run(s) since the last recorded sweep (" + f"{op}-run-2026-12-02" in out, out


def test_dispatcher_routes_sweep():
    text = (ROOT / "skills" / "wiki" / "SKILL.md").read_text(encoding="utf-8")
    assert "| the weekly sweep | `sweep` |" in text
    assert "dream and sweep," in text
    assert (ROOT / "skills" / "sweep" / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: sweep\n")
    desc = re.search(r"^description: (.*)$", (ROOT / "skills" / "sweep" / "SKILL.md").read_text(encoding="utf-8"), re.M).group(1)
    assert len(desc) <= 300 and "weekly sweep" in desc[:80]
    for case in ("sweep-queue", "sweep-weekly", "sweep-audit"):
        g = (ROOT / "evals" / "routing" / case / "graders" / "routes-to-sweep.md").read_text(encoding="utf-8")
        assert "augment:(?:sweep|wiki)" in g
    assert not list((ROOT / "evals").glob("**/verify-*"))


def test_no_skill_named_verify():
    assert not (ROOT / "skills" / "verify").exists()
    for d in ("skills", "reference", "rules", "docs"):
        for p in (ROOT / d).glob("*.md" if d != "skills" else "*/*.md"):
            assert "/augment:verify" not in p.read_text(encoding="utf-8"), p
    assert "augment:verify" not in (ROOT / "README.md").read_text(encoding="utf-8")


def test_no_bare_verify_skill_name_in_routing_text():
    bare = re.compile(r"(?<![\w-])`?verify`?(?![\w-])")
    for p in (ROOT / "skills").glob("*/SKILL.md"):
        desc = re.search(r"^description: (.*)$", p.read_text(encoding="utf-8"), re.M).group(1)
        assert not bare.search(desc), (p, bare.search(desc).group(0))
    wiki = (ROOT / "skills" / "wiki" / "SKILL.md").read_text(encoding="utf-8")
    for line in wiki.splitlines():
        if line.startswith(("Routes to", "|")) or "decision at" in line:
            assert not bare.search(line), line
