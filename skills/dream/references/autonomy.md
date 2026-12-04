# Dream: what it may do alone, and what it must queue

Handed to every subagent the conductor dispatches, with its phase reference.

The dividing line is reversibility, not difficulty. Judgement alone does not send work to the queue, since the cycle's judgement is what the system is for. **What sends work to the queue is a write the person cannot cheaply undo.**

**Autonomous**, because each is recoverable: detecting changed inputs, tagging stale, rebuilding stale notes, running the checks, compacting the index, appending to history, anchoring the notes this cycle wrote, applying the convergence verdicts it is sure of, minting the node a cluster deserves, and recording the renames and deletions made outside it. Every one of those writes carries its run id in the ledger and is named on one line of the report. `undo_run.py` lifts a night's tags and aliases back out; a rename, deletion or restore it prints `NOT REVERTED` with the commands that reverse it by recording the reverse, and a mint `NOT REVERTED: <id> (a mint)`, since retiring a note is a supersession for the sweep.

**Queued for the sweep**, because each destroys, asserts a conflict, or reaches the person's own layer: removing any edge, merging near-duplicates, splitting a note that rebuilds every cycle, superseding or retiring a note, opening a tension note, acting on an observation about a source, and anything at all touching the source layer. A convergence candidate the cycle cannot argue for in one sentence is queued too, and holding it is not a failure of the automation but the thing that pays for it.

Deletion is available to neither.

## How an item is queued

A phase subagent does not write the queue: it returns each item as one line of its summary, and the conductor adds it in the report phase, so no two writers touch the queue at once (the ranking subagent's prepared lines, `rank.md`, are the one exception):

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_queue.py" <vault> add --type Q|CV|MB|RM|SL|PR --text "<finding>" --ask "<proposed action>"
```

**One item is at most two lines and carries an id**, as `<ID> | the finding, in one sentence | the proposed action`. This is the rule the report breaks most often, and the failure compounds: a finding written as a paragraph cannot be scanned, so it is not decided, so it is carried to the next sweep, until the queue outgrows the sweep's own time budget. The narrative belongs in history, which is the permanent record. A subagent returns `<TYPE> | finding | action`; the id is the one `add` prints.

## Not a finding

**Notes with no inbound links are normal.** A concept note is connected through its sources by construction. Isolation is not a defect and must not be reported as one.
