# Dream phase 4b: restyle

Runs as: a subagent on the main model, only when the plan's `restyle` says notes are pending. It follows the `process` skill's Restyle mode (its body with `skills/process/references/restyle.md`): the next batch from `restyle_queue.py <vault> next`, each note rewritten under `rules/write-flow.md §Write flow: how prose is written`, then `restyle_queue.py <vault> done <id>...` after their history lines.

**4b. Restyle batch**, while that queue has anything pending and skipped entirely when it does not. The status call answers it in one line:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/restyle_queue.py" <vault> status
```
