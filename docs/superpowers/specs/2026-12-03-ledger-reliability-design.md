# Ledger reliability: one validated writer for the vault's state

Date: 2026-12-03. Owner: mdh. Project 1 of 4 (reliability, then shared rules core, then cost and speed, then promotion to aa).

## Intent

The augment vault's state lives in an append-only ledger (`augment_wiki/history.jsonl`, compacted into `index.jsonl`) and a sweep queue (`augment_wiki/verify-queue.md`). Today much of that state is written by Claude by hand, or by scripts that each build their own JSON with no shared checks. The result is a recurring class of errors, all observed in the vault:

- source renames recorded as hand-written JSON (12 times since August), with the citing notes' `compiled_from` repointed by hand or not at all: two wiki notes still cite paths retired on 2026-09-03 and conformance reports "clean";
- harvested memos left with a `wiki:` frontmatter line and no `augment:` line (5 of the last 5 harvests), because `sync_backlinks.py` creates the half-state and the status tag is a separate hand step;
- tag and alias writes that skip the ledger unless `--reason` is passed, with no way to record them afterwards;
- run markers in 4 (`verify_run`) and 12+ (`dream_run`) shapes;
- a hand-edited queue tail that keeps 89 resolved items against its own rule, three queue-id grammars, and a batch gate (`gen_relations.py:193`) that never fires because it matches only one of them;
- `detect_changes.py` output whose two-space `-> NEW  OLD` layout produced a reversed rename on 2026-12-03.

The fix is to make every write of vault state go through one validated writer, and to give each hand step a command. Two purely mechanical sequences, recording a rename and closing a sweep, become single commands.

Evidence: a read-only audit of 2026-12-03 (a 19-row table of hand steps and script gaps, each marked proven or inferred); it quotes vault content, so it is kept with the owner rather than in this public repository. The item numbers below refer to it.

## Goals

1. Every new ledger line, from any surface (scripts, the Tier 2 runner's `append_history`, the connector's `append_history`), is built or checked against one definition of the current entry shapes, and refused if malformed.
2. No skill instructs Claude to hand-write JSON into `history.jsonl`, `index.jsonl` or the queue for any of the operations in scope.
3. Renames made outside Claude, mostly in Obsidian, are digested by the nightly run without waiting for a sweep: one command records the rename and repoints every citing note, ledger and text, and conformance fails when any note cites a retired path. Deletions are recorded too, and exceptional ones are signalled for recovery.
4. A sweep is closed with one command: marker, compaction, backlinks, views, conformance, commit, push.
5. The queue's live items are separated from resolved history, with one id grammar the gates understand.
6. The proven defects named in sections 3 to 7 are fixed.

## Non-goals

- Changing what the ledger means, or rewriting past ledger lines. The ledger is never rewritten; old lines stay as they are.
- Cost and speed work (index querying, quiet-night skipping, progressive disclosure, subagent phases): project 3.
- The shared rules core: project 2.
- Adjudicating the 64 hash mismatches and 109 produced-but-not-cited links (audit item 7): counted, not judged; some are legitimate by design. Out of scope here.

## Anti-goals (would be failure even if it technically works)

- A validator that rejects legacy lines and so breaks compaction or replay of the existing ledger.
- Scripts that take a judgement away from the person or the cycle (what a harvest keeps, whether a pair is a real adjacency). Commands record decisions; they do not make them.
- The Python and connector writers accepting different things, so a phone write lands what a Code session would refuse.
- A queue tool that silently drops an open item.

## Constraints

