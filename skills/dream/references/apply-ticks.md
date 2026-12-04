# Dream: apply the ticks

Runs as: the conductor, by script, when the plan's `apply_ticks` says a tick is waiting. No model. It runs before the vault phases, because a tick that approves a rebuild action leaves the item pending a rebuild, and tonight's rebuild phase is what does that work.

The owner ticks the "Your three" lines of a morning briefing in Obsidian (`[x]` approve, `[-]` reject, `[>]` hold). `apply_ticks.py` answers each through the queue's one answer path, so a tick does exactly what the same answer in a sweep does, running the item's own prepared commands and nothing from the briefing. It runs no git, so the conductor does:

1. Pull, so a tick made an hour ago is in the briefing read and the queue answered is current.
2. Apply:

   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/apply_ticks.py" <vault>
   ```

3. Commit what it wrote (`verify-queue.md`, `verify-queue.archive.md`, and whatever the approved commands changed) and push straight away, so the vault never holds an applied tick the remote does not know. A push rejected here is re-pulled and pushed, never forced. A rebase conflict in the queue (`verify-queue.md`), its archive or the ledger: stop, name the item id in the report, and never resolve it by hand; abort the rebase and leave the item for a sweep.

Carry its lines into the report: `APPLIED` under what the cycle wrote, and `FAILED`, `CHANGED`, `SUPERSEDED`, `IGNORED` (the owner changed a mark on an item already applied) and `SKIPPED` with their reasons, since each is a tick the person made that did not take. `RETRY` (a sweep held the queue lock) and `FAILED-EARLIER` are one line each; an item `SETTLED` already is not reported again.
