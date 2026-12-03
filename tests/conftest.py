"""Shared fixtures for the plugin's tests.

`tmp_vault` is a minimal vault in a temporary directory: a ledger and its index
holding one source and the one wiki note compiled from it, a minimal config, and
the note itself. Every name in it is invented; the repository is public, so no
fixture carries real vault content. Later tests extend what they need from here.
"""
import json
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
