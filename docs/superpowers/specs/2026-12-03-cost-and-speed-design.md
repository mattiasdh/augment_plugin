# Cost and speed: a conducted night, a daily briefing that asks, and reads that query

Date: 2026-12-03. Owner: mdh. Status: approved by mdh 2026-12-03. Project 3 of 4 (reliability, rules alignment, cost and speed, promotion to aa). Builds on the ledger-reliability release (v2026-12-03 Rev. A): every write goes through `scripts/ledger.py` and the commands it brought (`record_rename.py`, `verify_queue.py`, `verify_close.py`, `run_marker.py`, `note_record.py`, `observe.py`).

## Intent

The plugin costs more tokens and time than the value it returns justifies, and the cost sits in a few places (measured 2026-12-03, about 4 characters per token):

- **Questions.** `answer` step 1 reads `augment_wiki/index.jsonl` whole: about 97k tokens per question. `discuss` reads the wiki the same way.
- **Nights.** Every phase of `dream` runs every night in one main-model context that first loads about 27k tokens of skill and rules, while about 75% of nights change nothing in the vault.
- **Instructions loaded and not used.** Branch-only content sits inside always-read skill bodies (dream 30.8 KB, verify 17.1 KB, process 12.8 KB, brief 12.1 KB); `rules/surfaces.md` (14.2 KB) is read whole by every skill though most need one column.
- **Every session.** Thirteen skill descriptions (about 1.9k tokens, several truncated in the skill list, which also weakens triggering), about 2.6k tokens of memory cards at start, a network `git fetch` on every prompt, a writing-rules reminder repeated on common words.

At the same time the owner wants the weekly sweep's work to move into the night: the night prepares every decision it may not take alone, and the morning briefing, which the owner reads daily for the calendar and meeting preparation, ends with the three most important ones, answerable by ticking them in Obsidian. A manual sweep stays possible, because a daily read is not guaranteed and the backlog must be clearable in one sitting.

## Goals

