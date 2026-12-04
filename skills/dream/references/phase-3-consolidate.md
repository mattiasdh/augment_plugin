# Dream phase 3: consolidate and harvest

Runs as: the conductor reads this reference and owns the loop: the three limits, the merge interval, the session budget and the first-batch stop below are its to keep. It hands each source to its own subagent, one after another, on the main model (decision-harvest on Sonnet), with only the per-item part: the `process` skill for the source in hand (its body with `skills/process/references/extend.md`, or `skills/process/references/harvest.md` for a harvest log), `rules/cognition.md §1. Duties`, `rules/cognition.md §2. The compiler's discipline` and `rules/cognition.md §3. Failure modes`, `reference/scope-and-index.md` and `reference/statuses.md`, and the transaction rule below.

**3. Consolidate.** Process sources resolving to `#to-process`, and only those, working until the session budget is reached rather than stopping at an arbitrary count. A source the person held (`#held` on its `augment:` line, or an open or held queue item naming it) is not work, and neither is an `#excluded` one.

Three limits govern this and conflating them is what produces a fixed batch size. **Transaction** is one source: process it, record its lines with `note_record.py` (as `process` sets out), move on. This never changes, because it is what makes an interrupted run cost at most one item; the history append is per source and must never be batched to the end of a run, since the index can be rebuilt from history but a history line not yet written is work an interruption loses outright. **Merge interval** is how many sources may be processed before duplicate detection runs, kept near fifteen while the wiki is small and raised only once the duplicate rate has actually fallen. **Session budget** is how much a single run attempts: use most of the session, stopping around ninety percent and checkpointing cleanly rather than being cut off mid-item.

**Decision-harvest runs in this phase too**, over the project logs declared for it whose owning entity exists, obeying the same three limits. A harvest log whose project has no entity is skipped and reported, never harvested into thin air. This is what makes declaring a project for harvest actually run on its own, since the `#to-process` reading never picks up an untagged harvest log.

**Harvest is not subject to the rate discipline below, and the cycle never withholds it of its own accord.** That discipline throttles concept consolidation, because synthesis produced faster than the person reviews it accumulates unreviewed. Harvest extracts dated, source-cited decisions and mints no concept, so there is no synthesis to outrun review. Work the declared logs to the session budget every run; a large remaining backlog is a reason to keep harvesting, not to pause.

## Rate

The limit is not throughput but how much the person can read and correct. For consolidation: queue what the next sweep can absorb and let the cycle idle. A run that finishes early is working correctly. Harvest is exempt. (The convergence pass has its own bound, in `phase-6-convergence.md`.)

After the first batch on a new archive, stop and ask whether the output is worth continuing, with roughly half the notes surviving without correction as the rough threshold. Well below it, propose narrowing the scope rather than processing the rest.
