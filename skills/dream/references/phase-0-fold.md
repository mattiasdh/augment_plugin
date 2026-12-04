# Dream phase 0: fold

Runs as: the conductor, by script. No model.

**0. Fold in what the connector wrote.** `compact_index.py <vault>` first: it merges the ledger entries the remote connector parked in `augment_wiki/history.pending/` (comments and appends from the phone) into `history.jsonl` before anything reads the ledger, and the usage files sessions committed in `augment_wiki/usage.pending/` into `usage.jsonl`, projecting each wiki note's `used` field (`reference/scope-and-index.md`). Each merged file is recorded in `augment_wiki/history.jsonl.merged` or `usage.jsonl.merged`, so a sync that restores it is not merged twice; commit both with the ledgers.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/compact_index.py" <vault>
```