- **Append-only, never rewritten.** `schema/history-entry.json` must keep accepting every line the ledger has ever carried. So validation is **strict on write, lenient on read**: new writes meet the current shapes; compaction and replay accept anything the legacy schema accepts and report, with line numbers, what it does not.
- **Three write surfaces must agree.** Tier 1 scripts (Python), Tier 2 `augment-runner` (`scripts/runner_mcp.py`, stdlib only), and the connector (TypeScript, Cloudflare Worker, writes parked in `augment_wiki/history.pending/` because GitHub cannot append). Parity is tested, as `source_write` and `memory_write` already are.
- **Python versions.** Scripts must run on 3.9 (the Mac's `/usr/bin/python3` is 3.9.6) through 3.13. No new third-party dependency; PyYAML stays the only one, and the runner stays stdlib-only.
- **Release discipline.** Every script parses under `self_check.py`; one dated CHANGELOG entry; `plugin.json` and `marketplace.json` versions bumped; the vault adopts the release by setting `plugin_version` in `config.yaml`. The work lands on branch `ccr-d0dcb6af-khawrx` of `mattiasdh/augment_plugin` (already carrying 6b27fc0); mdh merges to `main`.
- **The vault syncs from several directions.** Commands that write re-check freshness first and never force-push.

## Approaches considered

- **A. Fix each item where it sits.** Add the missing commands one by one and patch flags. Fastest start, but each script keeps building ledger lines its own way, and the connector still accepts any object with an `id`, so the class of error survives.
- **B. One validated ledger writer, thin commands on top.** A shared definition of entry shapes and one write path used by every script, the runner and the connector. More work (about a dozen scripts plus the connector), but it fixes the class, and later projects (cheap subagents writing state, promotion to aa) need validated records anyway.
- **C. One script per whole operation** (`verify_close`, `harvest`, `rename`), each running the full sequence including commit. Fewest Claude steps, but large, rigid scripts that absorb judgement-bearing steps.

**Chosen (by mdh): B, with C's shape only for the two purely mechanical sequences**: recording a rename with its citations, and closing a sweep.

## Design

### 1. The write profile: one definition of current shapes

A data file, `schema/write-profile.json`, defines the shapes new writes must meet, per entry kind:

- `source`: a source entry (id = vault-relative path under a declared folder, `kind`, `hash` 8 hex, `status`, `processed` date, `produced` list of wiki paths, optional `note`, `renamed_to`).
- `wiki`: a wiki-note entry (id = `augment_wiki/...md`, `type`, `kind`, `title` non-empty, `status`, `compiled`, `compiled_from` list of `{source, hash}`, `flags`, optional `note`, `auto`, `run`).
- `run`: a run marker. Required: `id` beginning `<op>-run-YYYY-MM-DD` (a same-day letter, or a `-<slug>` suffix as connector comment runs use), `kind` = `<op>_run` with `<op>` any lowercase word, `ran` date. Open to further keys (`phases`, `conformance`, `model`, `notes_written` and the others the cycle reports today): the profile closes the required core, not the report. `date` is no longer written in place of `ran`. *My call:* open rather than closed, so the cycle keeps reporting what it reports; the drift it fixes is in the required keys.
- `event`: the existing event kind as `schema/history-entry.json` defines it (today: comment).
- `tooling`: unchanged from the legacy schema.

Required keys, types, enums and id patterns live in the profile. Both the Python module and the connector read this one file, which is what keeps them in step. The legacy schemas (`history-entry.json`, `index-entry.json`) stay as the lenient read definition.

*Builder's call:* the profile's exact format (a JSON-Schema subset or a simpler key/type table), as long as both a stdlib-only Python reader and the TypeScript connector can interpret it without a schema library, and a test proves both accept and refuse the same fixture set.

### 2. `scripts/ledger.py`: the one writer

A module, not a command, imported by every script that writes the ledger:

- builders per kind (`source_entry`, `wiki_entry`, `rename_pair`, `deletion`, `run_marker`, tag/alias write records built from the current index entry, as `apply_keywords.ledger_entry` does today);
- `validate(entry)` against the write profile, returning every problem, not the first;
- `append(vault, entries)`: validates all entries first and writes nothing if any fails; one write, flushed and fsynced; a lock file against concurrent writers in one checkout;
- id helpers: run-marker ids with the same-day letter suffix, the queue-id grammar (section 6).

Callers migrated to it: `apply_keywords.py`, `apply_aliases.py`, `undo_run.py`, `restyle_queue.py`, `record_write.py` if it writes history, `runner_mcp.py` `append_history`, and any script found writing `history.jsonl` directly (grep `history.jsonl` in `scripts/`). The same-day letter suffix is allocated by `ledger.py` for script writes; connector writes, which cannot see the ledger, use a time or slug suffix, and a duplicate run-marker id is harmless because compaction skips run markers.

### 3. Script changes

- **`apply_keywords.py`, `apply_aliases.py`** (item 3): `--reason` becomes mandatory for any write; new `--record-only` writes the ledger line for a tag or alias already present (the recovery path used by hand on 2026-12-03); the `title: ""` fallback is replaced by the note's H1; the hint to hand-write the sidecar after `--remove` is replaced by calling `dismiss_pairs.py --keep`. The note file is written after the ledger line validates, so an invalid entry leaves no unrecorded edit.
- **`dismiss_pairs.py`** (item 13): every slug must resolve to an existing wiki note; the vault root is the first argument, not the first non-flag token.
- **`undo_run.py`** (item 11): reverts alias writes too, using a `prev` list the alias ledger line now carries; where a write cannot be reverted, it says so explicitly. `skills/dream/SKILL.md` is corrected to what is true.
- **`sync_backlinks.py`** → renamed **`sync_source_state.py`** (item 2), with `sync_backlinks.py` kept as a thin alias for one release: writes `augment:` and `wiki:` together from the index (status and `produced`), through the hash-checked frontmatter writer, and never creates a block holding only `wiki:`. `process` and `dream` stop instructing the status tag as a hand step.
- **`source_write.py set`** (item 15): the `augment` value is validated against the four allowed forms; a `--from-index` bulk mode is what `sync_source_state.py` uses.
- **`detect_changes.py`** (items 6, 16): renames print as `RENAME  OLD => NEW` (old first, arrow pointing to the new path); `--json` emits one object per finding; it reports a retired path that exists on disk again, and says so when a shallow clone makes the edited-rename check unavailable.
- **`compact_index.py`**: fails on a torn line naming the line number; reports (does not drop) lines the legacy schema refuses; makes merging `history.pending/` atomic (append, verify, then delete the pending file).
- **`conformance.py`**: a note whose `compiled_from` cites a `renamed` source is a **defect**, not clean (a rename never leaves a reason to keep the old path). A citation of a `deleted` source is a defect only until the sweep records the person's choice for it (see section 4); after a recorded keep it is allowed; the `augment:`/index mismatch stays an advisory but names the fix (`sync_source_state.py`).
- **`bug_signal.py`** (item 8): no longer tells sessions to edit the queue; it tells them to run `observe.py` (section 6), and tells a subagent to report in its result instead.
- **`ledger_guard.py`** (item 14): states the depth actually checked and says when parents are missing in a shallow clone.

### 4. `record_rename.py` (C shape)

**Who records what.** Most moves, renames and deletions happen in Obsidian, outside Claude, so the nightly cycle is where they are first seen, and it records them itself. The existing rule, "a missing file is queued, never resolved by the cycle" (`skills/dream/SKILL.md`, `reference/statuses.md` "Renames and deletions"), assumed a missing file might be a loss. It is not: in this vault a file disappears only because mdh deleted it, or because Claude deleted it with mdh's explicit approval (decided by mdh, 2026-12-03). The rule is replaced:

- **Recorded by the nightly cycle, unattended:** a missing source whose hash matches exactly one unindexed file under the same scope path (detect's exact `RENAME`). It is an autonomous write, carrying `auto` and the run id, listed in the queue's Applied-unattended section for the sweep to audit, and reversible by recording the reverse: `undo_run.py` prints, for each such record, the exact commands that move the file back with git and record the reverse rename or the restore. A ledger-only revert would contradict the disk and be re-detected the next night. (Amended 2026-12-03 during implementation, controller ruling; reported to mdh.)
- **Recorded by the cycle and its notes rebuilt the same night:** an *edited* rename, one unique candidate keeping at least 80% of the old file's lines in git, when git also shows the move. The new hash is recorded, the citing notes are marked `#stale`, and the cycle's own rebuild phase recompiles them that night. Also autonomous and audited.
- **Recorded by the cycle as a move across scope folders:** a missing source with no candidate under its scope path, and exactly one unindexed file anywhere in the vault carrying its exact hash, when git shows the move and the new path lies in a folder config declares in scope. Recorded and audited as a rename. Any other case with a vault-wide match (no git evidence, the new path out of scope, several matches) is listed `NOT RECORDED` for the sweep with the `record_rename.py` command for a single match, and never recorded as a deletion. (Amended 2026-12-03 after the final review, controller ruling: the vault's rules are folder-grained, and a move from one declared folder to another was being recorded as an exceptional deletion whose restore advice would have duplicated the file. Cost if wrong: a move into an in-scope folder of another project is recorded without asking, which stays auditable and reversible.)
- **Recorded by the cycle as a deletion:** a missing source with no exact-hash candidate anywhere in the vault and no edited-rename candidate under its scope path. Its entry becomes `deleted`; its citing notes keep the citation as a record of what was read (the least destructive of the three options in `reference/statuses.md`), and the sweep can still turn that into a rebuild or a supersession. Autonomous and audited like the rest.
- **Exceptional deletions are signalled for recovery**, at the top of the queue and in the next briefing, with the commit that removed the files and the one `git restore --source=<commit>^ --worktree -- <paths>` line that brings them back into the working tree without staging them (amended 2026-12-03 after the final review: every recovery and reversal command the plugin prints leaves the index empty, and `verify_close.py` stages the files the ledger records as moved, restored or deleted). Exceptional means any of: a whole declared folder or subfolder gone, five or more sources gone in one night, or a deleted source that wiki notes cite. They are still recorded, since the deletion was intended; the signal exists so a mistaken bulk delete is noticed while it is cheap to undo. A recorded path that reappears on disk is reported by `detect_changes.py` (section 3) and re-activated by `record_rename.py --restore PATH`, which appends a fresh entry and drops the keep marks. *My call* on the thresholds.
- **Still queued for the person:** only an ambiguous rename (several candidates, or an edited rename with no git evidence, as on a shallow clone). Recording it follows the person's answer.

`reference/statuses.md` and `skills/dream/SKILL.md` are rewritten to say this. *My call* on the edited-rename threshold: the 80% that `detect_changes.py` already uses.

**Citation text.** When a rename changes the basename, the command also rewrites the citation in each citing wiki note: the frontmatter `sources:` entry, the `Source: [[...]]` lines under `## Links`, and wikilinks to the old basename in `## Decisions`, through the same scripted frontmatter and line writer `apply_keywords.py` uses, and nothing else in the note. Where Obsidian already updated a link (its "update internal links" setting), the occurrence is skipped. The rewrite is recorded on the citing note's ledger line as a structured `rewrote: {from, to, count}` field, so it is audited, and recording the reverse rename rewrites the text back. This is a scripted, logged edit, not a hand edit of a compiled note, and a later rebuild produces the same text (decided by mdh).

**Interface.**

`record_rename.py <vault> OLD => NEW` records one pair (the sweep's path, for a rename the person confirms). `--from-detect --auto --run <id>` records every exact and git-backed edited rename, and every git-backed move into another in-scope folder, from `detect_changes.py --json` and lists the rest without writing them (the nightly path). `--from-detect` alone lists and writes nothing. There is no interactive prompt, since the Tier 2 runner has no terminal. For each pair:

1. checks the new file's hash equals the old entry's hash (an edited rename, recognised by `--from-detect` or named with `--edited`, records the new hash and marks the citing notes `#stale`);
2. appends the old entry (`renamed`, `renamed_to`) and the new entry (old kind, status, processed, produced) through `ledger.py`;
3. appends every citing wiki note's entry with `compiled_from` repointed, keeping the hash, and rewrites the citation text where the basename changed (above); the citing set is the union of the index's `compiled_from` and the source's `produced`;
4. runs compaction, `sync_source_state.py` and conformance, and prints the result.

`record_rename.py <vault> --deleted OLD [--keep|--rebuild|--supersede]` records a deletion with the choice for its citing notes, the three options `reference/statuses.md` sets out: keep the citation as a record of what was read (recorded on each note's ledger entry, so conformance allows it; the default, and the nightly path), mark the notes `#stale` for the next cycle to rebuild without it, or mark them for supersession (the person's choice at the sweep). `--from-detect --auto` records deletions with `--keep` and prints the exceptional-deletion signal. Idempotent: a path already recorded is reported and skipped.

### 5. `verify_close.py` (C shape)

`verify_close.py <vault> --summary "..."` closes a sweep:

1. refuses if `check_freshness` reports the clone behind (pull first);
2. runs compaction, `sync_source_state.py`, view regeneration and conformance **before** writing its own marker; on a defect it stops there and prints them. Those steps are the same regeneration any session may run, so a stop leaves a working tree that is valid, uncommitted state, not half a close. A defect the person has seen and decided to carry is passed as `--accept-defect <text>` with a reason, which the marker records;
3. archives resolved queue items (section 6);
4. writes the `verify_run` marker through `ledger.py` (one shape, `ran`), then compacts;
5. commits with the house message shape (`VERIFY YYYY-MM-DD: <summary>` and the attribution trailer passed with `--trailer` or read from the environment), pushes to `--branch` (default `main`, the vault's rule; a session pinned to another branch passes it), and on a rejected push fetches, merges without editing and retries, up to 4 times. `--no-push` stops after the commit.

*My calls:* conformance before the marker, so a refusal never leaves a marker for a close that did not happen; default branch `main` from the vault's own working agreement.

A sweep that wrote nothing does not commit (the existing rule).

### 6. The queue: `queue.py` and `observe.py`

- **One id grammar** for new items: `<TYPE>-YYMMDD-n`, TYPE ∈ `Q` (general), `CV` (pair), `MB` (membership), `RM` (removal), `SL` (sourced link). Existing ids stay valid as written. `gen_relations.py`'s gate and `gen_briefing.py` match both the legacy forms and the new one. *My call:* the year is added because `Q-MMDD-n` collides across years; the type prefixes are kept because the verify skill and the person already read them.
- **The outstanding-batch gate** matches relation proposals only, `CV`, `MB`, `RM` and `SL`, in the legacy and the new form; `Q-` items never gate, since they are general questions and some stay held for weeks. An item the person answered with hold is not outstanding: hold is an answer. *My call*, from the gate's stated purpose (it stops a new slice being drawn while presented pairs await an answer).
- **`queue.py`** owns the curated tail: `add`, `hold --note`, `resolve --note`, `list` (live items only), `archive`. Resolving moves the item, with its resolution line, to `augment_wiki/verify-queue.archive.md` (append-only, newest last); the live queue keeps only open items and the latest run log. `gen_verify_queue.py` preserves only the live tail. A one-time `queue.py archive --all-resolved` moves today's 89 struck items and the struck System observations. The three disagreeing statements (dream SKILL, verify SKILL, the file banner) are aligned to "resolved items move to the archive".
- **`observe.py add --where --what --fix`** writes `augment_wiki/observations.pending/<timestamp>.md`; `gen_verify_queue.py` merges pending observations into the System observations section at the next run, as `history.pending/` is merged. No session edits the queue by hand to log an observation.

### 7. The connector

`appendHistory` and the ledger lines that `source_callout` parks through `pending()` (`connector/src/write.ts`) are validated against `schema/write-profile.json` before parking, refusing the whole call if any fails and naming each problem. The profile is bundled at build time from the repository file, not copied by hand, and carries a version that the connector's `activate` prints, so a connector built against an older profile is visible. Deploying the connector stays the owner's step (`wrangler deploy`); the release checklist in the CHANGELOG entry names it. Parity tests (`connector/test/`) run the shared fixture set from section 1 and assert the same accept/refuse result as Python.

### 8. Skills and reference text

Every instruction to hand-write ledger JSON, edit the queue tail, or tag a status by hand, for the operations in scope, is replaced by the command:

- `skills/verify/SKILL.md`: rename/deletion step (`record_rename.py`), batch apply with the exact commands and flags (`apply_keywords.py --reason --run`, `dismiss_pairs.py`), queue edits (`queue.py`), close (`verify_close.py`).
- `skills/dream/SKILL.md`: renames recorded in the drift phase with `record_rename.py --from-detect --auto --run`, deletions recorded with `--keep` and exceptional ones signalled, ambiguous renames queued; run marker (`ledger.py` via `run_marker`), status sync, queue reconciliation, the undo claim, the "three files in rules/" count.
- `skills/process/SKILL.md`, `skills/mint/SKILL.md`: source and wiki entries through `ledger.py` (a small `note_record.py` command wraps the builders for the skill's use).
- `reference/statuses.md`, `reference/scope-and-index.md`, `rules/surfaces.md` (the Tier 2 and connector rows that name these operations).

### 9. One-time vault repair (after release)

- Repoint the two wiki notes still citing paths retired on 2026-09-03 with `record_rename.py` (conformance names them once the defect check ships).
- Run `queue.py archive --all-resolved` once.
- Adopt the release: `plugin_version` in `config.yaml`.

Past ledger lines in old shapes are left as they are.

## Testing

- Python: pytest files in `tests/`, in the style of `tests/test_package_skill_moved.py` (temporary vault, scripts run as subprocesses). Each changed or new script gets tests for its success path and its refusals; `ledger.py` gets the shared fixture set (valid and invalid per kind). Legacy shapes are covered by committed synthetic fixtures built from the shapes the ledger is known to hold (four `verify_run` forms, the `dream_run` variants, `date`-only markers, events, tooling lines), with no vault content. A replay test over the real ledger reads its path from `AUGMENT_TEST_LEDGER` and skips when unset, since the plugin repository is public.
- Connector: vitest parity tests over the same fixtures.
- `self_check.py` passes on Python 3.9 and 3.13.
- An end-to-end rehearsal on a scratch copy of the vault: record a rename with citations, close a sweep without pushing (a `--no-push` flag), confirm conformance, the archive and the marker.

## Success criteria

- Conformance on the vault reports the two stale citations as defects before the repair and none after.
- A rename made in Obsidian is recorded by the next night's run with its citations repointed, and appears in Applied-unattended; a deletion is recorded the same way, an exceptional one is signalled with its recovery command, and only ambiguous renames reach the sweep as questions.
- After one week of nightly runs: no hand-written ledger line in the DREAM commits (checked by `ledger.py`'s validation having been the only write path), no `wiki:`-only source, run markers in one shape.
- The live queue holds only open items; the batch gate fires on an outstanding `CV`, `MB`, `RM` or `SL` id in either form.

## Deferred (later or separate)

Audit items 7 (re-stamp and hash-lag adjudication), 10 (comment and flag records with stale marks, and the tier contradiction there), 12 (validated `config.yaml` edits and the `contract_version`/`plugin_version` doc drift), 17 (a general commit command for DREAM and other operations; `verify_close.py` covers the sweep), 18 (usage citation from the Stop hook), 19 (stale `CONTRACT §` pointers in 72 docstrings). Each is small or independent and can follow without changing this design.

## Left to the builder

The write profile's file format (within the constraint in section 1); module and function names beyond those named here; lock-file mechanics; the exact wording of command output, as long as old and new paths are unambiguous; how `verify_close.py` receives the attribution trailer; test fixture content.
