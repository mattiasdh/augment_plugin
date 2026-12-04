"""sync_source_state writes `augment:` and `wiki:` together, from the index."""
import json
import sys

import pytest

import sync_backlinks
import sync_source_state
from conftest import SOURCE_ID, NOTE_ID, SOURCE_ENTRY, write_jsonl
from hash_source import content_hash_bytes

BOM = b"\xef\xbb\xbf"
BODY = b"# Sample source\n\nInvented text.\n"


def put(vault, raw, sid=SOURCE_ID):
    (vault / sid).write_bytes(raw)


def get(vault, sid=SOURCE_ID):
    return (vault / sid).read_bytes()


def set_index(vault, entry):
    idx = vault / "augment_wiki" / "index.jsonl"
    rows = [json.loads(l) for l in idx.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [entry if r["id"] == entry["id"] else r for r in rows]
    write_jsonl(idx, rows)


def cli(mod, monkeypatch, vault, *args):
    monkeypatch.setattr(sys, "argv", [mod.__name__ + ".py", str(vault), *args])
    try:
        mod.main()
    except SystemExit as e:
        return e.code
    return 0


def test_bare_file_gets_both_lines(tmp_vault):
    put(tmp_vault, BODY)
    assert sync_source_state.sync(str(tmp_vault)) == (1, 0)
    assert get(tmp_vault) == (b'---\naugment: "#processed #linked"\n'
                              b'wiki: ["[[sample-concept]]"]\n---\n' + BODY)


def test_existing_augment_kept_and_wiki_added(tmp_vault):
    raw = b'---\ntitle: Sample\naugment: \'#processed   #linked\'\ntags: [a]\n---\n' + BODY
    put(tmp_vault, raw)
    assert sync_source_state.sync(str(tmp_vault)) == (1, 0)
    assert get(tmp_vault) == (b'---\ntitle: Sample\naugment: \'#processed   #linked\'\n'
                              b'wiki: ["[[sample-concept]]"]\ntags: [a]\n---\n' + BODY)


def test_fenced_block_without_augment_gets_it_first(tmp_vault):
    put(tmp_vault, b'---\ntitle: Sample\n---\n' + BODY)
    sync_source_state.sync(str(tmp_vault))
    assert get(tmp_vault) == (b'---\naugment: "#processed #linked"\n'
                              b'wiki: ["[[sample-concept]]"]\ntitle: Sample\n---\n' + BODY)


def test_unlinked_when_nothing_produced(tmp_vault):
    set_index(tmp_vault, dict(SOURCE_ENTRY, produced=[]))
    put(tmp_vault, BODY)
    sync_source_state.sync(str(tmp_vault))
    assert get(tmp_vault) == b'---\naugment: "#processed #unlinked"\n---\n' + BODY


def test_stale_linkage_corrected_and_wiki_removed(tmp_vault):
    set_index(tmp_vault, dict(SOURCE_ENTRY, produced=[]))
    put(tmp_vault, b'---\naugment: "#processed #linked"\nwiki: ["[[gone]]"]\n---\n' + BODY)
    assert sync_source_state.sync(str(tmp_vault)) == (1, 0)
    assert get(tmp_vault) == b'---\naugment: "#processed #unlinked"\n---\n' + BODY


def test_hash_unchanged(tmp_vault):
    for raw in (BODY, b"---\ntitle: x\n---\n" + BODY, BOM + b'augment: "#processed #unlinked"\n' + BODY,
                b'augment: "#processed #unlinked"\r\n\r\n# T\r\nbody\r\n'):
        put(tmp_vault, raw)
        before = content_hash_bytes(raw)
        sync_source_state.sync(str(tmp_vault))
        assert content_hash_bytes(get(tmp_vault)) == before


def test_crlf_and_bom_preserved(tmp_vault):
    raw = BOM + b'---\r\ntitle: Sample\r\naugment: "#processed #unlinked"\r\n---\r\n# T\r\n\r\nbody\r\n'
    put(tmp_vault, raw)
    sync_source_state.sync(str(tmp_vault))
    out = get(tmp_vault)
    assert out == (BOM + b'---\r\ntitle: Sample\r\naugment: "#processed #linked"\r\n'
                   b'wiki: ["[[sample-concept]]"]\r\n---\r\n# T\r\n\r\nbody\r\n')
    assert b"\n" not in out.replace(b"\r\n", b"")


def test_bare_crlf_bom_file_keeps_both(tmp_vault):
    raw = BOM + b'created: 2026-11-01 08:00\r\n\r\n# T\r\n\r\nbody\r\n'
    put(tmp_vault, raw)
    sync_source_state.sync(str(tmp_vault))
    out = get(tmp_vault)
    assert out == (BOM + b'---\r\naugment: "#processed #linked"\r\nwiki: ["[[sample-concept]]"]\r\n'
                   b'created: 2026-11-01 08:00\r\n---\r\n\r\n# T\r\n\r\nbody\r\n')
    assert content_hash_bytes(out) == content_hash_bytes(raw)


def test_bom_on_body_line_refused(tmp_vault, capsys):
    raw = BOM + b"# T\r\nbody\r\n"
    put(tmp_vault, raw)
    assert sync_source_state.sync(str(tmp_vault)) == (0, 1)
    assert get(tmp_vault) == raw
    assert f"REFUSED {SOURCE_ID} BOM on body line" in capsys.readouterr().out


def test_idempotent(tmp_vault):
    put(tmp_vault, BODY)
    sync_source_state.sync(str(tmp_vault))
    once = get(tmp_vault)
    assert sync_source_state.sync(str(tmp_vault)) == (0, 1)
    assert get(tmp_vault) == once


def test_consistent_line_left_byte_identical(tmp_vault):
    raw = (b"---\naugment: '#processed #linked'\n"
           b'wiki: ["[[sample-concept]]"]\n---\n' + BODY)
    put(tmp_vault, raw)
    assert sync_source_state.sync(str(tmp_vault)) == (0, 1)
    assert get(tmp_vault) == raw


@pytest.mark.parametrize("status", ["#excluded", "#to-process"])
def test_person_status_is_a_conflict_not_overwritten_but_wiki_mirrored(tmp_vault, capsys, status):
    raw = f'---\naugment: "{status}"\n---\n'.encode() + BODY
    put(tmp_vault, raw)
    assert sync_source_state.sync(str(tmp_vault)) == (1, 0)
    assert get(tmp_vault) == (f'---\naugment: "{status}"\n'.encode()
                              + b'wiki: ["[[sample-concept]]"]\n---\n' + BODY)
    assert f'CONFLICT {SOURCE_ID} augment: "{status}" vs index processed' in capsys.readouterr().out
    assert sync_source_state.sync(str(tmp_vault)) == (0, 1)   # conflict persists, nothing to write


def test_conflict_with_wiki_already_mirrored_is_unchanged(tmp_vault, capsys):
    raw = b'---\naugment: "#excluded"\nwiki: ["[[sample-concept]]"]\n---\n' + BODY
    put(tmp_vault, raw)
    assert sync_source_state.sync(str(tmp_vault)) == (0, 1)
    assert get(tmp_vault) == raw
    assert "CONFLICT" in capsys.readouterr().out


def test_other_statuses_not_touched(tmp_vault):
    for status in ("excluded", "renamed", "deleted"):
        set_index(tmp_vault, dict(SOURCE_ENTRY, status=status))
        put(tmp_vault, BODY)
        assert sync_source_state.sync(str(tmp_vault)) == (0, 0)
        assert get(tmp_vault) == BODY


def test_missing_file_and_wiki_ids_skipped(tmp_vault):
    (tmp_vault / SOURCE_ID).unlink()
    assert sync_source_state.sync(str(tmp_vault)) == (0, 0)


def test_main_prints_summary_and_dry_run_writes_nothing(tmp_vault, monkeypatch, capsys):
    put(tmp_vault, BODY)
    assert cli(sync_source_state, monkeypatch, tmp_vault, "--dry-run") == 0
    assert get(tmp_vault) == BODY
    assert "state: 1 written, 0 unchanged" in capsys.readouterr().out
    assert cli(sync_source_state, monkeypatch, tmp_vault) == 0
    assert get(tmp_vault) != BODY
    assert "state: 1 written, 0 unchanged" in capsys.readouterr().out


def test_sync_backlinks_is_a_deprecated_alias(tmp_vault, monkeypatch, capsys):
    put(tmp_vault, BODY)
    assert cli(sync_backlinks, monkeypatch, tmp_vault) == 0
    out = capsys.readouterr().out
    assert "sync_source_state.py" in out.splitlines()[0] and "deprecated" in out.splitlines()[0].lower()
    assert "state: 1 written, 0 unchanged" in out
    assert b'augment: "#processed #linked"' in get(tmp_vault)


# source_write.py set: the augment value must be one of the five forms.

def test_source_write_rejects_bad_status(tmp_vault, monkeypatch, capsys):
    import source_write
    put(tmp_vault, BODY)
    code = cli(source_write, monkeypatch, tmp_vault, "set", SOURCE_ID, "augment", "#proccessed")
    assert code not in (0, None)
    assert get(tmp_vault) == BODY
    assert "REFUSED" in capsys.readouterr().out


@pytest.mark.parametrize("value", ["#to-process", "#held", "#excluded", "#processed #linked", "#processed #unlinked"])
def test_source_write_accepts_the_five_forms(tmp_vault, monkeypatch, value):
    import source_write
    put(tmp_vault, BODY)
    assert cli(source_write, monkeypatch, tmp_vault, "set", SOURCE_ID, "augment", value) == 0
    assert f'augment: "{value}"'.encode() in get(tmp_vault)


def test_a_held_source_is_left_untouched_by_the_sync(tmp_vault, monkeypatch):
    import source_write
    other = "notes/10-19 Practice/held-backlog.md"
    put(tmp_vault, b"# Held\n\nInvented.\n", other)
    assert cli(source_write, monkeypatch, tmp_vault, "set", other, "augment", "#held") == 0
    held = get(tmp_vault, other)
    assert b'augment: "#held"' in held
    put(tmp_vault, b"---\naugment: '#processed #linked'\nwiki: [\"[[sample-concept]]\"]\n---\n" + BODY)
    assert sync_source_state.sync(str(tmp_vault)) == (0, 1)      # only the indexed source is looked at
    assert get(tmp_vault, other) == held


def test_source_write_set_leaves_other_keys_unvalidated(tmp_vault, monkeypatch):
    import source_write
    put(tmp_vault, BODY)
    assert cli(source_write, monkeypatch, tmp_vault, "set", SOURCE_ID, "assisted_by", "anything goes") == 0


def test_source_write_from_index(tmp_vault, monkeypatch, capsys):
    import source_write
    put(tmp_vault, BODY)
    assert cli(source_write, monkeypatch, tmp_vault, "set", "--from-index") == 0
    assert b'augment: "#processed #linked"' in get(tmp_vault)
    assert "state: 1 written, 0 unchanged" in capsys.readouterr().out


@pytest.mark.parametrize("value", ['"#processed"', "#processed", '"#processed #linked #extra"'])
def test_partial_processed_form_is_repaired_not_a_conflict(tmp_vault, capsys, value):
    put(tmp_vault, f"---\naugment: {value}\n---\n".encode() + BODY)
    assert sync_source_state.sync(str(tmp_vault)) == (1, 0)
    assert get(tmp_vault) == b'---\naugment: "#processed #linked"\nwiki: ["[[sample-concept]]"]\n---\n' + BODY
    assert "CONFLICT" not in capsys.readouterr().out
