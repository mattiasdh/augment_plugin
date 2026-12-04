# Cost and Speed Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A conducted night with a deterministic plan and per-phase models, a daily briefing that ends with three tickable actions, `verify` renamed `sweep`, reads that query instead of loading the index, lean skills, light hooks.

**Architecture:** Scripts decide and record (night plan, queue states, tick application, query, hooks); skills shrink to conductors that load branch-only references on demand; judgement phases run as subagents on Sonnet or the main model; every write still goes through `scripts/ledger.py` and the queue command.

**Tech Stack:** Python 3.9 to 3.13 (stdlib plus PyYAML; runner stdlib-only), pytest; TypeScript connector, vitest (query parity only).

**Spec:** `docs/superpowers/specs/2026-12-03-cost-and-speed-design.md` (approved by mdh 2026-12-03). Read it before any task; § numbers refer to it.

**Model per task:** named in each task header; reviewers one tier up; final whole-branch review on Opus.

## Global Constraints

- Every write of vault state goes through `scripts/ledger.py` or the queue command; the ledger is append-only.
- Python 3.9 compatible; no new third-party dependency; `scripts/runner_mcp.py` stays stdlib-only; `_cli` conventions (vault first, `-h` prints the docstring).
- Public repository: synthetic test content only, no vault content.
- History keeps its names: vault files `augment_wiki/verify-queue.md`, `augment_wiki/verify-queue.archive.md`, ledger kind `verify_run`; new close markers use kind `sweep_run`; every reader accepts both.
- Convergence runs every night with a slice of 7 (from 20), on Sonnet.
- The briefing is written every day; `briefing.days` defaults to all seven days.
- Tick states: `[x]` approve, `[-]` reject, `[>]` hold; an unticked line is unanswered.
- Size targets (bytes): `skills/dream/SKILL.md` < 6000; `skills/sweep/SKILL.md` < 8000; `brief`, `process`, `write` SKILL.md < 7000 each; each `description:` ≤ 300 characters; all descriptions together ≤ 4200 characters.
- Run with `python3 -m pytest tests -q`; `python3 scripts/self_check.py` prints `OK`; branch `ccr-d0dcb6af-khawrx`, never push to `main` (the controller merges).

## Review Focus

1. **A tick on an item a sweep already answered** (both channels used): reported "already settled", nothing applied twice. Test in Task 5.
2. **A briefing note the person also wrote into** (comments under Your three, a reordered list): the tick reader reads only well-formed tick lines with an item id and revision, ignores the rest. Test in Task 5.
3. **A "quiet" night with a reappeared file, a pending connector write or a tick to apply**: the plan runs record, fold or apply-ticks. Test in Task 6.
4. **Queries in French or Dutch with accents, and NFD input**: the same hits as the connector for the same words. Test in Task 1.
5. **The calendar connector attached but its sign-in expired**: the marker and the briefing say "expired" with the reconnect line, not "not attached". Test in Task 7.

---

### Task 1: `vault_query.py`, the Python twin of `vault_search`

**Model:** Sonnet, high effort.

**Files:**
- Create: `scripts/vault_query.py`, `tests/fixtures/search/search.json` (synthetic), `tests/fixtures/search/queries.json` (query → expected ordered hit ids with scores)
- Modify: `connector/test/` (add `search-parity.test.ts` reading the same two fixture files)
- Test: `tests/test_vault_query.py`

**Interfaces:**
- Consumes: `augment_wiki/search.json` as `scripts/gen_search.py` writes it; `_memory.tokens`; connector `scoreNote`/`search` in `connector/src/vault.ts` as the reference behaviour.
- Produces: `vault_query.py <vault> "<words>" [--type T] [--status S] [--source PREFIX] [--limit N=12] [--json]`; `query(vault: str, words: str, type_=None, status=None, source=None, limit=12) -> list` of dicts `{id, title, type, kind, status, score, used, summary}`.

