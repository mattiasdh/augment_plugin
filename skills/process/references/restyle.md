# Process: restyle

Read when the writing rules changed and `restyle_queue.py` has notes pending. The skill body's duties, pre-flight and Never list bind every step here, and so does `references/rebuild.md`, whose steps restyle repeats.

Runs when the **writing rules** change, not when a source does. Nothing else rebuilds a note whose style went out of date, only one whose sources moved, so without a deliberate pass every note written under superseded rules stays as written. It is rebuild under a different trigger, worked as a batched queue across consecutive cycles until empty.

**Not a reprocess.** The set of notes is fixed and so is each note's citation list. Restyle never re-derives which notes should exist, never runs extend over the source tree, and never touches the dismissal sidecar, the tension notes, the themes or a decisions block. Every sweep decision already in the vault stands.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/restyle_queue.py" <vault> status|init|next|done
```

Notes are **not** marked `#stale` to schedule them, since that status means a note's sources moved and borrowing it would make every later cycle report drift that does not exist.

Beyond rebuild's steps: the transaction is one note, written and logged and marked done before the next, since an interruption must cost at most one. **Rebuild from the sources, not from the existing prose**, which is the thing this pass exists to catch. Meaning is not the writer's to change: a rebuilt note may say the same things better, and may not add, remove, soften or strengthen a claim. Where the rebuild reveals the old note overstated or misread its sources, that is a finding carrying both readings, never a silent repair. Close the batch with a restyle marker, `run_marker.py <vault> restyle`, which is what stops the unstable-synthesis check misreading the pass.
