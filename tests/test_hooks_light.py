"""The three frequent hooks stay light: cached freshness, once-only register, capped memory."""
import importlib.util
import io
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def load(name, argv, monkeypatch):
    monkeypatch.setattr(sys, "argv", argv)
    spec = importlib.util.spec_from_file_location(name + "_t", SCRIPTS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=str(cwd), check=True, capture_output=True, text=True).stdout


@pytest.fixture
def clone(tmp_vault, tmp_path):
    """tmp_vault as a clone of a bare origin, on main."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    git(tmp_vault, "init", "-q", "-b", "main")
    git(tmp_vault, "config", "user.email", "t@example.com")
    git(tmp_vault, "config", "user.name", "t")
    git(tmp_vault, "config", "commit.gpgsign", "false")
    git(tmp_vault, "add", "-A")
    git(tmp_vault, "commit", "-q", "-m", "initial")
    git(tmp_vault, "remote", "add", "origin", str(origin))
    git(tmp_vault, "push", "-q", "origin", "main")
    return tmp_vault, origin


def advance_origin(clone_dir, origin, tmp_path):
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(origin), str(other)], check=True)
    git(other, "config", "user.email", "t@example.com")
    git(other, "config", "user.name", "t")
    (other / "new.md").write_text("x\n")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "upstream")
    git(other, "push", "-q", "origin", "main")


def run_fresh(vault, monkeypatch, capsys):
    mod = load("check_freshness", ["check_freshness.py", str(vault), "--hook"], monkeypatch)
    rc = mod.main()
    return mod, rc, capsys.readouterr().out


def test_freshness_silent_when_current(clone, monkeypatch, capsys):
    vault, _ = clone
    _, rc, out = run_fresh(vault, monkeypatch, capsys)
    assert rc == 0 and out == ""
    cache = json.loads((vault / ".git" / "augment-freshness.json").read_text())
    assert cache["state"] == "current" and isinstance(cache["checked"], (int, float))
    assert "augment-freshness" not in git(vault, "status", "--porcelain")


def test_freshness_cache_reused_within_120s(clone, monkeypatch, capsys):
    vault, _ = clone
    run_fresh(vault, monkeypatch, capsys)
    mod = load("check_freshness", ["check_freshness.py", str(vault), "--hook"], monkeypatch)
    real = mod.git
    calls = []

    def counting(*a, **k):
        calls.append(a)
        return real(*a, **k)
    monkeypatch.setattr(mod, "git", counting)
    mod.main()
    assert not [c for c in calls if c and c[0] == "fetch"]
    # An old cache forces a fresh fetch.
    p = vault / ".git" / "augment-freshness.json"
    d = json.loads(p.read_text())
    d["checked"] = time.time() - 300
    p.write_text(json.dumps(d))
    mod.main()
    assert [c for c in calls if c and c[0] == "fetch"]


def test_freshness_one_line_when_behind(clone, tmp_path, monkeypatch, capsys):
    vault, origin = clone
    advance_origin(vault, origin, tmp_path)
    _, rc, out = run_fresh(vault, monkeypatch, capsys)
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert rc == 0 and "BEHIND" in ctx and "\n" not in ctx
    # Served from the cache the second time, still one line.
    _, _, out2 = run_fresh(vault, monkeypatch, capsys)
    assert json.loads(out2)["hookSpecificOutput"]["additionalContext"] == ctx


def wf(monkeypatch, capsys, tmp_path, vault, payload, *args):
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir(exist_ok=True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    mod = load("write_flow_register", ["write_flow_register.py", *args], monkeypatch)
    import tempfile
    tempfile.tempdir = None
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    mod.main()
    return capsys.readouterr().out


def test_writeflow_fires_once_per_session(tmp_vault, tmp_path, monkeypatch, capsys):
    p = {"prompt": "please draft an email", "session_id": "s1"}
    assert "WRITE_FLOW" in wf(monkeypatch, capsys, tmp_path, tmp_vault, p, "--hook")
    assert wf(monkeypatch, capsys, tmp_path, tmp_vault, p, "--hook") == ""
    other = dict(p, session_id="s2")
    assert "WRITE_FLOW" in wf(monkeypatch, capsys, tmp_path, tmp_vault, other, "--hook")


def test_writeflow_fires_again_after_compaction(tmp_vault, tmp_path, monkeypatch, capsys):
    p = {"prompt": "write a summary", "session_id": "s1"}
    wf(monkeypatch, capsys, tmp_path, tmp_vault, p, "--hook")
    assert wf(monkeypatch, capsys, tmp_path, tmp_vault, p, "--hook") == ""
    # A startup or resume leaves the state alone; compact clears it.
    wf(monkeypatch, capsys, tmp_path, tmp_vault, {"session_id": "s1", "source": "resume"}, "--reset")
    assert wf(monkeypatch, capsys, tmp_path, tmp_vault, p, "--hook") == ""
    wf(monkeypatch, capsys, tmp_path, tmp_vault, {"session_id": "s1", "source": "compact"}, "--reset")
    assert "WRITE_FLOW" in wf(monkeypatch, capsys, tmp_path, tmp_vault, p, "--hook")


def test_memory_context_capped_at_600_words(tmp_vault, monkeypatch, capsys):
    card = tmp_vault / "augment_memory" / "card" / "tool"
    card.mkdir(parents=True)
    words = " ".join(f"word{i}" for i in range(20))
    for i in range(60):
        (card / f"card-{i:02d}.md").write_text(
            f"---\ntype: tool\nstatus: active\nscope: global\nsummary: {words}\nseen: {100 - i}\n---\nbody\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_vault))
    monkeypatch.setattr(sys, "argv", ["memory_context.py", str(tmp_vault)])
    mod = load("memory_context", ["memory_context.py", str(tmp_vault)], monkeypatch)
    mod.main()
    lines = capsys.readouterr().out.splitlines()
    cards = [l for l in lines if l.startswith("- [tool]")]
    assert 0 < len(cards) < 60
    assert sum(len(l.split()) for l in cards) <= 600
    assert "card-00" in cards[0]  # highest ranked first
    assert "memory_search.py" in lines[-1] and str(tmp_vault) in lines[-1]


def test_freshness_one_line_when_ahead(clone, monkeypatch, capsys):
    vault, _ = clone
    (vault / "local.md").write_text("x\n")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "local")
    for _ in range(2):  # fresh, then from the cache
        _, _, out = run_fresh(vault, monkeypatch, capsys)
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        assert "ahead by 1" in ctx and "\n" not in ctx


def test_freshness_one_line_when_unverified(clone, monkeypatch, capsys):
    vault, _ = clone
    git(vault, "remote", "set-url", "origin", str(vault / "no-such-remote"))
    for _ in range(2):
        _, _, out = run_fresh(vault, monkeypatch, capsys)
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        assert "UNVERIFIED" in ctx and "\n" not in ctx


def test_a_cached_behind_result_carries_the_same_exit_code_as_a_fresh_one(clone, tmp_path, monkeypatch):
    vault, origin = clone
    advance_origin(vault, origin, tmp_path)
    seen = []
    for _ in range(2):                                   # a real fetch, then the cache
        mod = load("check_freshness", ["check_freshness.py", str(vault), "--hook"], monkeypatch)
        monkeypatch.setattr(mod, "emit", lambda text, code, state="": seen.append((state, code)) or 0)
        mod.main()
    assert seen == [("behind", 1), ("behind", 1)]