- [ ] **Step 1: Tests:** `test_parity_with_fixture_queries` (every query in queries.json yields the expected ids and scores in order), `test_accented_and_nfd_queries_match` ("métré" and NFD "métré" give the same hits), `test_type_and_status_filters`, `test_source_filter_finds_project_notes` (a note whose only match is a cited source path under `notes/10_PROJECTS/999 Demo/`), `test_zero_hits_widens_then_says_none` (output contains "nothing in the wiki" when the widened search is empty), `test_cli_json_shape`.
- [ ] **Step 2:** Run, FAIL. **Step 3:** Implement with the connector's scoring and tie-breaking (read `vault.ts` around `scoreNote`/`search`; usage annotates, never reorders). **Step 4:** Run, PASS; `cd connector && npm test` PASS with the parity test.
- [ ] **Step 5: Commit** `FEAT: vault_query.py, the Python twin of vault_search`.

### Task 2: Light hooks

**Model:** Sonnet, medium effort.

**Files:**
- Modify: `scripts/check_freshness.py` (`main`, `--hook` path), `scripts/write_flow_register.py` (`main`), `scripts/memory_context.py` (`main`, output cap)
- Test: `tests/test_hooks_light.py`

**Interfaces:**
- Produces: freshness cache file `.git/augment-freshness.json` (`{"checked": epoch, "state": "current|behind|ahead|unverified", "detail": str}`); `--hook` reuses a result younger than 120 s and prints nothing when `current`; write-flow reminder state in `$TMPDIR/augment-writeflow-<session id or ppid>` firing once per session and once after a compaction (SessionStart `compact` clears it); memory_context output capped at 600 words, highest-ranked first, ending with one line naming `memory_search.py` for the rest.

- [ ] **Step 1: Tests:** `test_freshness_silent_when_current`, `test_freshness_cache_reused_within_120s` (no second `git fetch`: patch the git call and count), `test_freshness_one_line_when_behind`, `test_writeflow_fires_once_per_session`, `test_writeflow_fires_again_after_compaction`, `test_memory_context_capped_at_600_words`.
- [ ] **Step 2:** Run, FAIL. **Step 3:** Implement. **Step 4:** Run, PASS.
- [ ] **Step 5: Commit** `FIX: hooks fetch at most every two minutes, stay silent when current, remind once`.

### Task 3: `verify` becomes `sweep` (names, commands, markers, evals)

**Model:** Sonnet, medium effort.

**Files:**
- Rename: `skills/verify/` → `skills/sweep/` (content rewritten in Task 9; here only the name, `name:` and a 300-char `description:`), `scripts/verify_queue.py` → `scripts/sweep_queue.py`, `scripts/verify_close.py` → `scripts/sweep_close.py`; eval cases named `verify-*` under `evals/` → `sweep-*` with graders matching `augment:sweep`
- Create: `scripts/verify_queue.py` and `scripts/verify_close.py` as thin wrappers (print one deprecation line to stderr, then call the new `main`)
- Modify: `skills/wiki/SKILL.md` (dispatcher routing), every `scripts/*.py` and `tests/*` reference to the old names; readers of "the last sweep" (`conformance.py`, `gen_verify_queue.py`, `gen_briefing.py`, `ledger_guard.py` if it reads it) accept kind `verify_run` or `sweep_run`; `sweep_close.py` writes `sweep_run`
- Test: `tests/test_sweep_rename.py`

**Interfaces:**
- Produces: `sweep_queue.py` (all subcommands of the old `verify_queue.py`), `sweep_close.py` (all flags of the old `verify_close.py`); `_gen_util.load_queue()` loads `sweep_queue.py`; `ledger.SWEEP_KINDS = ("verify_run", "sweep_run")`.

