---
name: dream
description: The nightly maintenance cycle, run unattended. Use when the person asks to run the nightly cycle or the maintenance pass, asks what needs attention or what is in the backlog, or when scheduled. Detects changed sources, rebuilds what went stale, consolidates new material, runs the checks, anchors and connects the notes it wrote, regenerates the views, and reports to the queue the weekly sweep reads. Not the weekly sweep or a review of the queue with the person, which is sweep, and not digesting particular sources on request, which is process.
---

# Dream

Unattended maintenance: a backlog consolidation and a lint pass sharing a cadence, a queue and a report. **Its character is consolidation, not depletion**: it takes in what has changed and settles the derived layer around it, night after night. Runs nightly or on demand. It does the machine work; `sweep`, weekly, does the human work, reading this skill's queue.

This body conducts: it runs the scripts and hands each judgement phase to a subagent with that phase's reference.

Confirm the tier first (`rules/surfaces.md`, "The gate"). Through the remote connector alone (Chat on the web or the phone) this cannot run, being built from scripts: say so in one line and name the surfaces that can (a Claude Code session on the vault, from the Claude app too; Cowork; Desktop Chat with the runner). In Tier 2 every script, file and git step goes through that rule's table. Run the freshness check and pull.

## Duties in force

- **Append, never blank.** Supersede in place. Never delete.
- **Never launder confidence.** Report the state as it is, including when it is deteriorating.
- **Fidelity, not correction.** An apparent error in a source is logged for the person, never fixed.

**What sends work to the queue is a write the person cannot cheaply undo**: `references/autonomy.md` draws the line.

## The night

1. **Fix the run id first**, `run_marker.py <vault> dream --next-id`, and pass it as every `--run <run-id>`.
2. Plan: `night_plan.py <vault> --json`. Run what its `phases` mark `run`; name each skip with its `why`. Phases 2 and 7 are not in the plan and always run.
3. Ticks, when planned: `references/apply-ticks.md` (pull, `apply_ticks.py`, commit, push).
4. Phases 0 to 7b in order:

| Phase | `references/` | Model |
|---|---|---|
| 0 fold, 1 record, 2 census, 4c compact, 5 conformance, 7 regenerate | `phase-0-fold.md`, `phase-1-record.md`, `phase-2-census.md`, `phase-4c-compact.md`, `phase-5-conformance.md`, `phase-7-regenerate.md` | none: scripts |
| 3 consolidate, 4 rebuild, 4b restyle, 5's entity read, mints | `phase-3-consolidate.md`, `phase-4-rebuild.md`, `phase-4b-restyle.md` | main model, per item |
| harvest (in 3), 6 convergence | `phase-6-convergence.md` | Sonnet |
| 7b memory | `phase-7b-memory.md` | script, then Sonnet |

6's `MINT` lines go to a main-model subagent with the `mint` skill.

5. Report (main model): `references/phase-8-report.md`, from the summaries and `report_inputs`.
6. Run `night_plan.py` again, since the night added items. When `rank` runs: `references/rank.md`, Sonnet. Then the run log.
7. `references/phase-9-brief.md`: on a briefing day, the conductor calls the Microsoft 365 connector itself; the outcome is `ok|not-attached|expired|error[:<class>]` (another account signed in: `error:wrong-account`), `skipped` with no briefing.
8. **Close the run with its marker** under the run id, `duration` measured to here:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run_marker.py" <vault> dream --id <run-id> --phases '{"detect": "..."}' --field phases_run='[...]' --field phases_skipped='[...]' --field models='{...}' --field duration=<minutes> --field calendar=<outcome> --field loaded_chars=<n>
```

`loaded_chars`: the size of every instruction file the conductor read.

9. The briefing subagent (Sonnet) gets the outcome for `gen_briefing.py --calendar`. Then compact, re-check drift and push (`phase-8-report.md`, Close).

## Dispatch

Agent tool, `model:` as the table says. A subagent gets its reference, `references/autonomy.md`, the vault path, the plugin root, the run id, the plan's inputs, the duties and the Never list. It returns at most 20 lines (queue items in the item form, `OBSERVE:` lines) plus the ledger lines it wrote. No Agent tool: read the reference and run the phase inline. For 3 and 4 the conductor reads the reference itself, since it owns the loop, the budget and the closing commands; each per-item subagent gets the per-item part. A subagent that errors, times out or returns no summary is a critical error: keep its ledger lines, never redo its writes inline, carry on. Report, ranking, briefing and marker always run. Writes run one at a time; only reading runs in parallel (convergence's candidates, ranking's reading). Each phase writes history as it goes, so an interrupted run resumes from the last completed item. Friction: `references/self-improvement.md`.

Mechanical work belongs in code (hash comparison, counting, conformance parsing, compaction, report assembly): a model recomputing a hash is waste that can get it subtly wrong. Judgement earns its cost: extraction, deduplication, the existence check, classification, rebuilding a body from several sources, contradiction detection, where every failure mode of `rules/cognition.md` §3 lives, none a knowledge failure to look up.

## Never

- Delete anything.
- Merge, split, or open a tension note without confirmation.
- Edit a source note, or act on an observation about one.
- Process an `#excluded` source, an undeclared source, or a folder not in scope.
- Infer intent from silence. An untagged source is a question, never an assumption.
- Continue past the first consolidation of a new archive without the person having seen the output.
- Raise the merge interval before the duplicate rate has actually fallen.
- Rewrite the index without going through history first.
- Batch history writes to the end of a run.
