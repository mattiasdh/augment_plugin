"""Shared fixtures for the plugin's tests.

`tmp_vault` is a minimal vault in a temporary directory: a ledger and its index
holding one source and the one wiki note compiled from it, a minimal config, and
the note itself. `tmp_repo_vault` is the same vault as a git repository with one
commit, its source long enough for the edited-rename check and its ledger hashes
real, so tests that move or delete files get real git evidence. Every name in it is invented; the repository is public, so no
fixture carries real vault content. Later tests extend what they need from here.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

SOURCE_ID = "notes/10-19 Practice/sample-source.md"
NOTE_ID = "augment_wiki/concept/sample-concept.md"

SOURCE_ENTRY = {"id": SOURCE_ID, "kind": "note", "hash": "0a1b2c3d", "status": "processed",
                "processed": "2026-11-20", "produced": [NOTE_ID]}
NOTE_ENTRY = {"id": NOTE_ID, "type": "concept", "kind": "principle",
              "title": "Sample concept holds for the fixture", "status": "#current",
              "compiled": "2026-11-20", "compiled_from": [{"source": SOURCE_ID, "hash": "0a1b2c3d"}],
              "flags": 0}

CONFIG = """contract_version: "2026-12-01"
house_language: en
author: tester
scope:
  ignore:
    - notes/_inbox
  rules:
    - path: "notes/10-19 Practice"
      in_scope: true
      default: "#to-process"
"""

NOTE = """---
type: "[[concept]]"
kind: "[[principle]]"
status: "#current"
generated:
  by: augment/claude-code
  at: 2026-11-20 09:15
sources: ["[[sample-source]]"]
---
# Sample concept holds for the fixture

A body paragraph for the fixture note.

## Links
- related [[another-concept]]
  Why: the fixture needs one link.
  Source: [[sample-source]]
"""


def write_jsonl(path, entries):
    path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8")


@pytest.fixture
def tmp_vault(tmp_path):
    v = tmp_path / "vault"
    wiki = v / "augment_wiki"
    (wiki / "concept").mkdir(parents=True)
    (v / "notes" / "10-19 Practice").mkdir(parents=True)
    (v / SOURCE_ID).write_text("# Sample source\n\nInvented text.\n", encoding="utf-8")
    (wiki / "config.yaml").write_text(CONFIG, encoding="utf-8")
    write_jsonl(wiki / "history.jsonl", [SOURCE_ENTRY, NOTE_ENTRY])
    write_jsonl(wiki / "index.jsonl", [SOURCE_ENTRY, NOTE_ENTRY])
    (v / NOTE_ID).write_text(NOTE, encoding="utf-8")
    return v


REPO_SOURCE_TEXT = "# Sample source\n\n" + "".join(
    f"Invented line {n} about the timber frame of the fixture.\n" for n in range(1, 21))


def git(cwd, *args):
    """Run git in `cwd`, failing the test on error; returns stdout."""
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True,
                          text=True).stdout


def commit(vault, message="change"):
    """Stage everything in the vault and commit it."""
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", message)


@pytest.fixture
def tmp_repo_vault(tmp_vault):
    from hash_source import content_hash
    (tmp_vault / SOURCE_ID).write_text(REPO_SOURCE_TEXT, encoding="utf-8")
    h = content_hash(str(tmp_vault / SOURCE_ID))
    src = dict(SOURCE_ENTRY, hash=h)
    note = dict(NOTE_ENTRY, compiled_from=[{"source": SOURCE_ID, "hash": h}])
    wiki = tmp_vault / "augment_wiki"
    write_jsonl(wiki / "history.jsonl", [src, note])
    write_jsonl(wiki / "index.jsonl", [src, note])
    git(tmp_vault, "init", "-q")
    git(tmp_vault, "config", "user.email", "t@example.com")
    git(tmp_vault, "config", "user.name", "t")
    git(tmp_vault, "config", "commit.gpgsign", "false")
    commit(tmp_vault, "initial")
    return tmp_vault


@pytest.fixture(autouse=True)
def _no_gitlab(monkeypatch, request):
    """No test reaches gitlab.com: promote_status's default fetcher raises as if offline.
    The tests of the fetcher itself (named `test_default_fetcher_*`) stub what it calls instead."""
    if request.node.name.startswith("test_default_fetcher"):
        return
    try:
        import promote_status
    except ImportError:
        return

    def offline(iid, timeout=20):
        raise RuntimeError("offline in tests")
    monkeypatch.setattr(promote_status, "gitlab_api", offline)
