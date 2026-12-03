# Ledger Reliability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every write of vault state goes through one validated writer, each hand step gets a command, renames and deletions made in Obsidian are digested nightly, and a sweep closes with one command.

**Architecture:** A data file (`schema/write-profile.json`) defines the current entry shapes; `scripts/ledger.py` builds, validates and appends entries and is imported by every writing script; the runner and the connector validate against the same profile. New thin commands (`record_rename.py`, `queue.py`, `observe.py`, `run_marker.py`, `note_record.py`, `verify_close.py`) replace hand steps; skill text is rewritten to call them.

**Tech Stack:** Python 3.9 to 3.13 (stdlib plus PyYAML, runner stdlib-only), pytest; TypeScript Cloudflare Worker, vitest.

**Spec:** `docs/superpowers/specs/2026-12-03-ledger-reliability-design.md` (approved by mdh 2026-12-03). Read it before any task; section numbers below refer to it.

**Model per task** (owner's request): each task header names the model and effort its implementer runs at; reviewers run one tier up from the implementer, the final whole-branch review on Opus.

## Global Constraints

- The ledger is never rewritten: strict on write (write profile), lenient on read (`schema/history-entry.json`, `schema/index-entry.json` unchanged).
- Python 3.9 compatible: no `match`, no `X | Y` in annotations at runtime, no 3.10+ stdlib calls. `runner_mcp.py` stays stdlib-only. No new third-party dependency.
- Every script keeps the `_cli` conventions: vault as first argument, `-h`/`--help` prints the docstring.
- Source files are written only through the hash-checked frontmatter writers (`source_write.py` logic); a script edit of a wiki note touches only the lines it names and preserves line endings and BOM.
- The plugin repository is public: no vault content in code, tests, fixtures or docs.
- Work on branch `ccr-d0dcb6af-khawrx` of `mattiasdh/augment_plugin`; never push to `main` (mdh merges). Commit messages end with the session's attribution trailer.
- Run the suite with `python3 -m pytest tests -q`; `python3 scripts/self_check.py` must print `OK`.

## Review Focus

1. **Accented and decomposed file names** (`Métré`, macOS NFD on disk vs NFC in the ledger): a rename or deletion of such a path is matched, recorded and its citations rewritten. Test in Task 6.
2. **Link forms during citation rewrite** (`[[old|label]]`, `[[old#heading]]`, `[[old]]` beside `[[old-other]]`): only exact targets change, labels and headings kept, a longer basename sharing the prefix untouched. Test in Task 6.
3. **CRLF and BOM in wiki notes and sources**: line endings and BOM survive every scripted write. Tests in Tasks 4 and 6.
4. **An interrupted append** (torn last line in `history.jsonl`, or a pending file merged twice): compaction names the line, and merging a pending file twice does not duplicate entries. Test in Task 2.
5. **A whole folder moved in Obsidian** (six files renamed at once): recorded as six renames, no exceptional-deletion signal. Test in Task 6.

---

### Task 1: Write profile and `ledger.py` core

**Model:** Opus, high effort (sets every interface later tasks use, and the legacy/strict boundary).

**Files:**
- Create: `schema/write-profile.json`, `scripts/ledger.py`
- Create: `tests/fixtures/ledger/valid/*.json`, `tests/fixtures/ledger/invalid/*.json` (one entry per file; `invalid` files carry `"_expect": ["<problem substring>"]`, stripped before validation)
- Test: `tests/test_ledger.py`

**Interfaces:**
- Produces, in `scripts/ledger.py`:
  - `PROFILE_VERSION: str` (read from the profile's `version`)
  - `class LedgerError(Exception)` with `.problems: list`
  - `infer_kind(entry: dict) -> str`: one of `source`, `wiki`, `run`, `event`, `tooling`
  - `validate(entry: dict, kind: str = None) -> list`: every problem as a string, `[]` when valid
  - `append(vault: str, entries: list) -> None`: validates all, raises `LedgerError` and writes nothing on any problem; else one write, flush, fsync; lock file `augment_wiki/.ledger.lock` (created exclusively, removed after; stale after 60 s)
  - `read_index(vault: str) -> dict` (id to last entry)
  - `source_entry(id, kind, hash, status, processed, produced, note=None, renamed_to=None) -> dict`
  - `wiki_entry(vault: str, rel: str, note: str, auto: bool = False, run: str = None, **overrides) -> dict`: from the current index entry; title falls back to the note's H1, never `""`
  - `run_marker(vault: str, op: str, ran: str, **fields) -> dict`: id `<op>-run-<ran>` plus the next free letter among ids already in the ledger
  - `QUEUE_ID_RE`, `GATE_ID_RE` (compiled regexes), `queue_id(type_: str, day: datetime.date, existing: set) -> str`

- [ ] **Step 1: Write the fixtures and failing tests**

Fixtures: valid `source`, `wiki`, `run` (with and without extra keys such as `phases`, `conformance`), `run` with a slug suffix (`comment-run-2026-11-24-some-note`), `event`, `tooling`. Invalid: wiki with `"title": ""`, wiki without `compiled_from`, source with a 7-char hash, run with `date` instead of `ran`, run whose `kind` does not match its id's op, entry without `id`.

```python
def test_valid_fixtures_pass(): every file in valid/ -> validate(e) == []
def test_invalid_fixtures_report(): every file in invalid/ -> each _expect substring in some problem
def test_append_writes_nothing_on_any_invalid(tmp_vault): append(v, [good, bad]) raises LedgerError; history.jsonl unchanged
def test_append_one_line_per_entry(tmp_vault): two good entries -> two new lines, valid JSON, file ends with "\n"
def test_run_marker_letter_suffix(tmp_vault): ledger holds verify-run-2026-12-03 -> run_marker(v,"verify","2026-12-03")["id"] == "verify-run-2026-12-03b"
def test_queue_id_new_form(): queue_id("CV", date(2026,12,3), {"CV-261203-1"}) == "CV-261203-2"
def test_regexes_accept_legacy(): QUEUE_ID_RE matches "Q-1203-1", "CV-2026-08-29-1", "Q-261203-4"; GATE_ID_RE matches "CV-2026-08-29-1", "MB-261203-2", "RM-261203-1" and not "Q-261203-1"
def test_wiki_entry_title_fallback(tmp_vault): note whose index entry has no title -> title == H1 text
```

- [ ] **Step 2: Run** `python3 -m pytest tests/test_ledger.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Write `schema/write-profile.json`** with `version: "1"` and, per kind, `required` keys with types, `enums` (`status` values for source and wiki as `reference/statuses.md` lists them), `patterns` (hash `^[0-9a-f]{8}$`, run id `^(?P<op>[a-z]+)-run-\d{4}-\d{2}-\d{2}([a-z]|-[a-z0-9-]+)?$`, wiki id `^augment_wiki/.+\.md$`), `open: true` for run (extra keys allowed), `open: false` elsewhere with an `optional` key list. Format is the builder's call within spec section 1: a plain key/type table both Python and TypeScript read without a schema library.
- [ ] **Step 4: Implement `scripts/ledger.py`** to the interfaces above. Move `apply_keywords.ledger_entry`'s index lookup into `wiki_entry`.
- [ ] **Step 5: Run** the tests. Expected: PASS. Run `python3 scripts/self_check.py`. Expected: `OK`.
- [ ] **Step 6: Commit** `FEAT: write profile and ledger.py, the one validated ledger writer`.

### Task 2: Compaction hardening and legacy replay

**Model:** Sonnet, medium effort.

**Files:**
- Modify: `scripts/compact_index.py` (`merge_pending`, `main`)
- Create: `tests/fixtures/ledger/legacy.jsonl` (synthetic lines in every legacy shape: four `verify_run` forms incl. `date`-only, `dream_run` variants, `sweep_run`, events, tooling, `renamed`/`deleted` sources; no vault content)
- Test: `tests/test_compact_index.py`

**Interfaces:**
- Consumes: `ledger.validate`, `ledger.infer_kind` (Task 1)
- Produces: `compact_index.py` exits non-zero naming `history.jsonl:<line>` on a torn line; prints `LEGACY-REFUSED <line> <problem>` for a line the legacy schema refuses (still compacted if it has an id); `merge_pending` is idempotent per pending file.

- [ ] **Step 1: Write failing tests**

```python
def test_legacy_fixture_compacts(tmp_vault): copy legacy.jsonl -> exit 0, every id present in index
def test_torn_line_named(tmp_vault): append '{"id": "x", ' -> exit != 0, stderr contains "history.jsonl:"
def test_pending_merged_once(tmp_vault): pending file merged, then the same file restored and merged again -> no duplicate line (merge records the pending file's sha in a marker line or checks content already present; builder's call)
def test_real_ledger_replay(): skip unless AUGMENT_TEST_LEDGER is set; compacting a copy of it exits 0
```

- [ ] **Step 2: Run**, expected FAIL. **Step 3: Implement.** **Step 4: Run**, expected PASS.
- [ ] **Step 5: Commit** `FIX: compact_index names torn lines, reports legacy refusals, merges pending once`.

### Task 3: Tag, alias and dismissal scripts through the ledger

**Model:** Sonnet, medium effort.

**Files:**
- Modify: `scripts/apply_keywords.py` (`ledger_entry` removed in favour of `ledger.wiki_entry`; `main` flags), `scripts/apply_aliases.py`, `scripts/dismiss_pairs.py` (`ROOT`, slug check)
- Test: `tests/test_apply_scripts.py`

**Interfaces:**
- Consumes: `ledger.append`, `ledger.wiki_entry` (Task 1)
- Produces: `apply_keywords.py <vault> [--reason R] [--run ID] [--auto] [--both] [--remove] [--record-only] a::b ...`, refusing any write without `--reason`; `apply_aliases.py` likewise; alias ledger lines carry `"prev": [<aliases before>]` (Task 5 reads it); `dismiss_pairs.py <vault> ...` with the vault as `sys.argv[1]`.

- [ ] **Step 1: Write failing tests**

```python
def test_keyword_write_requires_reason(tmp_vault): no --reason -> exit != 0, note unchanged
def test_keyword_ledger_line_written(tmp_vault): --reason "r" --run verify-run-X -> one history line, note contains "Keyword [[b]] gained", run == "verify-run-X"
def test_record_only_after_untracked_write(tmp_vault): tag already present, --record-only --reason r -> one history line, note unchanged
def test_invalid_entry_leaves_note_untouched(tmp_vault): monkeypatched profile making the entry invalid -> note bytes unchanged
def test_remove_records_keep_via_dismiss(tmp_vault): --remove --reason r -> relations_dismissed.jsonl gains a "keep" line, no hint text printed
def test_alias_line_carries_prev(tmp_vault): aliases ["A"] -> ["A","B"] -> ledger line prev == ["A"]
def test_dismiss_rejects_unknown_slug(tmp_vault): a::does-not-exist -> exit != 0, sidecar unchanged
def test_dismiss_root_is_first_arg(tmp_vault): dismiss_pairs.py <vault> --note why a::b -> writes under <vault>
```

- [ ] **Step 2: Run**, FAIL. **Step 3: Implement**: note file written only after `ledger.append` succeeds. **Step 4: Run**, PASS.
- [ ] **Step 5: Commit** `FIX: tag, alias and dismissal writes always reach the ledger`.

### Task 4: Status and backlinks together: `sync_source_state.py`, `source_write.py` validation

**Model:** Sonnet, high effort (byte-exact frontmatter writes).

**Files:**
- Create: `scripts/sync_source_state.py` (from `sync_backlinks.py`)
- Modify: `scripts/sync_backlinks.py` (thin wrapper calling `sync_source_state.main`, prints a deprecation line), `scripts/source_write.py` (`_value` validation, `--from-index`)
- Test: `tests/test_sync_source_state.py`

**Interfaces:**
- Produces: `sync_source_state.py <vault>` sets `augment:` and `wiki:` together from the index: `#processed #linked` when `produced` non-empty, `#processed #unlinked` when empty, for every source whose index status is `processed`; never creates a block holding only `wiki:`; prints `state: N written, M unchanged`. `source_write.py set` refuses an `augment` value outside `#to-process`, `#excluded`, `#processed #linked`, `#processed #unlinked`.

- [ ] **Step 1: Write failing tests**

```python
def test_bare_file_gets_both_lines(tmp_vault): processed source with no frontmatter, produced=[x] -> block holds augment: "#processed #linked" then wiki:
def test_existing_augment_kept_and_wiki_added(tmp_vault)
def test_hash_unchanged(tmp_vault): content_hash before == after
def test_crlf_and_bom_preserved(tmp_vault): CRLF+BOM file -> output still CRLF, still BOM
def test_idempotent(tmp_vault): second run -> 0 written
def test_source_write_rejects_bad_status(tmp_vault): set augment "#proccessed" -> exit != 0, file unchanged
```

- [ ] **Step 2: Run**, FAIL. **Step 3: Implement.** **Step 4: Run**, PASS; also run the existing suite.
- [ ] **Step 5: Commit** `FIX: status and backlink lines are written together from the index`.

### Task 5: `undo_run.py` reverts aliases; `ledger_guard.py` states its depth

**Model:** Sonnet, low effort.

**Files:**
- Modify: `scripts/undo_run.py` (parse alias lines, restore `prev`), `scripts/ledger_guard.py` (`losses` reports commits actually checked and missing parents)
- Test: `tests/test_undo_and_guard.py`

**Interfaces:**
- Consumes: alias ledger lines with `prev` (Task 3), `apply_aliases` write path.
- Produces: `undo_run.py <vault> <run-id>` reverts keyword and alias writes of that run and prints `NOT REVERTED: <what>` for anything else it found (mints); `ledger_guard.py` prints `checked N commits (M parents missing: shallow clone)` when applicable.

- [ ] **Step 1: Tests**: `test_undo_reverts_alias` (aliases restored to `prev`, a reverting ledger line appended), `test_undo_reports_unrevertable_mint`, `test_guard_reports_shallow` (repo made with `git clone --depth 2` of a 5-commit fixture repo).
- [ ] **Step 2: Run**, FAIL. **Step 3: Implement.** **Step 4: Run**, PASS.
- [ ] **Step 5: Commit** `FIX: undo_run reverts aliases; ledger_guard reports the depth it checked`.

### Task 6: `detect_changes.py --json` and `record_rename.py`

**Model:** Opus, high effort (the nightly digestion path, citation rewriting, deletion classes).

**Files:**
- Modify: `scripts/detect_changes.py` (`main`: new text layout, `--json`, reappeared paths, shallow notice; `likely_rename` returns all candidates)
- Create: `scripts/record_rename.py`
- Test: `tests/test_detect_changes.py`, `tests/test_record_rename.py`

**Interfaces:**
- Consumes: `ledger.append`, `ledger.source_entry`, `ledger.wiki_entry`, `ledger.read_index` (Task 1); `sync_source_state.main` (Task 4); `hash_source.content_hash`.
- Produces:
  - `detect_changes.py <vault> [--json]`. Text: `DRIFT  <id>  <old> => <new>`, `RENAME  <old> => <new>`, `RENAME (edited)  <old> => <new>`, `MISSING  <id>  candidates=<n>`, `REAPPEARED  <id>`, `NOTICE  <text>`. JSON: one object per line, `{"type": "drift"|"rename"|"missing"|"reappeared"|"notice", ...}` with `old`, `new`, `edited` (bool), `git` (bool: git shows the move), `candidates` (list).
  - `record_rename.py <vault> OLD => NEW [--edited]`, `--deleted OLD [--keep|--rebuild|--supersede]` (default keep), `--restore PATH`, `--from-detect [--auto --run ID]`.
  - `find_citing(index: dict, source_id: str) -> list` (union of `compiled_from` citations and the source's `produced`)
  - `rewrite_citations(note_path: str, old_base: str, new_base: str) -> int` (occurrences changed)
  - `exceptional(deleted_ids: list, index: dict, config: dict) -> list` (reasons; empty when not exceptional)
  - Keep marks: a deletion recorded with keep appends each citing wiki entry with `"keep_citation": [<deleted source id>, ...]` (accumulating); `--restore` appends it without that id. Task 8 reads this field.

Classes (spec section 4): exact unique hash match, or edited (>= 0.8 line overlap, unique, `git` true) are recorded by `--from-detect --auto`; several candidates, or edited without git evidence, are listed and not written; no candidate is a deletion recorded with keep. Exceptional when a declared folder or subfolder has no remaining source, or 5 or more deletions in the run, or a deleted source has citing notes; the signal names the deleting commit (`git log --diff-filter=D -1 --format=%h -- <path>`) and the line `git checkout <commit>^ -- <paths>`, and is written as a queue item through `queue.py add --type Q` once Task 7 exists (until then printed; Task 7 wires it).

- [ ] **Step 1: Write failing tests** (temporary git repo vault fixture with commits, so `git` evidence is real)

```python
def test_detect_text_old_first(tmp_repo_vault): rename a.md -> b.md -> line "RENAME  notes/a.md => notes/b.md"
def test_detect_json_fields(tmp_repo_vault): --json -> {"type":"rename","old":...,"new":...,"edited":false,"git":true}
def test_detect_reappeared(tmp_repo_vault): recorded deleted path present on disk -> REAPPEARED
def test_detect_shallow_notice(tmp_repo_vault): shallow clone, missing source with an edited candidate -> NOTICE line saying the edited-rename check is unavailable
def test_rename_records_pair_and_citations(tmp_repo_vault): old entry status renamed + renamed_to; new entry same hash/produced; citing wiki entry compiled_from repointed
def test_rename_rewrites_citation_text(tmp_repo_vault): basename change -> sources:, "Source: [[new]]" and Decisions link updated; nothing else in the note changed
def test_rewrite_link_forms(): "[[old|L]]" -> "[[new|L]]", "[[old#H]]" -> "[[new#H]]", "[[old-other]]" unchanged
def test_rewrite_skips_already_updated(tmp_repo_vault): note already says [[new]] -> 0 changed, no error
def test_rewrite_preserves_crlf_bom(tmp_repo_vault)
def test_nfd_filename_matched(tmp_repo_vault): ledger id NFC "Métré.md", disk NFD -> recorded as rename, not missing
def test_edited_rename_marks_stale(tmp_repo_vault): 85% overlap + git move -> new hash recorded, citing notes #stale
def test_ambiguous_not_written(tmp_repo_vault): two identical candidates -> listed, ledger unchanged
def test_deletion_recorded_keep(tmp_repo_vault): no candidate -> status deleted, citing notes keep a keep mark, conformance-clean (after Task 8)
def test_folder_move_six_renames_no_signal(tmp_repo_vault): move folder of 6 -> 6 renames, exceptional() == []
def test_bulk_deletion_signalled(tmp_repo_vault): delete 5 -> exceptional() names "5 or more", output contains "git checkout <sha>^ --"
def test_cited_deletion_signalled(tmp_repo_vault)
def test_restore_reactivates(tmp_repo_vault): deleted then --restore -> fresh processed entry, keep marks dropped
def test_idempotent(tmp_repo_vault): same pair twice -> second reports "already recorded", ledger unchanged
def test_auto_lines_carry_run(tmp_repo_vault): --from-detect --auto --run dream-run-X -> every written line auto true, run "dream-run-X"
```

- [ ] **Step 2: Run**, FAIL. **Step 3: Implement** `detect_changes.py` changes, then `record_rename.py`; compare paths after `unicodedata.normalize("NFC", ...)`. **Step 4: Run**, PASS; existing suite PASS.
- [ ] **Step 5: Commit** `FEAT: record_rename records renames, deletions and restores with their citations`.

### Task 7: The queue: `queue.py`, `observe.py`, gate and generator

**Model:** Sonnet, high effort.

**Files:**
- Create: `scripts/queue.py`, `scripts/observe.py`
- Modify: `scripts/gen_verify_queue.py` (`main`: keep only the live curated tail and the latest run log; merge `augment_wiki/observations.pending/*.md` into `## System observations`, deleting each merged file), `scripts/gen_relations.py:193` (`QUEUE_ITEM` uses `ledger.GATE_ID_RE`; held items not outstanding), `scripts/gen_briefing.py` (ids via `ledger.QUEUE_ID_RE`), `scripts/bug_signal.py` (`message`: points to `observe.py`, and tells a subagent to report in its result), `scripts/record_rename.py` (exceptional signal through `queue.py add`)
- Test: `tests/test_queue.py`

**Interfaces:**
- Consumes: `ledger.queue_id`, `ledger.QUEUE_ID_RE`, `ledger.GATE_ID_RE` (Task 1)
- Produces:
  - `queue.py <vault> add --type T --text TEXT --ask ACTION` (prints the new id), `hold ID --note N`, `resolve ID --note N`, `list` (live items, one per line), `archive [--all-resolved]`
  - Item line format in the live tail: `- <ID> | <text> | <ask>` followed by stamped notes `**YYYY-MM-DD (VERIFY, person):** <note>`; resolve moves the item, plus `**Resolved YYYY-MM-DD:** <note>`, to `augment_wiki/verify-queue.archive.md` (append, newest last).
  - `archive --all-resolved` moves every struck (`~~...~~`) item and struck System observation, legacy included.
  - `observe.py <vault> add --where W --what X --fix F` writes `augment_wiki/observations.pending/<YYYYMMDDHHMMSS>-<6 hex>.md`.

- [ ] **Step 1: Write failing tests**

```python
def test_add_assigns_new_form_id(tmp_vault): add --type Q -> "Q-YYMMDD-1"; second -> "-2"
def test_hold_keeps_item_live(tmp_vault)
def test_resolve_moves_to_archive(tmp_vault): live list no longer has it; archive ends with it and its resolution
def test_archive_all_resolved_legacy(tmp_vault): fixture tail with 3 struck + 2 open legacy items -> 2 remain, 3 in archive, no open item lost
def test_generator_preserves_live_tail_only(tmp_vault)
def test_observation_merged_once(tmp_vault): observe add -> after generator, item in System observations, pending file gone; second run no duplicate
def test_gate_ignores_q_and_held(tmp_vault): open Q- item -> gate open; open CV- item -> gate closed; held CV- item -> gate open
def test_bug_signal_points_to_observe(): message(...) contains "observe.py" and not "verify-queue.md"
```

- [ ] **Step 2: Run**, FAIL. **Step 3: Implement.** **Step 4: Run**, PASS.
- [ ] **Step 5: Commit** `FEAT: queue.py and observe.py own the curated queue; one id grammar`.

### Task 8: Conformance defects for retired citations

**Model:** Sonnet, medium effort.

**Files:**
- Modify: `scripts/conformance.py` (the `sources:`/`compiled_from` block near line 675-705 and the `augment:` advisory near line 543)
- Test: `tests/test_conformance_retired.py`

**Interfaces:**
- Consumes: deletion keep marks as Task 6 writes them (a `keep_citation: ["<source id>"]` field on the citing wiki entry; Task 6 owns the field, this task reads it).
- Produces: `DEFECT` for a `compiled_from` citing a `renamed` source; `DEFECT` for one citing a `deleted` source without a keep mark; the advisory for a status mismatch ends with `fix: sync_source_state.py`.

- [ ] **Step 1: Tests**: `test_renamed_citation_is_defect`, `test_deleted_without_keep_is_defect`, `test_deleted_with_keep_is_clean`, `test_status_advisory_names_fix`.
- [ ] **Step 2: Run**, FAIL. **Step 3: Implement.** **Step 4: Run**, PASS.
- [ ] **Step 5: Commit** `FIX: conformance fails on citations of retired sources`.

### Task 9: Run markers, note records, runner, restyle, and `verify_close.py`

**Model:** Sonnet, high effort.

**Files:**
- Create: `scripts/run_marker.py`, `scripts/note_record.py`, `scripts/verify_close.py`
- Modify: `scripts/runner_mcp.py` (`tool_append_history` validates with the profile; stdlib-only, so it imports `ledger.py`, which must itself stay stdlib-only), `scripts/restyle_queue.py` (history writes through `ledger.append`)
- Test: `tests/test_close_and_markers.py`

**Interfaces:**
- Consumes: `ledger.run_marker`, `ledger.append`, `ledger.source_entry`, `ledger.wiki_entry`; `queue.py archive`; `sync_source_state.main`; conformance's exit code (non-zero on a defect).
- Produces:
  - `run_marker.py <vault> <op> [--ran DATE] [--field k=v ...] [--phases JSON]` (prints the id)
  - `note_record.py <vault> source|wiki ...` building one entry with the Task 1 builders and appending it (flags mirror the builder parameters)
  - `verify_close.py <vault> --summary S [--branch main] [--trailer TEXT] [--accept-defect TEXT ...] [--no-push]`, steps in spec section 5 order: freshness, regenerate and conformance (stop on defect unless each is accepted), archive resolved, marker, compact, commit `VERIFY YYYY-MM-DD: <S>` with the trailer, push with up to 4 fetch-merge retries. A clean tree after regeneration commits nothing.

- [ ] **Step 1: Write failing tests** (temporary vault as a git repo with a bare remote)

```python
def test_runner_refuses_invalid_entry(tmp_vault): tool_append_history({"entries":[{"id":"x"}]}) -> REFUSED, file unchanged
def test_run_marker_cli_one_shape(tmp_vault): -> kind verify_run, ran present, no "date"
def test_close_stops_on_defect_before_marker(tmp_repo_vault): seeded defect -> exit != 0, no verify_run line, no commit
def test_close_accept_defect_recorded(tmp_repo_vault): --accept-defect "x: reason" -> marker carries it, commit made
def test_close_pushes_branch(tmp_repo_vault): remote branch advanced; message starts "VERIFY "
def test_close_retries_after_reject(tmp_repo_vault): remote gets a commit first -> merged and pushed
def test_close_nothing_to_commit(tmp_repo_vault)
def test_restyle_writes_valid_lines(tmp_vault)
```

- [ ] **Step 2: Run**, FAIL. **Step 3: Implement.** **Step 4: Run**, PASS.
- [ ] **Step 5: Commit** `FEAT: run_marker, note_record and verify_close; runner validates appends`.

### Task 10: Connector validation and parity

**Model:** Sonnet, high effort.

**Files:**
- Create: `connector/src/profile.ts`
- Modify: `connector/src/write.ts` (`appendHistory` and the `source_callout` pending entry validated), `connector/src/mcp.ts` (`activate` output prints `write profile v<version>`), `connector/tsconfig.json` (JSON import of `../schema/write-profile.json`, bundled by wrangler)
- Test: `connector/test/profile.test.ts`

**Interfaces:**
- Consumes: `schema/write-profile.json`, `tests/fixtures/ledger/{valid,invalid}` (Task 1).
- Produces: `validateEntry(entry: unknown): string[]`, `PROFILE_VERSION: string`; `appendHistory` throws `Refused` listing every problem, nothing parked.

- [ ] **Step 1: Tests**: `parity: every valid fixture -> []`, `parity: every invalid fixture -> each _expect substring present`, `appendHistory refuses a wiki entry without compiled_from and parks nothing`, `comment_run entry from source_callout validates`, `activate prints the profile version`.
- [ ] **Step 2: Run** `cd connector && npm test`, FAIL. **Step 3: Implement.** **Step 4: Run** `npm test` and `npm run typecheck`, PASS.
- [ ] **Step 5: Commit** `FEAT: connector validates ledger entries against the shared write profile`.

### Task 11: Skills, reference and docs name the commands

**Model:** Opus, medium effort (rule text; must keep the skills' duties and register).

**Files:**
- Modify: `skills/verify/SKILL.md` (renames/deletions step, batch apply commands with flags, queue edits, close), `skills/dream/SKILL.md` (drift phase records renames, deletions and restores with `record_rename.py --from-detect --auto --run`, exceptional deletions signalled; the "missing file is queued" rule replaced per spec section 4; run marker via `run_marker.py`; status via `sync_source_state.py`; queue via `queue.py`/`observe.py`; the undo claim; "four files in rules/"), `skills/process/SKILL.md` and `skills/mint/SKILL.md` (`note_record.py`; no hand status tag), `reference/statuses.md` ("Renames and deletions"), `reference/scope-and-index.md` (run markers), `rules/surfaces.md` (rows naming these operations, Tier 2 via `run_script`), `docs/architecture.md`
- Test: `tests/test_skill_text.py`

**Interfaces:**
- Consumes: every command name and flag from Tasks 3 to 9, exactly as their Interfaces blocks give them.

- [ ] **Step 1: Write failing tests**

```python
def test_no_hand_ledger_instructions(): no SKILL.md or reference file instructs appending to history.jsonl or editing verify-queue.md by hand (grep for "append", "history.jsonl", "edit the queue" near imperative verbs; allow-list the explanatory mentions)
def test_named_scripts_exist(): every scripts/<name>.py mentioned in skills/ and reference/ exists (extend self_check.py instead if simpler)
def test_dream_missing_rule_replaced(): skills/dream/SKILL.md no longer contains "never resolved by the cycle"
```

- [ ] **Step 2: Run**, FAIL. **Step 3: Rewrite** the text; keep each skill's existing structure and length budget (net growth of any SKILL.md at most 10%). **Step 4: Run**, PASS; `self_check.py` OK.
- [ ] **Step 5: Commit** `DOCS: skills and reference call the ledger commands instead of hand steps`.

### Task 12: Release and rehearsal

**Model:** Sonnet, medium effort; then the whole-branch review on Opus, high effort.

**Files:**
- Modify: `CHANGELOG.md` (one dated entry, release checklist naming `wrangler deploy` for the connector and vault adoption), `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` (version per the CHANGELOG convention at the release date; a second release on 2026-12-03 is `2026.12.3-revA`)

- [ ] **Step 1: Rehearse** on a scratch copy of the vault (`git clone /home/user/memos /tmp/claude-0/rehearsal`, never the real vault): `detect_changes.py --json`; `record_rename.py --from-detect --auto --run rehearsal-run-1`; `conformance.py` (expect the two September stale citations as defects before, none after recording them); `queue.py archive --all-resolved` (live items unchanged in count); `verify_close.py --summary rehearsal --no-push`. Expected: every command exits 0 at the end, conformance clean.
- [ ] **Step 2: Run** `AUGMENT_TEST_LEDGER=/home/user/memos/augment_wiki/history.jsonl python3 -m pytest tests -q`, `python3 scripts/self_check.py`, `cd connector && npm test && npm run typecheck`. Expected: all pass.
- [ ] **Step 3: Write** the CHANGELOG entry and bump versions. **Step 4: Commit and push** `RELEASE: ledger reliability` to `ccr-d0dcb6af-khawrx`.
- [ ] **Step 5: Whole-branch review** (Opus): spec coverage, Review Focus items, no vault content in the repository.

### After merge (main session, in the vault, with mdh)

Not a build task: once mdh has merged the branch and redeployed the connector, run in `/home/user/memos`: `record_rename.py` for the two stale September citations conformance names, `queue.py archive --all-resolved`, set `plugin_version` in `augment_wiki/config.yaml`, then `verify_close.py`.
