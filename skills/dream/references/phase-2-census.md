# Dream phase 2: census

Runs as: the conductor, every night: the night plan does not list this phase, and it always runs. No model: the counts come from `night_plan.py` (`consolidate`'s `why`: unprocessed, held, excluded) and the queue header `gen_verify_queue.py` writes. Reads `reference/scope-and-index.md` for what resolves a source's status.

**2. Count what is undeclared, and name what has never been asked about.** Count sources that **resolve** to no status, which is not the same as carrying no tag: a folder rule with a default has already decided for every file under it, so an untagged file there is declared. What belongs in this census is a source no rule reaches. Carry the count into the report so an untouched archive announces itself rather than sitting silent.

The declared-folder backlog is therefore a work queue rather than a decision owed: files under a `#to-process` default that no pass has read yet. Reporting them is not a substitute for processing them. Where a file should not be swept in despite its folder's default, the way to say so is an explicit tag on that file, which always wins over the default: `#excluded`, or `#held` for a source the person holds in the backlog (`reference/statuses.md`). Report held and excluded sources apart from the unprocessed.

Report separately the folders awaiting a decision, the top-level folders no scope rule touches. **That list is a decision owed, not a statistic**: a folder added this week and one passed over months ago are the same number in a census and completely different questions. Naming them is all the cycle may do.