- [ ] **Step 1: Tests:** `test_old_names_still_work_with_deprecation`, `test_close_writes_sweep_run`, `test_last_sweep_reads_both_kinds` (conformance's since-last-sweep window and the queue generator), `test_dispatcher_routes_sweep`, `test_no_skill_named_verify` (no `skills/verify/`, no `/augment:verify` in skills/, reference/, rules/, docs/).
- [ ] **Step 2:** Run, FAIL. **Step 3:** Implement. **Step 4:** Run, PASS; `python3 scripts/self_check.py` OK.
- [ ] **Step 5: Commit** `FEAT: verify renamed sweep; old command names kept one release`.

### Task 4: Prepared decisions and item states in `sweep_queue.py`

**Model:** Opus, high effort (the queue's state machine and the single path both answer channels use).

**Files:**
- Modify: `scripts/sweep_queue.py` (item model, `add`, new `update`, new `answer`, `list`)
- Test: `tests/test_queue_decisions.py`

**Interfaces:**
- Consumes: `ledger.queue_id`, `ledger.QUEUE_ID_RE`, `GATE_ID_RE`.
- Produces:
  - Item fields (one sub-line each under the item's line, syntax the builder's call): `rev` (int, starts 1), `recommendation` (approve|hold|reject + reason), `on-approve` (one or more shell commands, or `queue for rebuild: <note path> -- <instruction>`), `on-reject` (command or `none`), `signals` (`age=<days> blocks=<yes|no> settles=<n>`), `state` (`open|held|pending-rebuild|resolved`), `answers` (list of `<date> <channel> <rev> <approve|reject|hold>` lines).
  - `add --type T --text X --ask A [--recommendation R --reason W --on-approve CMD... --on-reject CMD --signals S]` → prints id.
  - `update ID [same fields]` → refuses unless `state` is `open` and no answer recorded; bumps `rev`.
  - `answer ID approve|reject|hold --channel tick|sweep [--rev N] [--date D] [--note N]` → refuses (exit 3, message "already settled: <answer>") when the item is resolved or pending-rebuild, or when `--rev` differs ("changed since you ticked: now rN"); approve runs `on-approve` (commands run from the vault root, each must exit 0, else the item stays open and the failure is reported) or sets `pending-rebuild` for a rebuild action; reject runs `on-reject`; hold sets `held`; records the answer line; resolved items move to the archive.
  - `resolve-rebuild ID --note N` → from `pending-rebuild` to resolved (used by the rebuild phase).
  - `list [--open|--held|--pending]`, `ranked` (open items with their signals, for the ranking subagent).

- [ ] **Step 1: Tests:** `test_update_bumps_rev_and_refuses_after_answer`, `test_answer_approve_runs_commands_and_resolves`, `test_answer_failed_command_keeps_item_open`, `test_answer_reject_runs_on_reject`, `test_hold_is_an_answer_but_item_stays`, `test_held_item_can_later_be_approved`, `test_second_answer_reports_already_settled` (exit 3), `test_stale_rev_reports_changed`, `test_rebuild_action_goes_pending_then_resolves`, `test_legacy_items_without_fields_still_list_and_resolve`.
- [ ] **Step 2:** Run, FAIL. **Step 3:** Implement. **Step 4:** Run, PASS, plus the existing queue tests.
- [ ] **Step 5: Commit** `FEAT: prepared decisions: revisions, states and one answer path for ticks and sweeps`.

### Task 5: Your three: briefing section and tick application

**Model:** Sonnet, high effort.

**Files:**
- Create: `scripts/apply_ticks.py`
- Modify: `scripts/gen_briefing.py` (a `your_three` fact: the three ids the ranking chose, with title line, recommendation and rev; refuse to overwrite an existing dated file, exit 0 with "already written"), `scripts/render_briefing.py` (render Your three read-only with tick states as of render)
- Test: `tests/test_ticks.py`

**Interfaces:**
- Consumes: `sweep_queue.py answer` (Task 4); the ranking file the ranking phase writes: `augment_wiki/view/briefings/ranking-YYYYMMDD.json` (`{"top": [{"id","rev","line","tickable"}], "reasons": {...}}`).
- Produces: tick line format `- [ ] <ID> r<rev> · <line> · recommend <approve|hold|reject>: <reason>`; non-tickable items rendered without a box and ending `· answer in a sweep`; `apply_ticks.py <vault> [--days 14] [--dry-run] [--json]` scanning dated briefings, applying each (date, id, rev) at most once through `sweep_queue.py answer --channel tick`, the most recent briefing winning on conflict, printing `APPLIED|SETTLED|CHANGED|SUPERSEDED|SKIPPED <id> ...` lines.

- [ ] **Step 1: Tests:** `test_tick_states_parse` ([x], [-], [>], blank, stray text), `test_each_tick_applied_once_across_nights`, `test_most_recent_briefing_wins`, `test_tick_on_item_settled_in_sweep_reports_settled` (Review Focus 1), `test_tick_with_stale_rev_reports_changed`, `test_person_notes_around_ticks_ignored` (Review Focus 2), `test_generator_refuses_to_overwrite_day_file`, `test_your_three_rendered_with_non_tickable_marker`.
- [ ] **Step 2:** Run, FAIL. **Step 3:** Implement. **Step 4:** Run, PASS.
- [ ] **Step 5: Commit** `FEAT: Your three: tickable actions in the briefing, applied once the next night`.

### Task 6: `night_plan.py`

**Model:** Sonnet, high effort.

**Files:**
- Create: `scripts/night_plan.py`
- Modify: `augment_wiki/config.yaml` defaults documented in `reference/` (`night.full_day: sun`, `convergence.slice: 7`) — config reading with defaults in `_gen_util.load_config` consumers only; the vault's config is changed at adoption, not here
- Test: `tests/test_night_plan.py`

**Interfaces:**
- Consumes: `detect_changes.py --json`, `apply_ticks.py --dry-run --json` (Task 5), `restyle_queue.py` status, `gen_memory_index.py --check`, the backlog rule (unprocessed `#to-process` sources not held: a source is held when an open or held queue item names its path, or its `augment:` carries `#held`).
- Produces: `night_plan.py <vault> [--json] [--force-full] [--date D]` → `{"full": bool, "phases": {"fold","record","consolidate","rebuild","restyle","compact","conformance","convergence","memory","apply_ticks","rank","report","brief","marker"}: {"run": bool, "why": str}}`. Always run: compact, conformance, convergence (slice 7), report, brief, marker; `rank` runs when the queue changed since the last ranking file.

- [ ] **Step 1: Tests:** one test per input that must wake its phase (drift, missing, rename, reappeared → record; pending files → fold; unheld backlog → consolidate; stale → rebuild; restyle pending; memory findings; ticks → apply_ticks) (Review Focus 3), `test_held_backlog_does_not_wake_consolidate`, `test_quiet_night_runs_only_always_phases`, `test_full_day_runs_everything`, `test_force_full`.
- [ ] **Step 2:** Run, FAIL. **Step 3:** Implement. **Step 4:** Run, PASS.
- [ ] **Step 5: Commit** `FEAT: night_plan.py decides which phases a night needs`.

### Task 7: Briefing every day and calendar diagnosis

**Model:** Sonnet, medium effort.

**Files:**
- Modify: `scripts/gen_briefing.py` (`briefing.days` default all seven), `scripts/render_briefing.py` (calendar status line), `scripts/run_marker.py` only if a field type needs support (`calendar`, `loaded_chars`, `phases_run`, `phases_skipped`, `models`, `duration`)
- Test: `tests/test_briefing_daily.py`

**Interfaces:**
- Produces: `gen_briefing.py ... --calendar ok|not-attached|expired|error[:<class>]` input recorded in the briefing facts; the rendered line per class: not-attached → "Agenda: the calendar connector is not attached to the nightly routine; attach Microsoft 365 in the routine's settings."; expired → "Agenda: the Microsoft 365 sign-in has expired; reconnect it in claude.ai Settings, Connectors."; error → "Agenda: the calendar lookup failed (<class>); the briefing is complete without it."

- [ ] **Step 1: Tests:** `test_default_days_all_seven`, `test_scheduled_weekend_not_skipped_by_default`, `test_calendar_expired_line` (Review Focus 5), `test_calendar_not_attached_line`, `test_calendar_error_line_names_class`, `test_briefing_written_when_calendar_fails`.
- [ ] **Step 2:** Run, FAIL. **Step 3:** Implement. **Step 4:** Run, PASS.
- [ ] **Step 5: Commit** `FEAT: daily briefing; calendar failures diagnosed with the fix to make`.

### Task 8: The conductor and its phase references

**Model:** Opus, medium effort (rule prose split without losing a rule).

**Files:**
- Create: `skills/dream/references/phase-0-fold.md` … one file per phase of today's `skills/dream/SKILL.md` "Phases" section (0, 1, 2, 3, 4, 4b, 4c, 5, 6, 7, 7b, 8, 9), plus `references/rank.md` (phase 8's prepare-and-rank work, §3) and `references/apply-ticks.md`
- Modify: `skills/dream/SKILL.md` (the conductor, < 6000 bytes)
- Test: `tests/test_skill_text.py` (extend)

**Interfaces:**
- Consumes: `night_plan.py` (Task 6), `apply_ticks.py` (Task 5), `sweep_queue.py add/update/ranked` (Task 4), `gen_briefing.py --calendar` (Task 7), `run_marker.py --next-id/--id --field`.
- Produces: the conductor's steps: fix id → plan → scripts → per-phase dispatch (model table from spec §2, Agent tool with `model:` set; inline fallback when no Agent tool) → summaries (≤ 20 lines + ledger lines) → calendar call by the conductor → briefing subagent → report → marker with `phases_run`, `phases_skipped`, `models`, `duration`, `calendar`, `loaded_chars` → close. Convergence slice 7 in `phase-6`. Writing phases sequential; ranking and convergence proposals may run in parallel.

- [ ] **Step 1: Tests:** `test_dream_under_6000_bytes`, `test_every_phase_has_a_reference` (each phase heading of the old body appears in exactly one reference), `test_no_rule_lost` (each bolded rule sentence of the old dream body appears in the conductor or a reference: compare against the file at the base commit), `test_conductor_names_models_and_plan`.
- [ ] **Step 2:** Run, FAIL. **Step 3:** Split and write. **Step 4:** Run, PASS.
- [ ] **Step 5: Commit** `DOCS: dream becomes a conductor; phases move to on-demand references`.

### Task 9: Lean skills, query reads, rules by section, short descriptions

**Model:** Opus, medium effort.

**Files:**
- Modify: `skills/sweep/SKILL.md` (procedure: learned → prepared decisions in rank order answered via `sweep_queue.py answer --channel sweep` → folders, inbox, memory lane, health, filter bubble, quarterly → `sweep_close.py`; batch format, memory lane, quarterly to `skills/sweep/references/`), `skills/brief/SKILL.md` (calendar look-ahead and the three-class diagnosis to `references/calendar.md`; Your three; manual brief on a day with a file writes no file), `skills/process/SKILL.md` and `skills/write/SKILL.md` (per-mode procedures to `references/`), `skills/answer/SKILL.md` and `skills/discuss/SKILL.md` (read through `vault_query.py`; never the whole index), every SKILL.md `description:` (≤ 300 chars, triggers first), `rules/surfaces.md` (one section per tier) and every skill's rule citations (`rules/<file>.md §<heading>`), `reference/` pages naming changed commands, `docs/architecture.md`, vault-independent README rows
- Test: `tests/test_skill_text.py` (extend)

**Interfaces:**
- Consumes: every command name and flag from Tasks 1 to 8, exactly as their Interfaces blocks give them.

- [ ] **Step 1: Tests:** `test_no_skill_reads_whole_index` (no instruction to read `index.jsonl` in skills/), `test_size_targets` (Global Constraints sizes), `test_description_lengths`, `test_rule_citations_resolve` (each `§<heading>` exists in its file), `test_commands_named_exist` (already present; keep passing).
- [ ] **Step 2:** Run, FAIL. **Step 3:** Rewrite. **Step 4:** Run, PASS; run the routing evals (`evals/routing`, per its README) and record the results; a routing regression against the base commit blocks the task.
- [ ] **Step 5: Commit** `DOCS: lean skills, reads through vault_query, rules by section, short descriptions`.

### Task 10: Rehearsal and release

**Model:** Sonnet, medium effort; then the whole-branch review on Opus, high effort.

**Files:**
- Modify: `CHANGELOG.md` (new dated entry), `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` (version per the CHANGELOG convention at the release date)

- [ ] **Step 1: Rehearse on a clone** (`git clone /home/user/memos /tmp/claude-0/p3-rehearsal`; never the real vault): `night_plan.py --json` on the clone (quiet: only always-phases), then simulate a busy night (rename a source with `git mv`, mark a note stale, tick a line in a copied briefing): plan wakes record, rebuild, apply_ticks; `apply_ticks.py` applies once and reports settled on a second run; `sweep_queue.py answer` on the same item reports already settled; `gen_briefing.py` with each calendar class renders its line; `vault_query.py` answers three real questions with under 5k tokens of output.
- [ ] **Step 2: Verify:** `python3 -m pytest tests -q`, `python3 scripts/self_check.py`, `cd connector && npm test && npm run typecheck`, routing evals.
- [ ] **Step 3:** CHANGELOG entry (including the adoption checklist: set `plugin_version`; set `briefing.days` to all seven, `convergence.slice: 7`; update the vault `CLAUDE.md` for `sweep`; update the nightly routine's prompt with the owner's go-ahead) and versions. **Step 4: Commit and push** to the branch.
- [ ] **Step 5: Whole-branch review** (Opus).