1. **A conducted night.** `dream` becomes a short conductor. A deterministic pre-check decides which phases the night needs; script phases run in the conductor; judgement phases run as subagents on the model each needs; the conductor reads phase summaries only.
2. **Quiet nights are cheap, mornings are not.** A night with nothing to do in the vault skips the vault's model phases, but the briefing is written every day, weekends included.
3. **Prepared decisions.** Every item the night may not decide alone is queued with a recommendation and the exact write that approving it performs.
4. **Three actions in the briefing,** answerable by ticking in Obsidian; the next night applies the ticks. A sweep conversation answers the same items through the same queue commands. One queue, one answer per item, first answer wins.
5. **`verify` renamed `sweep`** (the name collides with Claude's own verify command); its procedure becomes "answer the prepared list, then the checks".
6. **Reads query instead of loading.** A query script, the Python twin of the connector's `vault_search`, serves every read operation (`answer`, `discuss`, the reading steps of `write`, `brief` where it looks notes up); no skill reads `index.jsonl` whole.
7. **Progressive disclosure.** Each skill body keeps what every run needs; branch-only content moves to that skill's own `references/`; shared rules are cited by section; skill descriptions are short trigger statements.
8. **Light hooks.** The freshness hook fetches at most every two minutes and is silent when current; the writing-rules reminder fires once per session and after compaction; the session-start memory list is capped.
9. **Measured.** Run markers record which phases ran or were skipped, the model per phase and the duration, so the next audit has numbers instead of estimates.
10. **Calendar failures are diagnosed.** The briefing distinguishes a calendar connector that is not attached to the nightly routine from one attached whose sign-in has expired (the Microsoft 365 connector needs reconnecting roughly monthly), and proposes the specific fix; it never fails the briefing.

## Non-goals

- Changing any judgement rule (cognition, write-flow, what the night may do alone). Only where and by whom the judgement runs changes.
- Promotion to aa (project 4). aa is not touched.
- A new connector tool. Sweep conversations from the phone go through a Claude Code session, as today.
- Removing the manual sweep.

## Anti-goals (failure even if it technically works)

- A quiet-night skip that misses real work: a new, changed, renamed or deleted source, a stale note, a pending connector write, a tick to apply.
- A briefing that fails, or is skipped, because the calendar or a phase failed.
- An answer applied twice, or silence read as an answer: an unticked line is unanswered, not held and not approved.
- A subagent writing vault state outside the validated commands, or two subagents writing the ledger at once.
- Lower quality where judgement matters most: compiling and rebuilding notes stays on the main model.
- Three actions chosen by age alone, so trivia outranks a real decision.

## Constraints

- All Project 1 constraints hold: append-only ledger through `ledger.py`; Python 3.9 to 3.13; stdlib plus PyYAML; runner stdlib-only; `_cli` conventions; public repository (no vault content); connector parity where the connector does the same thing (search).
- The nightly routine is a Claude Code cloud session; it has the Agent tool. Where a surface has none (Desktop Chat, Tier 2), the conductor runs the same phase references inline: same work, one context.
- Concurrency: subagents never write the ledger in parallel. The conductor runs writing phases one at a time; read-only judgement (ranking, convergence proposals) may run in parallel.
- The vault's queue file `augment_wiki/verify-queue.md`, its archive and the ledger kind `verify_run` are history; they are not renamed (see Design §5).
- The owner's interaction surfaces: Obsidian (desktop and mobile), the pinned briefing dashboard, Claude conversations.

## Approaches considered

- **A. Trim in place:** keep the three skills' shape; add the pre-check, the briefing actions, the query script, shorter descriptions and hooks. Lowest risk; the night still runs every phase in one long main-model context.
- **B. Conductor plus phases:** everything in A, with `dream` as a conductor dispatching per-phase subagents on the model each needs, and `sweep` and `brief` reading the night's prepared decisions. Largest saving; more to build.
- **C. Script the judging:** rank and prepare decisions by deterministic scores. Cheapest, but "the three most important" is a judgement and scores push trivia up.

**Chosen by mdh: B**, with C's scripted signals (age, blocking, size) only as inputs to the ranking subagent.

## Design

### 1. The night plan: `scripts/night_plan.py`

`night_plan.py <vault> [--json] [--force-full]` reads, without writing: `detect_changes --json`, the unindexed `#to-process` backlog, stale notes past threshold, `history.pending/` and `usage.pending/`, the restyle queue status, unapplied ticks in recent briefings (§4), memory findings (`gen_memory_index --check`), and the date. It prints a plan: for each phase, run or skip and why.

- **Vault phases run** when their input exists: fold (pending files), record (any drift, missing, rename, reappeared), consolidate (backlog), rebuild (stale), restyle (pending), memory (findings), apply-ticks (ticks found).
- **Convergence (phase 6)** runs every night on Sonnet with a fixed slice of **7** candidates (from 20), decided by mdh: a steady, cheaper burn-down. Its other parts (alias backfill, near-duplicate and contradiction detection, the decay lane, chronic-rebuild flagging) run in the same subagent with their existing bounds.
- **Standing backlog that is not work:** sources the person deliberately held (a queue item holds them, or they are tagged held) do not wake the consolidate phase; only unprocessed sources nobody has ruled on do.
- **A full night** runs every phase once a week (the day is a config value, default Sunday) and on `--force-full`, so slow drifts surface even in a quiet week.
- **Always run:** compaction and conformance (cheap scripts), convergence (slice 7), the report, the briefing, the run marker. A quiet night is therefore: scripts, one Sonnet convergence subagent, the ranking subagent when the queue changed, the briefing.

### 2. The conductor: `skills/dream/SKILL.md`

A short body (target under 6 KB) that: fixes the run id (`run_marker.py <vault> dream --next-id`); runs `night_plan.py`; runs the script phases itself; dispatches each judgement phase the plan calls for; collects one summary per phase; writes the report and the briefing; closes with the marker (`run_marker.py --id`, with `phases_run`, `phases_skipped`, `models`, `duration`, `calendar` and `loaded_chars` fields; `loaded_chars` is the size of every instruction file the conductor itself read, the measurable proxy for its context, since a session's token count is not available to a script) and the commit.

Each phase's procedure moves verbatim (then trimmed) into `skills/dream/references/phase-<n>-<name>.md`. A subagent receives: its phase reference, the run id, the inputs the plan named, the duties in force, and the report contract (a summary of at most 20 lines plus the ledger lines it wrote).

Models per phase (the owner asked for pertinent models):

| Phase | Runs as | Model |
|---|---|---|
| 0 fold, 1 record, 4c compact, 5 conformance, 7 regenerate, alias backfill, 7b memory index | conductor, scripts | none (script) |
| 3 consolidate, 4 rebuild | subagent per source or per note, sequential | main model |
| harvest (decision logs) | subagent | Sonnet |
| 6 convergence and anchoring | subagent | Sonnet |
| 7b memory merges | subagent | Sonnet |
| 8 prepare decisions and rank | subagent | Sonnet |
| apply ticks (§4) | conductor, scripts | none (script) |
| 9 briefing text | subagent | Sonnet |
| report and close | conductor | main model |

Where no Agent tool exists, the conductor reads the same reference and runs the phase inline.

**The conductor makes the calendar call** and hands the events (or the failure class, §9) to the briefing subagent. *My call:* connector tools are attached to the session and a subagent's access to deferred connector tools is not guaranteed; a subagent that cannot see them would misdiagnose every morning as "not attached".

**Phases without a home today** go to the phase-6 subagent (Sonnet) on the nights phase 6 runs: near-duplicate detection, contradiction detection, the decay lane, chronic-rebuild flagging. Alias backfill reads sources for names, so it is judgement: Sonnet subagent, on the same nights. *My call.*

### 3. Prepared decisions

A queue item gains structured lines, written by `verify_queue.py add` (renamed §5):

- `recommendation: approve | hold | reject` and one sentence why;
- `on-approve:` the exact command or commands that approving performs (an `apply_keywords.py ...`, `record_rename.py ...`, `note_record.py ...`, or, for work that needs a model such as a split, a supersession or a tension note, `queue for rebuild: <note>` which the next night's rebuild phase picks up);
- `on-reject:` the command that records the refusal so it is not re-proposed (`dismiss_pairs.py ...`, or none);
- `signals:` age in days, whether it blocks something, how many items it would settle (inputs to ranking, not the ranking).

Phase 8's subagent writes these for every new or changed open item, then ranks all open items and names the top three with a one-line reason each.

*My calls on the item lifecycle:*
- **Ranking pool:** all open, unanswered items. An item whose approval needs a conversation (a split's target notes, a supersession's wording) is shown in Your three without a tick box, marked "answer in a sweep"; a day may therefore show fewer than three tick lines.
- **States:** open; held (an answer: it gates nothing, stays in the queue, leaves Your three, and re-enters the ranking only when its signals change or a sweep reopens it; a later approve or reject still applies); approved-pending-rebuild (for `queue for rebuild` actions: the item stays in the queue, is not ranked or tickable, and is resolved by the rebuild phase when the work is done; a failed rebuild keeps it pending and is reported); resolved (approved and applied, or rejected).
- **Revisions:** `sweep_queue.py update` may change an item's prepared lines only while it is unanswered, and every change bumps the item's revision. A briefing line carries the revision it showed (`CV-261204-1 r2`); a tick applies only if the item is still at that revision, otherwise it is reported "changed since you ticked" and the item is re-presented.

### 4. Three actions in the briefing, ticked in Obsidian

The briefing note (`augment_wiki/view/briefings/briefing-YYYYMMDD.md`) ends with a section **Your three**:

```
## Your three
- [ ] CV-261204-1 · a-note gets Keyword another-note · recommend approve: both rest on the same mechanism
- [ ] Q-261204-2 · 3 files deleted under notes/40_LIBRARY/Fire · recommend approve (keep citations)
- [ ] MB-261203-4 · ... · recommend reject: vocabulary overlap only
Tick: [x] approve, [-] reject, [>] hold. Unticked lines stay open.
```

- **Reading ticks:** the night plan scans the briefings of the last 14 days for ticked lines. Each tick is identified by (briefing date, item, revision) and applied at most once: applied ticks are recorded on the item (`tick 2026-12-04 r2 applied`), so a `[>]` hold is not re-applied every night. When two briefings carry different ticks for one item, the most recent briefing's tick wins and the older one is reported as superseded. *My call.* Apply-ticks runs `on-approve` or `on-reject` through the queue command (which resolves the item and records the answer with `answered_by: tick` and the briefing's date), or `hold` with a note. An item already answered (in a sweep, or by an earlier tick) is reported as "already settled" and nothing is applied twice.
- **Editing a generated note:** briefings are written once per day and never regenerated, so a tick survives. The tick lines are the one part of a generated note the owner edits; the briefing's generator never rewrites an existing day's file (stated in the brief skill and enforced by the generator refusing to overwrite).
- **The dashboard** shows the same three, read-only, with the line "tick them in Obsidian, or answer in a sweep"; it shows tick states as of its render, so a tick made during the day appears on the next render.
- **Every day:** `briefing.days` defaults to all seven days (owner: daily, for the calendar), and the vault's config is set to all seven at adoption; weekend briefings carry Your three like any other.
- **A manual `/augment:brief` on a day that already has a file** writes no file: it refreshes the calendar, prints the briefing in the conversation and re-renders the dashboard. *My call:* the day's file is the one the ticks live in.

### 5. `verify` becomes `sweep`

- The skill directory, name, description, the dispatcher's routing, docs and every prose mention become `sweep` (invoked `/augment:sweep`). The old name gets no stub: the collision is the reason for the rename.
- Commands: `verify_queue.py` becomes `sweep_queue.py`, `verify_close.py` becomes `sweep_close.py`; the old names stay one release as thin wrappers printing a deprecation line.
- **Rename timing:** the vault pins the plugin version, so `sweep` reaches the vault only when the vault adopts the release. The adoption commit also updates the vault's `CLAUDE.md` (it names the skills) and, with the owner's go-ahead in the session, the nightly routine's prompt; until then the old plugin, with `verify`, keeps running. The eval cases named `verify-*` are renamed with the skill. *My call.*
- History keeps its names (my call, for continuity of an append-only record): the vault file `augment_wiki/verify-queue.md` and its archive, and the ledger kind `verify_run`. New close markers are written as `sweep_run`; every reader of "the last sweep" (conformance, the queue generator, the briefing) accepts both kinds.
- The sweep's procedure: open with what Claude learned; then the prepared decisions, all open items in rank order, answered approve, hold or reject per item and applied through the same `on-approve`/`on-reject` commands (so a sweep and a tick do exactly the same thing); then folders, inbox, memory lane, health, filter-bubble, quarterly, as today; close with `sweep_close.py`.

### 6. Reads query: `scripts/vault_query.py`

- `vault_query.py <vault> "<words>" [--type concept|entity|theme|tension|source] [--limit N] [--json]` ranks entries of `augment_wiki/search.json` with the connector's own scoring (`connector/src/vault.ts` `scoreNote` and its tokeniser in `memory.ts`, already mirrored in Python by `_memory.tokens`), and prints per hit: path, title, type, status, last used, summary sentence.
- Parity: a shared fixture set of queries against a synthetic `search.json`, asserted identical (order and scores) in Python and in the connector's tests.
- `answer` step 1, `discuss`'s reading step, `write`'s context and correction reads, and `brief` where it looks notes up call it, then open only the hits they need. No skill instructs reading `index.jsonl` whole; `tests/test_skill_text.py` gains that check.
- Existence checks before a mint keep `similar_notes.py` (a different question: is this the same claim).
- **Filters beyond the connector:** `--status` and `--source <path prefix or project>` (matching a note's cited source paths, which `search.json` carries), so "what is the status of project X" finds the project's notes through their sources. Parity fixtures cover the scoring only; the filters are Python-side. **Zero hits** widen once (drop the type filter, then match source path words) and otherwise say plainly that the wiki holds nothing on it. The connector gets no type filter now. *My calls.*

### 7. Progressive disclosure

- **Skill bodies:** what every run needs stays; each branch moves to `skills/<skill>/references/<branch>.md`, read only when the branch runs: dream's phases (§2); sweep's batch format, memory lane and quarterly; brief's calendar look-ahead; process's and write's per-mode procedures. Targets: dream under 6 KB, sweep under 8 KB, brief, process and write under 7 KB each.
- **Shared rules by section:** skills cite rules as `rules/<file>.md §<n>` and read that section (by heading) rather than the whole file, as aa already does. `rules/surfaces.md` gets one section per tier (filesystem, Obsidian, connector) and skills read the one the confirmed tier needs.
- **Descriptions:** each skill's `description:` at most about 300 characters, triggers first; total at most about 4.2k characters (from 7.6k). The routing evals (`evals/`) are re-run before release; a regression in routing blocks the release.

### 8. Light hooks

- `check_freshness.py --hook`: caches the last fetch result for 120 seconds (in `.git/`, never in the tracked tree); prints nothing when current; prints one line when behind, ahead or unverifiable.
- `write_flow_register.py --hook`: fires at most once per session and once after each compaction (state in the session's temp directory).
- `memory_context.py`: caps the session-start memory list at about 600 words, most relevant first; the rest stays reachable through `memory_search.py`.

### 9. Calendar diagnosis in the briefing

The brief's calendar step classifies the outcome: **no calendar tool in the session** (the connector is not attached to the routine: the line says where to attach it in the routine's settings), **a tool present whose call fails with an authentication or authorisation error** (the sign-in expired: the line says to reconnect Microsoft 365 in claude.ai Settings, Connectors), **any other failure** (one line naming the error class). The briefing is written in all three cases, without the calendar sections. The classification is also recorded on the run marker (`calendar: ok | not-attached | expired | error`), so a recurring expiry is visible.

## Testing

- Python: pytest per script (night plan decisions on synthetic vaults, including every "must not skip" input in the anti-goals; tick parsing for every tick state, already-settled items and two channels answering one item; query parity; hook caching and silence; queue item structured lines). Skill-text tests: no whole-index read, every named command exists, size targets.
- Connector: the query parity fixtures.
- Routing evals before release.
- Rehearsal on a clone of the vault: a quiet night (plan skips the vault phases, briefing written, marker records the skip), a busy night (a renamed source, a stale note, a ticked line), a sweep answering an item a tick also answered.

## Success criteria

- A quiet night's conductor reading under 32 KB of instructions (`loaded_chars`, about 8k tokens), from the run marker; a busy night's main context under 15k plus its subagents.
- A typical question answered with under 5k tokens of vault reading.
- No per-prompt hook output when the vault is current.
- After a week: every briefing written, ticks applied the next night, no item answered twice, no quiet night that missed an input.

## Deferred

Promotion to aa (project 4); the remaining minor findings from project 1's reviews; translating wiki quotations for promotion; a connector tool for answering queue items (declined by the owner).

## Left to the builder

The night plan's output format; the phase reference split boundaries within the targets; the summary contract's exact fields; the queue item's line syntax within §3's content; the hook cache file name; the routing eval thresholds already in `evals/`.
