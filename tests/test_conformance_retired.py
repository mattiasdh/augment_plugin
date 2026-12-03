"""Conformance fails on a wiki note citing a retired (renamed or deleted) source."""
import json
import subprocess
import sys
from pathlib import Path

from conftest import NOTE_ID, SOURCE_ID, SCRIPTS, write_jsonl

CONF = str(SCRIPTS / "conformance.py")


def run(vault):
    r = subprocess.run([sys.executable, CONF, str(vault)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def retire(vault, status, keep=False, **extra):
    wiki = vault / "augment_wiki"
    rows = [json.loads(l) for l in (wiki / "index.jsonl").read_text().splitlines() if l.strip()]
    for r in rows:
        if r["id"] == SOURCE_ID:
            r["status"] = status
            r.update(extra)
        if r["id"] == NOTE_ID and keep:
            r["keep_citation"] = [SOURCE_ID]
    write_jsonl(wiki / "index.jsonl", rows)
    write_jsonl(wiki / "history.jsonl", rows)
    (vault / SOURCE_ID).unlink()


def test_clean_baseline(tmp_vault):
    code, out = run(tmp_vault)
    assert "retired" not in out


def test_renamed_citation_is_defect(tmp_vault):
    retire(tmp_vault, "renamed", renamed_to="notes/10-19 Practice/new-name.md")
    code, out = run(tmp_vault)
    assert code == 1
    line = [l for l in out.splitlines() if "renamed" in l and NOTE_ID in l]
    assert len(line) == 1 and SOURCE_ID in line[0] and "record_rename.py" in line[0]
    assert "not a source file" not in out


def test_deleted_without_keep_is_defect(tmp_vault):
    retire(tmp_vault, "deleted")
    code, out = run(tmp_vault)
    assert code == 1
    line = [l for l in out.splitlines() if "deleted" in l and NOTE_ID in l]
    assert len(line) == 1 and "--deleted" in line[0] and "--keep|--rebuild|--supersede" in line[0]
    assert "not a source file" not in out


def test_deleted_with_keep_is_clean(tmp_vault):
    retire(tmp_vault, "deleted", keep=True)
    code, out = run(tmp_vault)
    # the fixture's own unrelated dangling link is the only defect left
    assert "retired source" not in out and "not a source file" not in out and "diverges" not in out


def test_status_advisory_names_fix(tmp_vault):
    code, out = run(tmp_vault)
    adv = [l for l in out.splitlines() if "source's augment: does not" in l]
    assert adv and all(l.endswith("fix: sync_source_state.py") for l in adv)


# ---- the printed repair works ----

def fix_args(out, marker):
    """The argv of the printed fix command on the single DEFECT line holding `marker`."""
    import shlex
    line = [l for l in out.splitlines() if "retired source" in l and marker in l]
    assert len(line) == 1, out
    return shlex.split(line[0].split("fix: ", 1)[1])[1:]


def rename_fixture(vault, hops):
    """The sample source renamed through `hops` new names; the note still cites the first."""
    wiki = vault / "augment_wiki"
    rows = [json.loads(l) for l in (wiki / "index.jsonl").read_text().splitlines() if l.strip()]
    ids = [SOURCE_ID] + [f"notes/10-19 Practice/moved-{n}.md" for n in range(hops)]
    src = next(r for r in rows if r["id"] == SOURCE_ID)
    out = [r for r in rows if r["id"] != SOURCE_ID]
    for n, i in enumerate(ids):
        last = n == len(ids) - 1
        e = dict(src, id=i, status="processed" if last else "renamed")
        if not last:
            e["renamed_to"] = ids[n + 1]
        out.append(e)
    (vault / f"notes/10-19 Practice/moved-{hops - 1}.md").write_text("# Sample source\n\nInvented text.\n")
    (vault / SOURCE_ID).unlink()
    write_jsonl(wiki / "index.jsonl", out)
    write_jsonl(wiki / "history.jsonl", out)


def run_fix(vault, args):
    r = subprocess.run([sys.executable, str(SCRIPTS / "record_rename.py"), *args],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def test_renamed_fix_command_works(tmp_vault):
    rename_fixture(tmp_vault, 1)
    _, out = run(tmp_vault)
    args = fix_args(out, "renamed")
    assert args[0] == str(tmp_vault)
    code, fixed = run_fix(tmp_vault, args)
    assert code == 0, fixed
    code, out = run(tmp_vault)
    assert "retired source" not in out
    code, again = run_fix(tmp_vault, args)
    assert code == 0 and "nothing to repoint" in again


def test_two_hop_chain_ends_clean(tmp_vault):
    rename_fixture(tmp_vault, 2)
    _, out = run(tmp_vault)
    code, fixed = run_fix(tmp_vault, fix_args(out, "renamed"))
    assert code == 0, fixed
    assert "moved-1.md" in fixed
    _, out = run(tmp_vault)
    assert "retired source" not in out


def test_deleted_fix_command_works_on_legacy_deletion(tmp_vault):
    retire(tmp_vault, "deleted")          # recorded deleted, no keep mark: the legacy state
    _, out = run(tmp_vault)
    args = fix_args(out, "deleted")
    args[-1:] = ["--keep"]                # the printed `--keep|--rebuild|--supersede`, choose keep
    code, fixed = run_fix(tmp_vault, args)
    assert code == 0, fixed
    _, out = run(tmp_vault)
    assert "retired source" not in out
    code, again = run_fix(tmp_vault, args)
    assert code == 0 and "already recorded" in again


def test_repoint_dead_end_refused(tmp_vault):
    retire(tmp_vault, "renamed", renamed_to="notes/10-19 Practice/nowhere.md")
    code, out = run_fix(tmp_vault, [str(tmp_vault), "--repoint", SOURCE_ID])
    assert code == 1 and "dead-ends" in out


def test_repoint_with_differing_hash_closes_clean(tmp_vault):
    rename_fixture(tmp_vault, 1)
    wiki = tmp_vault / "augment_wiki"
    rows = [json.loads(l) for l in (wiki / "index.jsonl").read_text().splitlines() if l.strip()]
    for r in rows:
        if r["id"].endswith("moved-0.md"):
            r["hash"] = "ffffffff"          # the live source changed after the note was compiled
    write_jsonl(wiki / "index.jsonl", rows)
    write_jsonl(wiki / "history.jsonl", rows)
    _, out = run(tmp_vault)
    code, fixed = run_fix(tmp_vault, fix_args(out, "renamed"))
    assert code == 0 and "marked #stale" in fixed, fixed
    _, out = run(tmp_vault)
    assert "retired source" not in out and "index/status divergence" not in out, out
