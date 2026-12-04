# Sweep: how the batch is put

Read before presenting the decisions, at every sweep with an open or held item. It is the presentation and the answer format; the skill body's duties and procedure bind it.

**Present the whole batch as one numbered list, written out in full in the reply itself.** Every item spelled out where the person is reading, both notes named and the reason given, never abbreviated to a count, a range, a sample or a pointer to the queue file. A batch summarised as "items 1 to 15, listed in the queue" is not a batch that was presented: the person cannot judge what they cannot see.

**The batch means every open item, not the ones drawn this cycle.** A carried-over item is re-presented in full at every sweep until it is answered. An item they must scroll back to an earlier reply to read is as unanswerable as one never shown.

Each item gets the same three-way answer. **Approve** applies it now, **hold** makes no change and carries it forward, **reject** declines it for good. Silence is none of these: an item the person does not mention is not held, because silence proves nothing either way, and an item is only held once they say so.

**Name the write, do not describe the convention.** What they approve is a change to their notes, so the item states which note gains what. An arrow between two slugs will not do, since it leaves the direction to be inferred. **Propose a direction, not a pair**: a keyword tag is one-way by default, so name the note that gains it and say why that direction. The person may answer by redirecting rather than rejecting, which is approval of a narrower write.

Each item carries a stable id, assigned when first queued and kept while it stays undecided: `CV-` for a pair, `MB-` for a membership, `RM-` for a removal, `SL-` for a sourced-link escalation, `PR-` for a promotion to aa (approve queues it for the next `promote` session, nothing is pushed). The list position is renumbered fresh each sweep, so a reply by position is read only against the list it answers.

```
1. `CV-260829-1`: a-note gets Keyword: another-note. Why it is a genuine
   adjacency, and why in that direction. Recommend approve.
2. `MB-260831-5`: a-note gets Theme membership: some-theme. Why it belongs.
3. `CV-260901-3`: Both a-note and another-note get each other as Keyword.
   Why each earns the other in its own right.
```

**An oversized-anchor proposal is presented before the pairs it would absorb**, carrying the anchor, its member count, what the reading of the members found, and the three answers available: mint the missing node, split the overloaded note into its claim plus a bare anchor beside it, or leave it. Where minting is confirmed, the tags it absorbs are listed one per line with the same three-way answer, since each is a removal and a blanket sweep is how a real finding disappears under cover of tidying.

**Removal proposals** come from the decay lane and are marked as removals. Judge them against the promotion test rather than with it: a low similarity says two notes stopped overlapping, not that the tag was wrong, and an unsourced tag claims only that they are worth reading together, which a narrowed claim rarely destroys. Remove where the tag now points at something the note no longer says; keep where the adjacency survives. This is the one place the system takes something away rather than superseding it, and it is available only here.

## Applying the answers

Every answer goes through a script, never by hand, save a sourced-link escalation, a considered edit carrying a citation. A prepared item (it carries `on-approve`) is answered with `sweep_queue.py answer` alone, as the skill body sets out: the queue runs its own commands, so a sweep and a tick do exactly the same thing.

An item with no prepared command, a legacy one or one the night could not prepare, refuses `answer … approve`, and `answer … reject` would resolve it without the dismissal: answer either way with its script, then `resolve`, and commit and push after each such answer as the skill body sets out for every answer. Approved items are applied with the keyword script (`--remove --no-link` for an approved removal), rejected ones go to the dismissal sidecar (`--keep` for a declined removal) so they never resurface, and each is then resolved or held in the queue.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/apply_keywords.py" <vault> --reason "<why>" --run <run-id> slugA::slugB
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dismiss_pairs.py" <vault> --note "<why>" slugA::slugB
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_queue.py" <vault> resolve|hold <id> --note "<the answer>"
```

**Renames and deletions the cycle left.** It records exact and git-backed ones itself; the queue holds an ambiguous rename and a path back on disk. A mistaken exceptional deletion is brought back with its `git restore` line, then restored. A recorded deletion kept its notes' citations; `--deleted` with another choice rebuilds or supersedes them. Then resolve its queue item.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/record_rename.py" <vault> 'OLD' '=>' 'NEW' [--edited]
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/record_rename.py" <vault> --deleted OLD --keep|--rebuild|--supersede
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/record_rename.py" <vault> --restore PATH
```

## The convergence batch and the system observations

**An empty convergence batch is the healthy state, and a full one is the finding.** What reaches this list is only what the cycle **held**, so empty means it judged its slice cleanly and the audit (the skill body's step 2) is where the reading goes. The signal inverts: a cycle holding most of its slice, or holding the same item across several sweeps, is the thing to ask about, because either the material got harder or the cycle stopped deciding.

Work the system-observations list the same way as the items, taking a decision on each and applying what is confirmed. A decided observation leaves with `sweep_queue.py <vault> resolve --observation '<its text>' --note`.

Before signing off a fix, test it against `rules/cognition.md §6. Fixing: the symptom is not the fault`: does it repair the cause or the symptom, and if a rule already existed, does the fix change where that rule is read rather than only how firmly it is worded? Before a confirmed plugin fix is released, `self_check.py` must pass. Any confirmed change to the plugin is logged the same session in its changelog, dated, at most two sentences. A new feature or substantial improvement also gets a docs pass; a bug fix does not.
