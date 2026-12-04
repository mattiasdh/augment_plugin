# Scripts

Deterministic implementations, **run and never read into context**. Every one takes the vault root as its first argument, so `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<name>.py" .` from the vault root is the shape of every call. Read a script only to debug the script itself.

## Checks

| Script | What it does |
|---|---|
| `check_freshness.py` | Whether the working copy is behind the remote. Exits silently outside a vault, so it is safe as a global hook. `--hook` prints JSON. |
| `detect_changes.py` | Re-hashes every indexed source against its recorded hash: drift, renames (old `=>` new, exact or edited, with git evidence; a vault-wide exact search when the scope path holds no candidate), missing with candidate counts, reappeared paths; `--json` for one object per finding. The staleness detector. |
| `record_rename.py` | Records a source rename (`'OLD' '=>' 'NEW'`), deletion (`--deleted`, keep/rebuild/supersede) or restore (`--restore`) with every citing note's ledger line and citation text; `--repoint PATH` repairs a note still citing a retired source; `--from-detect --auto --run ID` is the nightly path, and signals exceptional deletions with their restore command; every printed recovery command leaves the index empty. |
| `conformance.py` | The wiki-integrity gate. Exit 1 on defects, advisories are non-blocking. Run before every commit. |
| `hash_source.py` | One file's content hash, printed bare; several files, or `--path`, print `<hash> <path>` per line. The byte rule is exact; never reimplement it. |
| `promote_hash.py` | Promotion hashes (8 hex) of the promoted substance: concept without `## Links`, project identity without `## Decisions` and `## Links`, memory card title, summary and body; `--decisions` lists a project entity's decision lines with their keys. |
| `promote_plan.py` | What a promotion run would do per (augment item, aa file) pair, read-only: new, update, unchanged, aa-changed, aa-superseded, aa-missing, mr-open, item-missing or decision-changed, with the augment diff since the recorded commit and the aa diff since the recorded blob; follows a renamed wiki note or a retyped memory card and reports the `move` to record. `--aa <clone>`, `--fetch`, `--json`. |
| `promote_link.py` | Proposes which vault items an aa card was written from, given a local aa clone: cards whose `basis` names a vault note or vault memory cards first, then title/keyword overlap (`vault_query` when present, else a token fallback); skips `prose-*`, document folders, cards with `origin` or a promotion record; at most 3 items per card; writes nothing; `--json`. |
| `promote_status.py` | Merge state and drift of promotions: a `proposed` pair becomes `merged` when the aa file on `origin/main` carries its `origin` hash or GitLab says merged, `closed` when GitLab says its MR is closed (unreachable parts reported, nothing written for them); lists merged or held pairs whose item hash changed and was not held, and pairs that need attention (item missing, moved, decision line changed). Writes through `promote_record.py` unless `--dry-run`. `--queue` (the night's `promote-status` phase) turns drift and attention into prepared `PR-` items, at most 3 a week; `--room` prints what the week has left; `--candidate` adds one candidate. `--aa <clone>`, `--fetch`, `--json`. |
| `promote_check.py` | The pre-push content check's pattern floor on drafted aa files: e-mail, phone, IBAN, address, national number, birth date, an amount beside a client or firm name, dispute vocabulary, person names, opinion markers. Flags only, never decides; `--vault` adds the vault's person entities; `--json`. |
| `self_check.py` | The plugin checks itself: every script parses on the running Python, every script a hook, skill, rule or reference names exists. Takes no vault. Run before a plugin fix is released. |
| `bug_signal.py` | When a plugin script ends in a traceback, names the script, line and error and asks for a System observations item with a proposed fix. PostToolUse and PostToolUseFailure hook on Bash; `runner_mcp.py` appends the same to a failed run. |
| `release_check.py` | Typography and register on a file about to be released. |
| `similar_notes.py` | Scores a candidate title and drafted opening against every wiki note before a mint, with the relations view's own TF-IDF; `LIKELY SAME` at 0.30. PROCESS step 6 and MINT step 2. `--sources` also scores in-scope sources and the inbox before a WRITE capture, `LIKELY SAME` at 0.60 for a source. |
| `rewrite_check.py` | What a rewrite actually changed, against a revision or a section. |
| `write_flow_register.py` | Re-asserts the writing register on a prose-shaped prompt. Hook only. |
| `ledger_guard.py` | Whether `history.jsonl` stayed append-only across the last commits, merges included. Conformance runs it and reports a `LEDGER LOSS` advisory; an entry with `"acknowledges": "<sha>"` clears a loss already repaired. |
| `detect_tier.py` | Which tier the session reaches the vault on (`rules/surfaces.md`). SessionStart hook; prints one context line. |

## The ledger

| Script | What it does |
|---|---|
| `compact_index.py` | Rebuilds `index.jsonl` from `history.jsonl`, last entry per id, and projects each wiki note's `used` from `usage.jsonl`. **Never hand-edit the index**; append to history and run this. |
| `apply_aliases.py` | Writes a wiki note's `aliases:`, refusing any name none of its sources carries. `--reason` is mandatory; `--auto --run <id>` marks the nightly backfill; `--record-only` records an alias already written; `--next N` lists notes still to backfill. |
| `apply_keywords.py` | Applies keyword and anchor writes to the notes' frontmatter `keywords:` and records them. `--reason` is mandatory; `--auto --run <id>` marks an unattended write; `--record-only` records a tag already written; `--remove [--no-link]`. |
| `undo_run.py` | Reverts every write a run made, alias writes included (it says what it cannot revert). `--dry-run` first; `--only slugA::slugB` for a single one. |
| `dismiss_pairs.py` | Appends declined convergence pairs to the sidecar, so a rejected pair does not resurface. |
| `restyle_queue.py` | Tracks which notes a writing-rule change has already been rebuilt under. |
| `sync_source_state.py` | Writes each processed source's `augment:` (`#processed #linked` or `#unlinked`) and `wiki:` lines together from the index, never one without the other. Run after compaction; frontmatter only, hash-checked per file; a value whose first tag is `#processed` is the system's own and is corrected; any other status the person set (`#excluded`, `#to-process`) is reported as a `CONFLICT`, never overwritten. `sync_backlinks.py` is a deprecated alias for it. |
| `source_write.py` | The only writer into a person's source: `set` a system key (`augment:` limited to the five statuses, `created:`, `updated:`, `assisted_by:`), hash-checked to stay unchanged, or add a `callout`, checked to alter no existing text. Both tiers use it. |
| `migrate_hash_v2.py` | One-time: re-stamps a vault's ledger from the pre-v2026-09-24 hash to the frontmatter-excluding one. Dry run by default; refuses while any source has drifted. |
| `ledger.py` | Module, not a command: the one validated ledger writer every script, the runner and (in TypeScript) the connector use, against `schema/write-profile.json`. |
| `sweep_queue.py` | Owns the curated tail of `verify-queue.md`: `add --type --text --ask` (prints the id; with `--recommendation --reason --on-approve --on-reject --signals` the item is a prepared decision), `update ID` (open and unanswered only; bumps `rev`; a held item whose blocks or settles signal changes reopens), `answer ID approve|reject|hold --channel tick|sweep [--rev N]` (the one answer path, under `augment_wiki/.queue.lock`: runs the item's own allowlisted `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<name>.py"` commands from the vault root without a shell; exit 3 already settled, changed since or edited by hand), `reopen ID --note`, `resolve-rebuild ID --note`, `hold ID --note`, `resolve ID --note` (moves the item to `verify-queue.archive.md`), `resolve --observation`, `list [--open|--held|--pending] [--json]`, `ranked [--json] [--pool]` (a stable order: the newest ranking file's items first, the rest by blocks, settles, age, queue order; `--pool` drops the lead, for the night's ranking), `archive [--all-resolved]`, `log`. Never edit the tail by hand. |
| `promote_record.py` | The one writer of promotion lines (`queue`, `hold`, `decline`, `propose`, `merged`, `closed`, `link`, `move`, `refresh-blob`), each checked against the pair's transitions and appended through `ledger.py`; `list` prints where each pair stands. |
| `run_marker.py` | Writes one run marker (`<op>_run`: id `<op>-run-<date>`, `ran`, never `date`) through `ledger.py`; `--field k=v`, `--phases JSON`. Prints the id. `--next-id` prints the id the next marker would get and writes nothing; `--id` writes under an id fixed earlier. |
| `note_record.py` | Appends one source (`source --id --kind --hash --status --processed --produced ...`) or wiki-note (`wiki --rel --note [--auto --run --set k=v]`; `--set status=...` writes the note's frontmatter status too) ledger line with the `ledger.py` builders; refused whole when the write profile would refuse it. `--dry-run` prints without writing. |
| `sweep_close.py` | Closes a sweep: freshness, compaction, source state, views and conformance (stops on a defect unless `--accept-defect`), queue archive, the `sweep_run` marker (readers of the last sweep accept the older `verify_run` too), then commits `SWEEP <date>: <summary>` with `--trailer` lines and pushes to `--branch` (default `main`; a rejected push is fetched and merged, never rebased, up to 4 tries). `--no-push` stops after the commit; `--no-commit` leaves the writes staged-free for the caller; `--accept-defect 'substr -- reason'` lets a named conformance defect pass; `--id` writes the marker under the run id fixed with `run_marker.py --next-id`. Stages the notes/ side of renames, restores and deletions the ledger records since HEAD. A sweep that wrote nothing commits nothing; with `--id`, answers on channel `sweep` no marker covers yet still get the marker (a marker lists the answers it covers in `answers`). |
| `verify_queue.py`, `verify_close.py` | Deprecated: the old names of `sweep_queue.py` and `sweep_close.py`, kept for one release. Each prints one deprecation line to stderr, then runs the new command with the same arguments. |
| `observe.py` | Logs a System observation (`add --where --what --fix`) as a pending file that `gen_verify_queue.py` merges into the queue; a subagent reports it in its result instead. |

## Generators

Each rewrites one derived file and prints a one-line summary. None of them decides anything; they project the index.

| Script | Writes |
|---|---|
| `gen_hubs.py` | `hub/`, one per type and kind, plus `hub.md` |
| `gen_themes.py` | theme bodies, from the notes anchored to each |
| `gen_sources.py` | `view/sources.md`, the index into the source layer |
| `gen_timeline.py` | `view/timeline.md`, dated decisions per project |
| `gen_relations.py` | `view/relations.md`, the relationship overlay and the candidate lanes |
| `gen_promotions_view.py` | `view/promotions.md`, one line per promotion pair: item, aa file, state, date, drift or attention |
| `gen_verify_queue.py` | the generated half of `verify-queue.md` |
| `gen_briefing.py` | Prints the facts behind the morning briefing as JSON: changed notes, action candidates, records, cards, runs, the open queue items (held and pending-rebuild left out), and `your_three` (the ranking file's three, as ready-made tick lines), each with its link. `--scheduled` skips days `briefing.days` does not list (mon to fri by default; holidays and closures do not skip, but the `look_ahead` lands on the next listed day that is neither). `--calendar ok\|not-attached\|expired\|error[:<class>]` records how the calendar lookup went in the facts (`calendar`; the class is `[a-z0-9_-]{1,40}`, anything else exits 2); absent means unknown. Never overwrites a dated briefing: prints `already written` and exits 0. |
| `apply_ticks.py` | `<vault> [--days 14] [--dry-run] [--json]`. Applies the ticks in the last 14 days of briefings' `## Your three` through `sweep_queue.py answer --channel tick`, each (briefing date, item, revision) at most once, the most recent briefing winning; prints `APPLIED`, `SETTLED`, `CHANGED`, `SUPERSEDED`, `SKIPPED`, `FAILED`, `FAILED-EARLIER`, `RETRY`. Runs no git: run it on a freshly pulled clone and commit its writes right after. |
| `night_plan.py` | `<vault> [--json] [--force-full] [--date D]`. Read-only: from `detect_changes`, `apply_ticks --dry-run`, `restyle_queue status`, `gen_memory_index --check`, the pending files, stale notes, the unheld `#to-process` backlog, the queue and the newest `ranking-YYYYMMDD.json`, prints which of the nightly phases (apply_ticks, fold, record, consolidate, rebuild, restyle, compact, conformance, convergence, memory, promote-status, rank, report, brief, marker) the night needs, and why. `report_inputs` carries the standing memory findings for the report. Compact, conformance, convergence (slice `convergence.slice`, default 7), report, brief and marker always run; every phase runs on `--force-full` and on `night.full_day` (default `sun`), except promote-status, which runs every night exactly when `promote.aa_clone` is set. Runs no git. |
| `meeting_prep.py` | Matches calendar events to projects (title first, attendees' domains as fallback) and returns each meeting's last notes, decisions since, open and to-discuss items, and an agenda link, for the briefing's Today cards. |
| `render_briefing.py` | Lays the newest dated briefing out as the dashboard page (Your three read-only, tick states as of the render) and rewrites `view/briefing.md`, the index of all briefings. When the note's `calendar:` front matter is `not-attached`, `expired` or `error:<class>`, the page opens with the one-line status and the fix (no line for `ok` or when absent). |
| `gen_search.py` | `search.json`, titles, aliases, keywords, a one-line summary and cited sources per note, plus the in-scope sources, for a search that cannot open files |
| `vault_query.py` | Ranked query over `search.json` with the connector's own scoring (`--type`, `--status`, `--source`, `--limit`, `--json`; matching sources are listed with the notes; zero hits widen once). What a skill runs to find notes instead of reading `index.jsonl`. |

## Memory

The memory layer (`reference/memory.md`) has no ledger and no compile step, so these write and read the cards directly.

| Script | What it does |
|---|---|
| `memory_write.py` | The one writer of `augment_memory/`: `add` a card, `seen`, `update`, `supersede`, `archive`, or `offer` content for the source layer. Refuses a near-duplicate of an active card, an over-long title or summary, and the common secret shapes. |
| `memory_search.py` | Ranks cards by the query words in title, keywords, summary and body. RECALL's search. |
| `gen_memory_index.py` | Rewrites `augment_memory/index.md` and reports defects, merge candidates, UNSTABLE cards (more than three edits in a week), decay proposals and waiting offers. DREAM phase 7b. `--check` writes nothing. |
| `memory_context.py` | Every active card a session starts with: project-scoped first, then global, then cards scoped elsewhere, within a character budget. SessionStart hook; ACTIVATE runs it in Chat. Silent outside a vault. |
| `record_write.py` | Session records in `augment_sessions/`: `write` (mints the id; a later write replaces the state), `status`, `get`, `list`, `search`. `reference/sessions.md`; `index` rewrites `augment_sessions/index.md`, which every write also does. |
| `record_hook.py` | Keeps a recorded session's record current: Stop asks for a throttled re-record, SessionStart on compaction marks it due, SessionEnd appends what was touched with no model call. Hooks only; silent for a session without a record. |
| `skill_memory.py` | A skill's own `MEMORY.md`: `get`, `set` (replace the lessons), `seen`, `list`; same cap and secret refusal as a card. |
| `migrate_records.py` | One-time rename of session records to `<id> <slug>.md` (`--apply`), with `git mv`; rewrites the links in the briefings, reports any under `notes/`, writes the index. |
| `migrate_cards.py` | One-time move of flat memory cards into `card/<type>/` folders (`--apply`), with `git mv`. |
| `usage_log.py` | Records which wiki notes and memory cards were opened (PostToolUse hook on Read), cited (`--kind cite`, answer and discuss) and applied (`--kind apply`, recall), and commits them as one `USAGE:` commit of a file in `augment_wiki/usage.pending/` (Stop and SessionEnd hooks). `--off` for off the record. |
| `memory_recall.py` | Names the few cards a prompt is about, by its rare words in their titles, keywords and summaries. UserPromptSubmit hook; silent when nothing clears the bar. `memory_recall.py <vault> <words>` prints the scores for tuning. |
| `package_skill.py` | Builds `dist/<skill>.skill` from a skill folder under the declared skills root, deterministically; `--check` reports skill-folder problems (also run by conformance). `reference/skills.md`. |

## Tier 2

| Script | What it does |
|---|---|
| `runner_mcp.py` | The `augment-runner` MCP server the plugin starts: `status`, `run_script` (any script above except the one-time migration and the hook-only register), `append_history` and `scratch_write`, run beside the vault on the person's machine for a surface with no shell. Stdlib only. |

`_gen_util.py`, `_memory.py`, `_queue_items.py`, `_ticks.py` and `_publish.py` are imported, not invoked: shared front-matter, config and scope helpers, the memory card model, the queue's prepared-decision item, the tick-line format of the briefing's Your three, and the definition of what the plugin publishes.
