# Dream phase 1: detect and record

Runs as: the conductor, by script, with the night's run id. No model, except the re-read of a `#processed` source that drifted with nothing produced (the last rule below), which the conductor hands, with this reference, to a subagent on the main model. Reads `reference/statuses.md`.

**1. Detect changed inputs.** Compare every indexed source's current content hash against the stored one. Declaring or retagging a source is not an edit and must not trigger a rebuild. Where a hash differs, mark every note compiled from that source `#stale`. This runs first because everything downstream depends on knowing what moved.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/detect_changes.py" <vault>
```

Use the pinned script rather than a hand pass, which miscounts, and rather than a reimplemented hash, which raises false staleness. Each `#stale` mark is one command, ledger line and note frontmatter together:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/note_record.py" <vault> wiki --rel <note> --note "<source> changed" --set status=#stale --auto --run <run-id>
```

**Renames and deletions made outside the cycle are recorded by it, the same night.** Most moves happen in Obsidian, and a file leaves this vault only because the person moved or deleted it, so this phase is where they are first seen and recorded, with the night's run id:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/record_rename.py" <vault> --from-detect --auto --run <run-id>
```

It records every exact rename, every edited rename git shows as a move (its citing notes marked `#stale`, for phase 4 to rebuild tonight), a git-shown move into another in-scope folder, and every missing source with no exact-hash match anywhere as a deletion whose citing notes keep the citation as a record of what was read; it repoints the citing notes and rewrites their citation text. Each goes in the applied-writes section. **An exceptional deletion is still recorded, and signalled**: a declared folder emptied, five or more sources in one night, or a cited source gone. The command queues its signal itself, a `Q` item naming the deleting commit and the `git restore` line that brings the files back; copy those lines into the report and hand them to the briefing subagent (`phase-9-brief.md`). What it lists `NOT RECORDED` is queued for the sweep with the command it names: an ambiguous rename, a move git does not show or out of scope, a source a shallow clone kept it from checking, and a `REAPPEARED` path. A source already recorded renamed or deleted is not a finding and is not reported again.

**A `#processed` source that drifts with `produced: []` has nothing to mark `#stale`, and no other rule reaches it either.** The drift rule above only fires a rebuild when `produced` is non-empty; an explicit `#processed` tag sits outside phase 3's `#to-process` scope regardless of what the content now says, so a source PROCESS read and found nothing in stays invisible to every later drift on it too, forever, unless someone happens to remember. Always re-examine the changed content for extraction-worthiness on this class of drift, and always re-stamp the hash regardless of the verdict, whether or not anything comes of it, so the source stops re-reporting as unread drift. Where the re-read argues for a full pass rather than a one-off read (recurring genuine material, not noise), report it for SWEEP to re-tag `#to-process` rather than deciding that alone.
