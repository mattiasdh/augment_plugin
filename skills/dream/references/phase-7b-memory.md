# Dream phase 7b: memory

Runs as: the conductor runs the index script; the merges go to a subagent on Sonnet, only when the plan's `memory` says a DEFECT or LIKELY SAME is waiting. Reads `reference/memory.md`. The standing DECAY, OFFER and UNSTABLE findings do not wake this phase: the plan passes them to the report as `report_inputs.memory`.

**7b. Memory**, skipped when the vault has no `augment_memory/card/`. Read `reference/memory.md` first. Regenerate the index and take its report:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gen_memory_index.py" <vault>
```

Merge each `LIKELY SAME` pair alone, since the merge is a supersession and cheap to undo: fold what the weaker card adds into the stronger one with `memory_write.py update`, then `supersede` the weaker, then regenerate. Two cards that only share vocabulary are not merged; say why in the report. `DECAY` lines go to the report as archive proposals, `OFFER` lines as items for the sweep to route, and a `DEFECT` is fixed through `memory_write.py update` where the fix is mechanical and reported where it is not. The cycle never archives, never deletes, and never writes a card of its own: memory comes from sessions where the work happened, not from the cycle reading the vault.
