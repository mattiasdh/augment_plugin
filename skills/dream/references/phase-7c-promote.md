# Dream phase 7c: promote-status

Runs as: the conductor, by script, when the plan marks `promote-status` `run`, which it does on every night, full or quiet, that `promote.aa_clone` is set in `config.yaml`, and never otherwise. No model. After 7b, before the second plan and the ranking, so the items it adds are in the pool.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/promote_status.py" <vault> --aa <clone> --queue [--fetch]
```

Add `--fetch` (and `--aa`) only when the plan's `why` says the merge state is read, that is, the clone folder exists; without a clone, run it with no `--aa`: drift and attention are still computed from the vault alone. Drift and the pairs that need attention always come; the merge state of proposed pairs (a fetch of aa's `origin main`, the GitLab API through `glab` or the proxy) only where the clone and the credentials are there.

What it does: moves `proposed` pairs to `merged` or `closed`, then adds a prepared `PR` item (`sweep_queue.py add`, never a gate) for each drifted pair and each pair that needs attention, at most 3 new `PR` items per ISO week in total, drift first (`promote_status.py` documents the rule). A held pair drifts again only when it changes again; a `declined` pair never.

**It never fails the night.** An unreachable aa or GitLab, a missing credential or a failed fetch is one `unreachable` line in its output: carry it into the report as one line, and go on. A non-zero exit (the ledger refused a transition) is a critical error to report, the run going on.

Report from its output: what merged or closed, the drift and attention lines, the `queued` ids, and `deferred` when the cap held pairs back. In the run marker, `--phases` carries `"promote-status": "<n> queued, <n> deferred, <unreachable or ok>"`, and the phase is named in `phases_run` or `phases_skipped` like any other.
