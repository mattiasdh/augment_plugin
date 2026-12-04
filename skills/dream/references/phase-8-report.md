# Dream phase 8: report

Runs as: the conductor, on the main model, every night. It writes from the phases' summaries, the scripts' output and the plan's `report_inputs` (the memory DECAY, OFFER and UNSTABLE findings), never by re-reading what a subagent already read. The held and excluded counts come from `consolidate`'s `why` in the plan. Queue items follow `autonomy.md`. Friction and failing scripts follow `self-improvement.md`.

**8. Report.** A grouped list for the sweep, critical errors first, then conformance, then **what the cycle wrote unattended**, then the rest, each finding with its proposed action and enough context to decide without opening the file. No prose.

**The applied-writes section is the audit surface, and it is not optional.** One line per autonomous write, naming the note that gained the tag, what it gained and the one-sentence reason, under the run id the undo script takes. The person's work at the sweep is to scan those lines and say undo that one, which is strictly less than approving each in advance and is the only thing standing between an autonomous cycle and a graph nobody is reading. **A cycle that applies writes and does not list them has broken the trade that let it apply them at all.** The phases' summaries carry their ledger lines for exactly this.

A critical error is anything the run could not complete or that risked the source layer: a failed or aborted write, a source whose content the run changed even inadvertently, a hash drift with no matching edit, or a phase that could not run. These are reported whether or not they were recovered in the same run, because a silently recovered near-miss is exactly what must still reach the person. A phase the plan skipped is not a critical error; one the plan called for that did not run is.

The report is a **current-state dashboard, not an append log**, and must never accumulate stale information. Its generated header is rebuilt each run. The judgement tail below it is curated, item by item, with `sweep_queue.py` only: `add` for each item this run surfaced, `archive` to move what the sweep resolved to `augment_wiki/verify-queue.archive.md`. **Never by hand or by replacing a span of prose**, since a span replacement cannot tell an item it means to resolve from one that merely sits next to it, and once dropped an unanswered item is gone from the only file holding it. The one thing allowed to be historical is this run's log entry, written with `sweep_queue.py <vault> log --text`; older logs move to the archive. Write the log entry last, after the ticks and the ranking, so it names both.

## Close

The order is fixed: the calendar call, then the run marker (the calendar outcome is known, and `duration` is measured to that point), then the briefing, whose Overnight section reads tonight's marker, then `compact_index.py`, the drift re-check below, the commit and the push.

**Re-check drift immediately before the push.** A cycle pulls at the start and pushes at the end, and on a machine the owner also syncs to, that gap is long enough for a concurrent commit to land after phase 1 declared what changed. Run the detect script once more before committing, and fold in anything new. Treat a push rejection as exactly this signal, never as a reason to force-push or retry blindly: re-pull, re-detect, rebuild what the incoming commit drifted, then push.
