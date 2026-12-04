---
name: sweep
description: Use for the weekly sweep with the person present, to clear the queue of decisions, go through the review queue, or check what the automatic runs changed. Answers the removals, splits, supersessions and tensions the night may not take alone. Not the nightly cycle (dream), nor one wrong note (write).
---

# Sweep

Orchestration rather than a new capability. It reads what the cycle did, audits it, and takes the decisions the cycle may not take alone.

**It is not a confirmation queue.** The cycle anchors the notes it writes, applies the convergence verdicts it is sure of, and mints the node a cluster deserves, all without asking. So the person decides only what the cycle may not, and the audit after those decisions asks not which of these do you approve but **is anything here wrong**. A sweep that finds nothing wrong and has no decision to take says so in a few lines and ends, which is the system working rather than the sweep failing.

Target about fifteen minutes, and the audit should make it shorter rather than longer. If it regularly runs longer, the system is taking more than it gives, so say so rather than letting it creep.

Confirm the tier before anything else, as `rules/surfaces.md §The gate` sets out: trust the session-start line in Code and Cowork, probe once per conversation in Chat, and stop and ask the person to connect when no tier is reachable. Through the remote connector alone, the sweep's decisions can be taken and written (`source_set`, `source_callout`, `vault_edit`, the memory tools), but its reports come from scripts: read the queue as the last script-capable run wrote it (`augment_wiki/verify-queue.md`), say that it may be a day old, and leave the checks to the next run. Answering a queue item needs the scripts, so through the connector name each decision in the reply for the next sweep (`rules/surfaces.md §The connector`). In Tier 2 every script call, file operation and git step below goes through `rules/surfaces.md §Tier 2, Obsidian`.

Read `reference/scope-and-index.md` and `reference/views-and-hubs.md`, plus `rules/cognition.md §4. Conflict as research` and `rules/cognition.md §6. Fixing: the symptom is not the fault`. This skill compiles nothing, so the sections governing how a note is written are opened only when a specific rule is in question. Where a sweep does hand-write a note, and a sourced-link escalation is the standing case, read `reference/note-shape.md` for that write.

## Duties in force

- **Be a partner, not a mirror.** Report the state honestly, including when the honest report is that the system is not working.
- **Append, never blank.**
- **Never interpret silence as assent.**

## Procedure

**Fix the run id first**, `run_marker.py <vault> sweep --next-id`, and pass it as every `--run <run-id>` below and to the close's `--id`.

**0. Open with what Claude learned this week**, five lines at most, before any decision: the memory cards added or updated since the last sweep (git log on `augment_memory/card/`, one line each from its summary), and the skill reference edits applied (the skills' CHANGELOG lines since then). It keeps memory visible without anyone browsing for it, and a wrong lesson caught here costs one line.

**1. Answer the prepared decisions, every open item, in rank order.** The night prepared each one: a recommendation and what approving and rejecting do. List them with `sweep_queue.py <vault> ranked`, in the order it prints (the newest `ranking-YYYYMMDD.json`'s three first, then what blocks, what settles most, what has waited longest), then the held ones (`list --held`), whose answer the person may now change. Read `references/batch.md` before presenting them: it is how the batch is put, and how an item with no prepared command is answered. Each answer, one item at a time:

```
git pull --rebase
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_queue.py" <vault> answer <ID> approve|reject|hold --channel sweep [--rev N] [--note "<the answer>"]
```

Pull before each answer (a legacy item's script answer too), and right after it commit what it wrote (the queue, its archive, the ledger and what its commands changed) as `SWEEP <date>: <ID> <answer>` with the attribution trailer, and push, so no tick or other clone answers from a stale queue. Pass `--rev` as the list showed it. The answer runs the item's own `on-approve` or `on-reject` commands, so it is the same write a tick makes. **Exit 3 means it is already settled** (a tick or another sweep answered it first, or a hold on an item already held, "already settled: hold") or changed since it was shown: say which, re-show a changed item, and apply nothing twice. Exit 1 is a failed command, or an approve refused for want of a prepared command: the item stays open; report it, or answer it as `references/batch.md` sets out. **A rebase that stops on a conflict in the queue's archive or the ledger stops the sweep**: name the item id, and leave the conflict for the person rather than resolving it. In Tier 2 the pull and push are `obsidian-git:pull` and `obsidian-git:commit-and-sync`. Holding a backlog source also writes the hold on it, `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/source_write.py" <vault> set <path> augment "#held"`, so the night stops counting it.

**What is left is the judgement the cycle is barred from**: what to take away, what to split, what to supersede, what to contest, and everything in the person's own layer. Merges, splits, tension notes, supersessions and any system change the cycle proposed are among these decisions. Work the system-observations list the same way, as `references/batch.md` sets out. Nothing touching a rule, a skill or a script is integrated without sign-off here.

**2. Read the queue, conformance findings first. Then audit what the cycle wrote.** The applied-writes section lists every autonomous tag, anchor and mint since the last sweep, one line each under its run id, and conformance counts them independently and advises when a note gained six or more unattended, which is what an over-eager anchoring pass looks like from outside.

Read the lines, not the count. A wrong tag or alias comes out with the undo script, a whole night by run id or one write with `--only`, and the revert is recorded as an ordinary confirmed removal. A rename, deletion or mint is printed `NOT REVERTED`, the first two with the commands that reverse them; run those only on the person's word.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/undo_run.py" <vault> <run-id> [--only slugA::slugB]
```

**Read a sample rather than every line once the list runs long, and say that is what you did.** An audit claimed over twenty lines and done over three is worse than an honest spot-check: it retires the finding unread.

**3. Answer the folders, then declare the sources inside them**, when the queue lists folders awaiting a decision or sources in scope without a status: read `references/folders.md`.

**4. Triage the inbox.** Propose a destination for each item; the person assigns the address. Discard what will not be returned to.

**5. Work the memory lane** when the cycle's report or the queue lists anything for it: read `references/memory-lane.md`.

**6. Queue a rebuild** for anything the cycle marked stale but could not rebuild alone (`sweep_queue.py add`).

**7. Report health and offer a challenge**: read `references/health.md`. At the first sweep of a quarter, also read `references/quarterly.md`.

**8. Close with one command**: it regenerates, checks, archives, marks the run (`sweep_run`), then commits and pushes what the plugin wrote; a body-edited note is left for the person. A defect stops it: fix it, or carry it with the person's reason. A sweep that answered items gets a marker even if each answer was committed already; an empty one gets none.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_close.py" <vault> --summary "<one line>" --id <run-id> --trailer "<attribution line>" [--accept-defect '<defect> -- <reason>']
```
