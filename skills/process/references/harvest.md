# Process: harvest

Read when a project log declared for harvest is in hand. The skill body's duties, pre-flight and Never list bind every step here.

Runs on project logs declared in scope for harvest, a narrower declaration than `#to-process`. It exists because those logs carry too little atomic concept to justify full processing but do carry decisions worth a chronology.

Locate the owning project entity. **If none exists there is nothing to harvest into**: report it and skip the log. Harvest never creates the project entity.

Extract dated decisions only, each as one line, `date, tag: one-line decision, [[log]]`, tagged `design`, `tooling`, `practice` or `bid`. The decision and its reason come from the log; where the log gives a choice but no reason, omit the reason rather than inventing one.

Merge into the entity's decisions block, appending lines not already present, keeping it sorted by date, and not duplicating a decision harvested from another log. Adding lines changes the entity's input set, so mark it `#stale` exactly as a new cited source would.

**Extract nothing else.** No concept, no method, no claim. If a log genuinely contains an atomic concept, that is an extend decision on a `#to-process` source and the log's scope must say so.

When a decision was harvested, record the log with `note_record.py`, `--produced` the entity; `sync_source_state.py` then writes its `#processed #linked`. A log yielding no decision is not recorded and stays untagged.
