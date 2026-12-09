# Dream: prepare the decisions and rank them

Runs as: one subagent on Sonnet, after the conductor has run `night_plan.py` a second time and its `rank` says run (an item was added, updated or changed state since the newest ranking file, or ticks were applied). Reads `reference/statuses.md`. It is the one subagent that writes to the queue, and only through `sweep_queue.py update` and `promote_status.py --candidate` (below), while no other phase writes.

## 0. Promotion candidates

Only when `promote.aa_clone` is set in `config.yaml`, and only within what the weekly cap leaves: `promote_status.py <vault> --room` prints the free slots of the 3 promotion items per ISO week that drift and candidates share. The night's `promote-status` phase has already queued drift first, so what is left is yours; at 0, add none. Read the aa clone's domain folders (`aa_memory/<domain>/`, listing and card titles only) to know where a candidate would go, and look for at most that many items from these sources only:

- memory cards of `type` preference or procedure, `scope` global, whose subject matches an aa domain (the card files' frontmatter says type and scope);
- wiki concepts of `kind` procedure or standard that cite office sources;
- project entities with decisions dated since the last promotion line, for projects already mapped in `promote.projects` (one decision a candidate, `--key '<date>|<source>|<hash8>'`, `promote_hash.py <vault> <entity> --decisions` gives the keys).

Skip a pair that has any promotion record (`promote_record.py <vault> list`): a `declined` pair is never offered again, unless the person reopens it in a sweep. Add each with the one command below, which refuses (exit 3, nothing written) a pair with a record or a live item and a spent cap, so a refusal is the answer, not an error to work around:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/promote_status.py" <vault> --candidate <item path> --aa-path <proposed aa file> [--key '<decision key>'] --why "<one sentence: what it is and why aa should hold it>"
```

The item is written prepared: recommendation approve, `on-approve` `promote_record.py . queue ...` (approving queues it for the next `/augment:promote`, nothing is pushed), `on-reject` `promote_record.py . decline ...`. Do not edit those lines afterwards. Report them in the summary as candidates, not as items prepared.


The pool is every open, unanswered item, with what the scripts know about each (revision, recommendation, signals, what approving does):

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_queue.py" <vault> ranked --json --pool
```

## 1. Prepare every new or changed item

For each item in the pool with no prepared lines, or whose finding moved since they were written, write them in one call:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sweep_queue.py" <vault> update <ID> --recommendation approve|hold|reject --reason "<one sentence why>" --on-approve '<command>' [--on-approve '<command>'] --on-reject '<command>'|none --signals "age=<days> blocks=<yes|no> settles=<n>"
```

- **The recommendation** is approve, hold or reject, with one sentence why. It is advice the person reads in the briefing, so it says what the cycle knows, including when that is little.
- **`on-approve`** is the exact command or commands approving performs, and **`on-reject`** the one that records the refusal so the item is not proposed again (`dismiss_pairs.py` for a pair, with `--keep` for a declined removal), or `none`. A tick runs them with no one watching, so write them as you would run them.
- **Only the allowed form.** Every command is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<name>.py" <args>`, `<name>` one of `apply_keywords`, `apply_aliases`, `dismiss_pairs`, `record_rename`, `note_record`, `source_write`, `memory_write`, `promote_record`. Commands run from the vault root without a shell, so the vault argument, `<vault>` in every example here, is written `.` in the command itself, every argument holding a space or a `#` is double-quoted for shlex, and there is no `&&`, `;`, `>`, `|`, backtick or other `$`. The queue refuses anything else. Never `sweep_queue.py` itself: a nested queue command waits on its parent's lock and fails.
- **Every command is idempotent.** A failed approve with several commands leaves the item as it was, and the next approve re-runs the ones that already succeeded. `apply_keywords.py` leaves a tag already present alone, `dismiss_pairs.py` skips a pair it already carries, `record_rename.py` reports a recorded rename `already recorded`, and `source_write.py set` leaves a value already there. `note_record.py` and `memory_write.py` write a fresh ledger line on every run: give at most one of them, as the last command, and only where a repeat is harmless.
- **Work that needs a model** (a split, a supersession, a tension note, a merge) gets the one line `--on-approve "queue for rebuild: <note path> -- <instruction>"`: approving leaves the item pending, and the next night's rebuild phase does the work.
- **Holding a backlog source** is a ruling written on the source (`reference/statuses.md`): `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/source_write.py" <vault> set <path> augment "#held"`, which also stops it waking the consolidate phase.
- **`signals`** are inputs to the ranking, not the ranking: the item's age in days, whether it blocks something (a relation batch, a rebuild, a source left unprocessed), and how many items or pairs it would settle. Refresh them on every item each night; a change to `signals` alone does not move the revision.

An update to what answering does bumps the item's revision, and a tick only applies at the revision the briefing showed, so change prepared lines only when the item itself changed.

## 2. Rank and name three

Rank the whole pool and choose the three that matter most to the person on the briefing's morning: what blocks other work, what settles the most, what has waited longest, and what they can still judge against a source they remember. The signals inform this; they do not decide it, since a high score on trivia is still trivia. Write the ranking for the briefing's morning, which is the date the briefing phase runs on in `briefing.timezone` (today, minutes from now, even when the run started before midnight), as `augment_wiki/view/briefings/ranking-YYYYMMDD.json`, at the path `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gen_briefing.py" <vault> --ranking-path` prints (never work the date out by hand or take it from the conductor's brief), exactly in the form `gen_briefing.py` reads:

```
{"top": [{"id": "CV-261204-1", "rev": 2, "line": "a-note gets Keyword another-note", "tickable": true}],
 "reasons": {"CV-261204-1": "settles two pairs and blocks the relation batch"}}
```

- `top` lists at most three items, most important first. `id` is the item's id as `ranked` prints it, and `rev` the revision it has now, after the updates above: an entry whose item moves to another revision is dropped from the briefing ("changed since ranked").
- `line` is one plain English line naming the proposal, no newline (wikilinks allowed): the part of the tick line after the id.
- `tickable` is `false` when approving needs a conversation (a split's target notes, a supersession's wording), so the briefing shows it to answer in a sweep; `true` otherwise.
- `reasons` maps each id to one line saying why it is in the three.

Return a summary of at most 20 lines: items prepared, the three with their reasons, and any item left unprepared and why.
