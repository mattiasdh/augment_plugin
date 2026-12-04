# Dream phase 4c: compact

Runs as: the conductor, by script. No model.

**4c. Compact.** Rewrite the index from history with the pinned script, never in place and never by hand.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/compact_index.py" <vault>
```

**It sits here rather than at phase 7, because phases 5 and 6 read the index and cannot see this cycle's own work until it runs.** Phases 3, 4 and 4b are the only ones writing note entries to history; phase 5 checks, phase 6 writes to the queue and the sidecar, and phase 8 reports. One call here serves every later phase.
